"""Read mounted PAK files by their full index paths, independently of IoStore."""

import codecs
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
from pathlib import Path
import re

from .assets import stock_chunks
from .paths import REPO


@dataclass(frozen=True)
class PakEntry:
    container: Path
    path: str
    size: int


def _check_folder(folder):
    if (not isinstance(folder, str) or not re.fullmatch(r"[\w-][\w. -]*", folder)
            or folder.endswith((".", " ")) or re.fullmatch(r"(?:0[xX])?[a-fA-F0-9]{64}", folder)):
        raise ValueError("Expected one PAK key folder name, not a path or key")


def _stock_key(folder):
    """Read one explicitly selected local key. Never search other folders."""
    _check_folder(folder)
    root = (REPO / "tools/keys").resolve()
    path = root / folder / "key.aes"
    if path.resolve() != path:
        raise ValueError("PAK key folder and file must not redirect to another path")
    if not path.is_file():
        raise ValueError(f"No local PAK key in folder '{folder}'")
    from CUE4Parse.Encryption.Aes import FAesKey

    try:
        return FAesKey(path.read_text(encoding="utf-8-sig").strip())
    except OSError:
        raise ValueError(f"Cannot open PAK key file in folder '{folder}'") from None
    except Exception:
        raise ValueError(f"Invalid PAK key format in folder '{folder}'") from None


@contextmanager
def _archive_errors(container, folder):
    from CUE4Parse.UE4.Exceptions import InvalidAesKeyException
    from System import Exception as ClrError

    try:
        yield
    except InvalidAesKeyException:
        if folder is None:
            raise ValueError(f"No stock key for a mod PAK: {container}") from None
        raise ValueError(f"PAK key in folder '{folder}' rejected by {container.name}") from None
    except ClrError:
        # CLR exception messages can contain key material.
        raise ValueError(f"Cannot read PAK {container}. Check the archive and access.") from None


class _Archive:
    def __init__(self, container, versions, folder, stack):
        from CUE4Parse.UE4.Pak import PakFileReader
        from System import StringComparer

        self.container = container
        self.folder = folder
        self.key_loaded = False
        with _archive_errors(container, folder):
            self.source = PakFileReader(str(container), versions)
            stack.callback(self.close)
            if self.source.IsEncrypted:
                self._supply_key()
            self.source.Mount(StringComparer.Ordinal)

    def _supply_key(self):
        if self.folder is None:
            raise ValueError(f"No stock key for a mod PAK: {self.container}")
        if not self.key_loaded:
            self.source.AesKey = _stock_key(self.folder)
            self.key_loaded = True

    def close(self):
        with _archive_errors(self.container, self.folder):
            self.source.Dispose()

    def read(self, entry):
        with _archive_errors(self.container, self.folder):
            if entry.IsEncrypted:
                self._supply_key()
            data = bytes(entry.Read())
        if len(data) != entry.Size:
            raise ValueError(f"Incomplete PAK read of {entry.Path} from {self.container}")
        return data


class PakReader:
    """Session returned by open_pak or Game.open_paks. No load-order or basename resolution."""

    def __init__(self, archives):
        self._archives = archives
        self.containers = tuple(a.container for a in archives)
        self._inventory = None

    def _active(self):
        if not self._archives:
            raise RuntimeError("PAK reader is closed")
        return self._archives

    @property
    def mount_point(self) -> str:
        """Prefix of the mounted index paths, empty for a root mount."""
        archives = self._active()
        if len(archives) != 1:
            raise ValueError("Select one PAK to read its mount point")
        archive = archives[0]
        with _archive_errors(archive.container, archive.folder):
            return archive.source.MountPoint

    def inventory(self) -> list[PakEntry]:
        archives = self._active()
        if self._inventory is None:
            entries = []
            for archive in archives:
                with _archive_errors(archive.container, archive.folder):
                    entries.extend(PakEntry(archive.container, f.Path, f.Size) for f in archive.source.Files.Values)
            self._inventory = sorted(entries, key=lambda e: (e.path, str(e.container)))
        return self._inventory.copy()

    def find(self, text: str = "") -> list[PakEntry]:
        needle = text.casefold()
        return [entry for entry in self.inventory() if needle in entry.path.casefold()]

    def _resolve(self, path):
        # Direct sidecar reads should not enumerate the entire archive in Python.
        matches = []
        for archive in self._active():
            with _archive_errors(archive.container, archive.folder):
                files = archive.source.Files
                if files.ContainsKey(path):
                    entry = files[path]
                    if entry.Path == path:
                        matches.append((archive, entry))
        if not matches:
            raise FileNotFoundError(f"Missing PAK entry: {path}")
        if len(matches) > 1:
            choices = ", ".join(str(a.container) for a, _ in matches)
            raise ValueError(f"Ambiguous PAK entry {path}. Select one archive with --container: {choices}")
        return matches[0]

    def stat(self, path: str) -> PakEntry:
        archive, entry = self._resolve(path)
        return PakEntry(archive.container, path, entry.Size)

    def read_bytes(self, path: str) -> bytes:
        archive, entry = self._resolve(path)
        return archive.read(entry)

    def read_text(self, path: str) -> str:
        data = self.read_bytes(path)
        if data.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
            encoding = "utf-32"
        elif data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            encoding = "utf-16"
        else:
            encoding = "utf-8-sig"
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            raise ValueError(f"Cannot decode {path} as {encoding}. Use extract for binary data.") from None
        if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", text):
            raise ValueError(f"Binary data in {path}. Use extract instead.")
        return text

    def extract(self, path: str, destination: Path) -> Path:
        """Write a new file. Never construct a filesystem path from an archive entry."""
        data = self.read_bytes(path)
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        stream = destination.open("xb")
        try:
            with stream:
                stream.write(data)
        except OSError:
            destination.unlink(missing_ok=True)
            raise
        return destination


@contextmanager
def _open_selected(containers, versions, folder):
    for path in containers:
        if not path.is_file() or path.resolve() != path:
            raise ValueError(f"Expected a regular PAK file: {path}")
    with ExitStack() as stack:
        archives = [_Archive(path, versions, folder, stack) for path in containers]
        stack.callback(archives.clear)
        yield PakReader(archives)


def _pak_path(container):
    path = Path(container).resolve(strict=True)
    if not path.is_file() or path.suffix.lower() != ".pak":
        raise ValueError(f"Expected one .pak file: {container}")
    return path


def _versions():
    from .inspection import _load_runtime

    _load_runtime()
    from CUE4Parse.UE4.Versions import EGame, VersionContainer

    return VersionContainer(EGame.GAME_UE5_8)


@contextmanager
def open_pak(container: Path):
    """Open one standalone archive without a game installation or stock keys."""
    with _open_selected([_pak_path(container)], _versions(), None) as reader:
        yield reader


@contextmanager
def open_paks(game, container=None, *, key_folder="Latest"):
    _check_folder(key_folder)
    stock = stock_chunks(game, ".pak")
    if container is None:
        if not stock:
            raise FileNotFoundError(f"No stock PAK archives in {game.root / 'Voyage/Content/Paks'}")
        selected = stock
    else:
        path = _pak_path(container)
        selected = [path]
        if path not in stock:
            key_folder = None
    with _open_selected(selected, _versions(), key_folder) as reader:
        yield reader
