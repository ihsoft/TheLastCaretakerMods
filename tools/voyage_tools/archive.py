"""Schema 4 candidates for a single patch or LogicMods container."""

from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
from io import BytesIO
from pathlib import Path
import re
import stat
import subprocess
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED

from .build import _unlinked
from .native import read, write
from .paths import REPO


@dataclass(frozen=True)
class Layout:
    name: str
    logic: bool = False
    settings: bool = False

    def __post_init__(self):
        if not re.fullmatch(r"[A-Za-z0-9_]+", self.name) or self.settings and not self.logic:
            raise ValueError(f"Unsupported layout: {self}")

    @property
    def prefix(self):
        if self.settings:
            return "Voyage/Content/Paks/LogicMods/"
        return "LogicMods/" if self.logic else ""

    @property
    def payload(self):
        stem = self.name if self.logic else self.name + "_P"
        return [stem + ext for ext in (".pak", ".ucas", ".utoc")]

    @property
    def files(self):
        return self.payload + ([self.name + ".ini"] if self.settings else [])

    def validate(self, manifest: Path, build: str, allow_dirty: bool):
        _unlinked(manifest)
        data = read(manifest)
        version = data.get("version")
        if (data.get("schemaVersion") != 4 or data.get("mod") != self.name or "contentPlugin" in data
                or not isinstance(version, str) or not re.fullmatch(r"V[1-9][0-9]*", version)
                or data.get("gameFingerprint") != {"steamBuildId": build}):
            raise ValueError(f"Expected {self.name} schema 4 release for Steam build {build}")
        if type(data.get("dirtySource")) is not bool or data["dirtySource"] and not allow_dirty:
            raise ValueError("Missing dirtySource flag or dirty source without --allow-dirty-source")
        root = manifest.parent
        archive = root / f"{self.name}-{version}.zip"
        _unlinked(archive)
        raw = archive.read_bytes()
        if data.get("archive") != _record(archive.name, raw, archive=True):
            raise ValueError(f"ZIP identity mismatch: {archive}")
        expected = [self.prefix + name for name in self.files]
        if self.logic and not self.settings:
            expected.append(self.prefix)
        try:
            with ZipFile(BytesIO(raw)) as z:
                if sorted(z.namelist()) != sorted(expected) or any(
                        stat.S_ISLNK(i.external_attr >> 16) for i in z.infolist()):
                    raise ValueError(f"Unexpected ZIP inventory: {archive}")
                files = {name: z.read(self.prefix + name) for name in self.files}
        except BadZipFile as error:
            raise ValueError(f"Invalid ZIP: {archive}") from error
        if not all(files.values()) or data.get("payload") != [_record(n, files[n]) for n in self.payload]:
            raise ValueError(f"Manifest payload mismatch: {archive}")
        for name in files:
            _unlinked(root / name)
        if any((root / name).exists() for name in self.payload):
            for name in self.payload:
                if (root / name).read_bytes() != files[name]:
                    raise ValueError(f"Loose file differs from ZIP: {name}")
        return version, files


def _record(name, content, *, archive=False):
    result = dict(name=name, path=name, size=len(content))
    if archive:
        result["sha256"] = hashlib.sha256(content).hexdigest().upper()
    return result


def publish_candidate(run, layout, sources, build, allow_dirty):
    paths = [p.relative_to(REPO).as_posix() for p in sources]
    status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all", "--", *paths],
                            cwd=REPO, capture_output=True)
    if status.returncode:
        raise RuntimeError(status.stderr.decode(errors="replace"))
    dirty = bool(status.stdout)
    if dirty and not allow_dirty:
        raise ValueError("Uncommitted release inputs require --allow-dirty-source")
    archive = run.output / f"{layout.name}-{run.version}.zip"
    manifest = run.output / "release-manifest.json"
    if manifest.exists():
        raise FileExistsError(manifest)
    with ZipFile(archive, "x", compression=ZIP_DEFLATED, compresslevel=9) as z:
        if layout.logic and not layout.settings:
            z.mkdir(layout.prefix)
        for name in layout.files:
            z.write(run.output / name, layout.prefix + name)
    pending = run.output / "pending-manifest.json"
    write(pending, dict(
        schemaVersion=4, mod=layout.name, version=run.version, createdAtUtc=datetime.now(UTC).isoformat(),
        dirtySource=dirty, gameFingerprint=dict(steamBuildId=build),
        sourcePaths=[dict(path=p, type="directory" if (REPO / p).is_dir() else "file") for p in paths],
        payload=[_record(n, (run.output / n).read_bytes()) for n in layout.payload],
        archive=_record(archive.name, archive.read_bytes(), archive=True),
        changelog=dict(path=f"mods/{layout.name}/CHANGELOG.md")))
    _, files = layout.validate(pending, build, allow_dirty)
    if any((run.output / name).read_bytes() != content for name, content in files.items()):
        raise ValueError(f"Archive differs from staged inputs: {archive}")
    pending.rename(manifest)
    return dirty
