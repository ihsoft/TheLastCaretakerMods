"""Install a validated Voyage release and restore all changed files on failure."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
from uuid import uuid4

from tools.file_lock import try_lock
from tools.processes import game_processes

from .archive import ArchiveLayoutMismatch, Layout
from .build import _check_path, _unlinked
from .game import Game
from .native import read, write
from .paths import REPO, ToolPaths
from .status import compare_files, snapshot


def _require_closed():
    if game_processes():
        raise RuntimeError("Close Voyage before installing")


def _contents(path):
    _unlinked(path)
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError(f"Expected an ordinary installation target: {path}")
    return path.read_bytes()


def _replace(path, content):
    if content is None:
        path.unlink()
        return
    temp = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with temp.open("xb") as stream:
            stream.write(content)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def installation_target(layout: Layout, game: Game):
    target = game.root / layout.paks
    _unlinked(game.root)
    _check_path(game.root, target)
    if target.exists() and not target.is_dir():
        raise ValueError(f"Not an installation directory: {target}")
    for name in layout.files:
        path = game.root / layout.destination(name)
        _check_path(game.root, path)
        if any(parent.exists() and not parent.is_dir() for parent in path.parents if parent.is_relative_to(game.root)):
            raise ValueError(f"Not an installation directory for {path}")
        if path.exists() and not path.is_file():
            raise ValueError(f"Expected an ordinary installation target: {path}")
    return target


@dataclass(frozen=True)
class InstallOptions:
    release_manifest: Path
    game_root: Path | None = None
    allow_dirty_source: bool = False


class ValidatedRelease:
    """Keep the exact ZIP contents that passed validation until installation."""

    @classmethod
    def from_manifest(cls, options: InstallOptions):
        return cls(Layout.from_manifest(options.release_manifest), options)

    @classmethod
    def for_patch(cls, name: str, options: InstallOptions):
        """The shared patch command accepts both flat patch ZIP formats."""
        try:
            return cls(Layout(name), options)
        except ArchiveLayoutMismatch:
            return cls(Layout(name, settings=True), options)

    def __init__(self, layout: Layout, options: InstallOptions):
        self._layout = layout
        self._game = Game.open(ToolPaths.load(), game_root=options.game_root)
        manifest = options.release_manifest.absolute()
        self._version, self._files = layout.validate(
            manifest, self._game.steam_build_id, options.allow_dirty_source)
        self._target = installation_target(layout, self._game)
        self._manifest = manifest

    def summary(self):
        return dict(status="validated", mod=self._layout.name, artifactVersion=self._version,
                    releaseManifestPath=str(self._manifest), paksDirectory=str(self._target),
                    steamBuildId=self._game.steam_build_id, files=list(self._files))

    def _destinations(self):
        installation_target(self._layout, self._game)
        return {name: self._game.root / self._layout.destination(name) for name in self._files}

    def installation_status(self, *, summary=False):
        """Compare the complete validated payload without installing or requiring a closed game."""
        game = Game.open(game_root=self._game.root)
        comparison = compare_files(self._destinations(), self._files)
        comparison.update(manifestPath=str(self._manifest), mod=self._layout.name, artifactVersion=self._version,
                          gameFingerprintMatches=game.steam_build_id == self._game.steam_build_id)
        return snapshot(game, comparison, summary=summary)

    def install(self):
        game = Game.open(ToolPaths.load(), game_root=self._game.root)
        if game.steam_build_id != self._game.steam_build_id:
            raise ValueError("Steam build changed after release validation")
        with _installation_lock():
            folder = REPO / "Tmp" / self._layout.name / "installations"
            _check_path(REPO, folder)
            for pending in folder.glob("V*-*/pending-install.json"):
                _check_path(REPO, pending)
                if Path(read(pending).get("gameRoot", "")) == game.root:
                    raise RuntimeError(f"Resolve the interrupted installation first: {pending}")
            return _install(game, self._layout, self._destinations(), self._files, self.summary())


def _installation_lock():
    path = REPO / "Tmp/VoyageTools/installation.lock"
    _check_path(REPO, path)
    path.parent.mkdir(exist_ok=True, parents=True)
    lock = try_lock(path)
    if lock is None:
        raise RuntimeError("Another install or recovery is in progress")
    return lock


def _digest(data):
    # Only an interrupted operation needs to recognize its own writes and intact backups.
    return sha256(data).hexdigest() if data is not None else None


def _restore(game, path, expected, old):
    _check_path(game.root, path)
    if _contents(path) != expected:
        raise RuntimeError(f"Unexpected file during recovery: {path}")
    _replace(path, old)
    if _contents(path) != old:
        raise OSError(f"Restore failed: {path}")


def _install(game, layout, destinations, files, report):
    _require_closed()
    before = {name: _contents(destinations[name]) for name in files}
    evidence = REPO / "Tmp" / report["mod"] / "installations" / f"{report['artifactVersion']}-{uuid4().hex}"
    _check_path(REPO, evidence)
    backups = evidence / "previous-files"
    backups.mkdir(parents=True)
    transaction = evidence / "pending-install.json"
    changed = []
    created_dirs = []
    try:
        for name, old in before.items():
            if old is not None:
                (backups / name).write_bytes(old)
                if (backups / name).read_bytes() != old:
                    raise OSError(f"Backup failed: {name}")
        pending = evidence / "pending.json"
        write(pending, dict(schemaVersion=1, layout=asdict(layout), gameRoot=str(game.root),
                            steamBuildId=game.steam_build_id, version=report["artifactVersion"],
                            previous={n: _digest(b) for n, b in before.items()},
                            incoming={n: _digest(b) for n, b in files.items()}))
        pending.rename(transaction)
        _require_closed()
        for name, data in files.items():
            path = destinations[name]
            _check_path(game.root, path)
            for directory in reversed(path.parents):
                if directory.is_relative_to(game.root) and not directory.exists():
                    directory.mkdir()
                    created_dirs.append(directory)
            if _contents(path) != before[name]:
                raise RuntimeError(f"Installation target changed: {path}")
            _replace(path, data)
            changed.append(name)
        for name, data in files.items():
            _check_path(game.root, destinations[name])
            if _contents(destinations[name]) != data:
                raise OSError(f"Installed file differs from ZIP: {name}")
        transaction.unlink()
    except BaseException as error:
        unresolved = []
        for name in reversed(changed):
            path = destinations[name]
            try:
                _restore(game, path, files[name], before[name])
            except Exception as failure:
                unresolved.append(str(failure))
        for directory in reversed(created_dirs):
            try:
                _check_path(game.root, directory)
                if directory.is_dir() and not any(directory.iterdir()):
                    directory.rmdir()
            except (ValueError, OSError) as failure:
                unresolved.append(str(failure))
        if unresolved:
            raise RuntimeError(f"Recovery incomplete: {unresolved}. Transaction: {transaction}") from error
        transaction.unlink(missing_ok=True)
        shutil.rmtree(evidence)
        raise
    try:
        shutil.rmtree(evidence)
    except OSError as error:
        raise RuntimeError(f"Installed successfully, remove leftover backups in {evidence}") from error
    return dict(report, status="installed")


def recover_installation(transaction: Path, *, game_root: Path | None = None, apply: bool = False):
    """Plan or resume a rollback without relying on a candidate still being available."""
    transaction = transaction.absolute()
    _check_path(REPO, transaction)
    if not transaction.is_relative_to(REPO / "Tmp") or transaction.name != "pending-install.json":
        raise ValueError("Expected a pending-install.json under repository Tmp")
    if apply:
        with _installation_lock():
            return _recover(transaction, game_root, True)
    return _recover(transaction, game_root, False)


def _recover(transaction, game_root, apply):
    data = read(transaction)
    try:
        layout = Layout(**data["layout"])
        version = data["version"]
        incoming, previous = data["incoming"], data["previous"]
        if (data.get("schemaVersion") != 1 or asdict(layout) != data["layout"]
                or not re.fullmatch(r"V[1-9][0-9]*", version)
                or any(type(flag) is not bool for flag in (layout.logic, layout.settings, layout.plugin_patch))
                or not isinstance(data.get("gameRoot"), str)
                or not isinstance(incoming, dict) or not isinstance(previous, dict)
                or incoming.keys() != previous.keys() or set(layout.files) != previous.keys()
                or any(not re.fullmatch("[0-9a-f]{64}", value) for value in incoming.values())):
            raise ValueError("Invalid transaction")
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Invalid installation transaction: {transaction}") from error

    folder = transaction.parent
    if (folder.parent != REPO / "Tmp" / layout.name / "installations"
            or not re.fullmatch(version + "-[0-9a-f]{32}", folder.name)):
        raise ValueError(f"Unexpected transaction location: {transaction}")
    game = Game.open(game_root=game_root)
    if Path(data.get("gameRoot", "")) != game.root or game.steam_build_id != data.get("steamBuildId"):
        raise ValueError("Game location or Steam build differs from the interrupted installation")
    installation_target(layout, game)
    backups = folder / "previous-files"
    _unlinked(backups)
    saved = {name for name, digest in previous.items() if digest is not None}
    if {p.name for p in backups.iterdir()} != saved:
        raise ValueError(f"Unexpected or missing backups in {backups}")
    plan = {}
    for name in reversed(layout.files):
        old = _contents(backups / name)
        if _digest(old) != previous[name]:
            raise ValueError(f"Damaged backup: {name}")
        path = game.root / layout.destination(name)
        current = _contents(path)
        if current == old:
            continue
        if _digest(current) != incoming[name]:
            raise RuntimeError(f"Installation target changed outside this operation: {path}")
        plan[path] = (current, old)

    report = dict(mod=layout.name, restore=[str(p) for p, (_, old) in plan.items() if old is not None],
                  remove=[str(p) for p, (_, old) in plan.items() if old is None])
    if not apply:
        return dict(report, status="preview")
    _require_closed()
    for path, (current, old) in plan.items():
        _restore(game, path, current, old)
    for name in layout.files:
        path = game.root / layout.destination(name)
        _check_path(game.root, path)
        if _digest(_contents(path)) != previous[name]:
            raise RuntimeError(f"Recovery readback failed: {path}")
    transaction.unlink()
    try:
        for name in saved:
            (backups / name).unlink()
        backups.rmdir()
        folder.rmdir()
    except OSError as error:
        raise RuntimeError(f"Recovery complete, check leftover backups in {folder}") from error
    return dict(report, status="recovered")
