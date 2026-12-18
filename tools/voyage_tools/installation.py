"""Install a validated Voyage release and restore all changed files on failure."""

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
from uuid import uuid4

from tools.processes import game_processes

from .archive import ArchiveLayoutMismatch, Layout
from .build import _check_path, _unlinked
from .game import Game
from .native import write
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
        return _install(game, self._destinations(), self._files, self.summary())


def _install(game, destinations, files, report):
    _require_closed()
    before = {name: _contents(destinations[name]) for name in files}
    evidence = REPO / "Tmp" / report["mod"] / "installations" / f"{report['artifactVersion']}-{uuid4().hex}"
    _check_path(REPO, evidence)
    backups = evidence / "previous-files"
    backups.mkdir(parents=True)
    changed = []
    created_dirs = []
    try:
        for name, old in before.items():
            if old is not None:
                (backups / name).write_bytes(old)
                if (backups / name).read_bytes() != old:
                    raise OSError(f"Backup failed: {name}")
        write(evidence / "install-transaction.json", dict(report, previous=[
            name for name, value in before.items() if value is not None],
            destinations={n: p.relative_to(game.root).as_posix() for n, p in destinations.items()}))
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
            if _contents(destinations[name]) != data:
                raise OSError(f"Installed file differs from ZIP: {name}")
    except BaseException as error:
        unresolved = []
        for name in reversed(changed):
            path = destinations[name]
            try:
                _check_path(game.root, path)
                if _contents(path) != files[name]:
                    raise RuntimeError(f"Unexpected file during recovery: {path}")
                _replace(path, before[name])
                if _contents(path) != before[name]:
                    raise OSError(f"Restore failed: {path}")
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
            raise RuntimeError(f"Recovery incomplete: {unresolved}. Backups: {evidence}") from error
        shutil.rmtree(evidence)
        raise
    shutil.rmtree(evidence)
    return dict(report, status="installed")
