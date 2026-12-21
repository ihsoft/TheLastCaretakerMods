"""Read-only game inventory and comparison of installed payloads."""
from datetime import UTC, datetime
from hashlib import file_digest
from pathlib import Path
import re
import stat

from tools.runtime.processes import game_processes

from .build import _check_path, _unlinked
from .game import Game
from .native import read


_STOCK = re.compile(r"(global|pakchunk[0-9]+(optional)?-Windows)(\.pak|\.utoc|(_s[0-9]+)?\.ucas)", re.I)
_PAKS = "Voyage/Content/Paks"


def _file(path: Path, expected: bytes | dict | None = None) -> dict:
    """Only historical installation records require a digest. New releases carry the bytes."""
    try:
        before = path.lstat()
        if (not stat.S_ISREG(before.st_mode)
                or getattr(before, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            return dict(state="unsupported-path", size=None)
        state = "present"
        if expected is not None:
            if isinstance(expected, bytes):
                equal = before.st_size == len(expected) and path.read_bytes() == expected
            else:
                # The schema-1 installation format supplies only size and installedSha256.
                with path.open("rb") as stream:
                    equal = (before.st_size == expected["size"] and
                             file_digest(stream, "sha256").hexdigest() == expected["installedSha256"].lower())
            state = "match" if equal else "different"
        after = path.lstat()
    except FileNotFoundError:
        return dict(state="missing", size=None)
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
        state = "changed-during-read"
    return dict(state=state, size=after.st_size)


def compare_files(destinations, expected):
    rows = [dict(name=name, **_file(path, expected[name])) for name, path in destinations.items()]
    return dict(files=rows, filesMatch=all(row["state"] == "match" for row in rows))


def _same_path(recorded, expected):
    # Match the host's path case rules without resolving a supplied path through links.
    return isinstance(recorded, str) and Path(recorded) == expected


def _legacy(game, path):
    data = read(path)
    paks = game.root / _PAKS
    if (not isinstance(data, dict) or type(data.get("schemaVersion")) is not int or data["schemaVersion"] != 1
            or data.get("kind") != "Voyage release installation" or data.get("status") != "installed"
            or not isinstance(data.get("files"), list) or not data["files"]):
        raise ValueError("Expected a completed schema-1 installation manifest with files")
    if not _same_path(data.get("gameRoot"), game.root) or not _same_path(data.get("paksDirectory"), paks):
        raise ValueError("Installation manifest belongs to a different game or Paks directory")

    targets, records, seen = {}, {}, set()
    for record in data["files"]:
        name = record.get("name") if isinstance(record, dict) else None
        if (not isinstance(name, str) or not name.strip() or name.endswith((" ", "."))
                or re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or name.casefold() in seen):
            raise ValueError(f"Unsafe or duplicate installation filename: {name!r}")
        seen.add(name.casefold())
        target = paks / name
        if record.get("kind") == "content-plugin-descriptor":
            relative = record.get("installRelativePath")
            plugin = name.removesuffix(".uplugin")
            if (not isinstance(relative, str) or not name.endswith(".uplugin") or not plugin.strip()
                    or plugin in (".", "..") or relative.replace("\\", "/") != f"Voyage/Mods/{plugin}/{name}"):
                raise ValueError(f"Invalid content plugin record: {name}")
            target = game.root / "Voyage/Mods" / plugin / name
        digest = record.get("installedSha256")
        if (not _same_path(record.get("destinationPath"), target) or type(record.get("size")) is not int
                or record["size"] < 0 or not isinstance(digest, str) or not re.fullmatch("[0-9a-fA-F]{64}", digest)):
            raise ValueError(f"Invalid installation record: {name}")
        _check_path(game.root, target.parent)
        targets[name], records[name] = target, record
    # No record-supplied file is opened until the whole set has passed validation.
    return dict(manifestPath=str(path.absolute()), mod=data.get("mod"), artifactVersion=data.get("artifactVersion"),
                gameFingerprintMatches=data.get("steamBuildId") == game.steam_build_id,
                **compare_files(targets, records))


def installation_status(game: Game, *, install_manifest: Path | None = None, summary=False) -> dict:
    """List top-level packages, optionally checking a completed legacy installation."""
    _unlinked(game.root)
    _check_path(game.root, game.root / _PAKS)
    comparison = _legacy(game, install_manifest) if install_manifest is not None else None
    return snapshot(game, comparison, summary=summary)


def snapshot(game, comparison, *, summary):
    processes = game_processes(details=not summary)
    files, directories = [], []
    for path in sorted((game.root / _PAKS).iterdir(), key=lambda p: p.name.casefold()):
        if path.is_dir():
            directories.append(str(path))
        elif path.suffix.lower() in {".pak", ".utoc", ".ucas", ".zip"}:
            category = "stock-name" if _STOCK.fullmatch(path.name) else "additional"
            files.append(dict(name=path.name, path=str(path), category=category, **_file(path)))
    result = dict(schemaVersion=1, capturedAtUtc=datetime.now(UTC).isoformat(), gameRoot=str(game.root),
                  steamBuildId=game.steam_build_id, gameProcessObserved=bool(processes))
    if not summary:
        return dict(result, processes=[dict(id=p["pid"], name=p["name"], executablePath=p["executablePath"])
                                       for p in processes], inventoryScope="Paks top-level only",
                    unscannedSubdirectories=directories, files=files, installation=comparison)
    additional = [dict(name=f["name"], state=f["state"], size=f["size"])
                  for f in files if f["category"] == "additional"]
    if comparison is not None:
        comparison = comparison.copy()
        rows = comparison.pop("files")
        comparison.update(fileCount=len(rows), mismatchCount=sum(r["state"] != "match" for r in rows))
    return dict(result, processCount=len(processes), topLevelFileCount=len(files),
                additionalFileCount=len(additional), additionalFiles=additional,
                unscannedSubdirectoryCount=len(directories), installation=comparison,
                detail="Rerun without --summary for full process and file inventory")
