"""Allocate a mod-owned build run and retire its scratch only on success."""

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import stat
import time
from typing import Iterator
from uuid import uuid4

from .paths import REPO, ToolPaths


@dataclass(frozen=True)
class BuildOptions:
    """Optional overrides for API callers. Local candidates use the checkout defaults."""

    output_root: Path | None = None
    game_root: Path | None = None
    ignore_pinned_game_version: bool = True
    allow_dirty_source: bool = True
    producer: Path | None = None
    engine_root: Path | None = None

    def load_paths(self, *, needs_engine: bool) -> ToolPaths:
        paths = ToolPaths.load()
        required = []
        if self.game_root is None:
            required.append("game_root")
        if needs_engine and self.engine_root is None:
            required.append("engine_root")
        paths.require_settings(*required)
        return paths


def _unlinked(path: Path) -> None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if stat.S_ISLNK(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError(f"Linked build path: {path}")


def _check_path(repo: Path, path: Path) -> None:
    current = repo
    for part in path.relative_to(repo).parts:
        if part.endswith((" ", ".")) or ":" in part:
            raise ValueError(f"Unsafe build path: {path}")
        current /= part
        _unlinked(current)


def _check_tree(path: Path) -> None:
    _unlinked(path)
    if path.is_dir():
        for child in path.iterdir():
            _check_tree(child)


def _candidate_version(mod: Path) -> str:
    source = mod / "version.txt"
    version = source.read_text(encoding="utf-8-sig").strip()
    if not re.fullmatch(r"0|[1-9][0-9]*", version):
        raise ValueError(f"Expected a non-negative published version in {source}")
    return f"V{int(version) + 1}"


@dataclass(frozen=True)
class BuildRun:
    mod: Path
    version: str
    root: Path

    @property
    def scratch(self) -> Path:
        return self.root / "scratch"

    @property
    def stage(self) -> Path:
        return self.scratch / "stage"

    @property
    def output(self) -> Path:
        """Reserved for the packager, which requires a nonexistent destination."""
        return self.root / "output"

    @classmethod
    @contextmanager
    def create(
        cls, mod: Path, *, output_root: Path | None = None, repo: Path = REPO
    ) -> Iterator["BuildRun"]:
        repo = repo.resolve()
        mod = repo / mod
        if mod.parent != repo / "mods" or not mod.is_dir():
            raise ValueError(f"Expected a mod directly under {repo / 'mods'}: {mod}")
        _check_path(repo, mod)
        version = _candidate_version(mod)
        owner = repo / "Tmp" / mod.name
        root = owner / f"build-{uuid4().hex}" if output_root is None else repo / output_root
        if owner not in root.parents:
            raise ValueError(f"Expected a new run below {owner}: {root}")
        _check_path(repo, root)
        root.mkdir(parents=True, exist_ok=False)
        run = cls(mod, version, root)
        try:
            run.stage.mkdir(parents=True)
            yield run
            _check_path(repo, root)
            _check_tree(run.scratch)
            # An editor child can briefly hold the inherited console log open
            # after UE exits. Retry sharing violations only, never ACL errors.
            for attempt in range(6):
                try:
                    shutil.rmtree(run.scratch)
                    break
                except OSError as error:
                    if getattr(error, "winerror", None) != 32 or attempt == 5:
                        raise
                    time.sleep(0.25 * 2 ** attempt)
        except BaseException as error:
            error.add_note(f"Build failed. Inspect the run at {root}")
            raise
