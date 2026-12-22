"""Read the working tree or an immutable revision using repository-relative paths."""

from dataclasses import dataclass
import os
from pathlib import Path, PureWindowsPath
import re
import stat
from tempfile import TemporaryFile
from zipfile import ZipFile

from ._command import ROOT, check_root, git
from .git import _lease


def _path(value):
    path = Path(value)
    if not path.parts or path.anchor or ".." in path.parts or "\0" in str(path):
        raise ValueError(f"Expected a path relative to the repository: {value!r}")
    return path.as_posix()


def _paths(values):
    if isinstance(values, (str, os.PathLike)):
        values = [values]
    return tuple(dict.fromkeys(_path(value) for value in values))


def _unpack(archive, root, selected):
    root = Path(root).resolve()
    for member in archive.infolist():
        name = member.filename
        if (stat.S_ISLNK(member.external_attr >> 16) or "\\" in name or
                PureWindowsPath(name).anchor or ".." in Path(name).parts):
            raise ValueError(f"Unsafe Git archive entry: {name}")
        if member.is_dir():
            continue
        if not any(name == path or name.startswith(path + "/") for path in selected):
            raise ValueError(f"Git archive entry outside selection: {name}")
        path = root / name
        if path.resolve() != path or not path.is_relative_to(root):
            raise ValueError(f"Linked or escaping Git export destination: {path}")
        content = archive.read(member)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("xb") as output:
                output.write(content)
        except FileExistsError:
            if not path.is_file() or path.read_bytes() != content:
                raise ValueError(f"Git snapshot path collision: {path}") from None


class Repository:
    """A particular checkout. Read operations do not refresh the index or take the commit lease."""

    def __init__(self, root=ROOT, *, trusted=False):
        self.root = Path(root).resolve(strict=True)
        self._trusted = self.root if trusted else None
        check_root(self.root, trusted=self._trusted)

    def _read(self, *args, **options):
        return git(self.root, *args, read_only=True, trusted=self._trusted, **options)

    def _text(self, *args):
        return self._read(*args).decode("utf-8").rstrip("\r\n")

    def is_dirty(self, paths=None, *, include_untracked=True) -> bool:
        """Report staged and unstaged changes, optionally including new non-ignored files."""
        selected = () if paths is None else _paths(paths)
        if paths is not None and not selected:
            raise ValueError("Empty Git status selection")
        mode = "all" if include_untracked else "no"
        return bool(self._read("status", "--porcelain", "-z", f"--untracked-files={mode}", "--", *selected))

    def list_files(self, paths=None, *, include_untracked=False, exclude=()) -> list[str]:
        """List index paths (including missing files) and optionally non-ignored untracked paths."""
        selected = () if paths is None else _paths(paths)
        if paths is not None and not selected:
            return []
        specs = [f":(top,literal){p}" for p in selected]
        specs.extend(f":(top,exclude,literal){p}" for p in _paths(exclude))
        extra = ("--others", "--exclude-standard") if include_untracked else ()
        raw = self._read("ls-files", "-z", "--cached", *extra, "--", *specs, pathspecs=True)
        return sorted({os.fsdecode(p) for p in raw.split(b"\0") if p})

    def revision(self, name="HEAD") -> "Revision":
        """Resolve once so every subsequent operation uses the same tree."""
        commit = self._text("rev-parse", "--verify", "--end-of-options", name + "^{commit}")
        return Revision(self, commit)

    def _check_remotes(self, origin, upstream):
        for name, expected in (("origin", origin), ("upstream", upstream)):
            if self._text("remote", "get-url", name) != expected:
                raise ValueError(f"Unexpected {name} URL in {self.root}")

    def clean_revision(self, *, origin, upstream, expected=None) -> "Revision":
        """Select tracked content of a clean local fork, ignoring unrelated untracked files."""
        self._check_remotes(origin, upstream)
        revision = self.revision()
        if expected is not None and revision.commit != expected:
            raise ValueError(f"Expected {expected} in {self.root}, found {revision.commit}")
        if self.is_dirty(include_untracked=False):
            raise ValueError(f"Tracked changes in {self.root}. Commit or set them aside before publication.")
        return revision


@dataclass(frozen=True)
class Revision:
    repository: Repository
    commit: str

    def __post_init__(self):
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", self.commit):
            raise ValueError("Expected a resolved Git commit ID")

    def merge_base(self, other: str) -> str:
        return self.repository._text("merge-base", self.commit, "--", other)

    def submodule_commit(self, path) -> str:
        name = _path(path)
        entry = self.repository._read("ls-tree", "-z", self.commit, "--", name)
        info, _, actual = entry.partition(b"\t")
        if not info.startswith(b"160000 commit ") or actual != os.fsencode(name) + b"\0":
            raise ValueError(f"Expected a submodule at {name} in {self.commit}")
        return info.split()[2].decode("ascii")

    def export(self, paths, destination):
        """Export selected paths at their original locations. Never overwrite a different file."""
        selected = _paths(paths)
        if not selected:
            raise ValueError("Empty Git export selection")
        with TemporaryFile() as stream:
            self.repository._read("archive", "--format=zip", self.commit, "--", *selected, stdout=stream)
            with ZipFile(stream) as archive:
                _unpack(archive, destination, selected)


def checkout_fork(destination, *, origin, upstream, revision, local=None, submodules=()) -> Repository:
    """Create a new private detached checkout. List nested submodules after their parents."""
    folder = Path(destination)
    if not revision or revision.startswith("-") or ":" in revision:
        raise ValueError("Expected a Git revision, not a fetch option or refspec")
    selected = _paths(submodules)
    source = Path(local).resolve(strict=True) if local else None
    folder.mkdir()
    folder = folder.resolve()
    # Exclusive creation guarantees there is no shared index. Keep its lease
    # inside this private .git so compiler inputs and the main lease stay untouched.
    with _lease(folder, "Prepare dependency checkout", folder / ".git/repository-locks"):
        git(folder, "init", "--quiet")
        repo = Repository(folder)
        git(folder, "remote", "add", "origin", origin)
        git(folder, "remote", "add", "upstream", upstream)
        repo._check_remotes(origin, upstream)
        git(folder, "fetch", "--quiet", "--no-tags", "--depth=1", "--", source or "origin", revision,
            trusted=source)
        git(folder, "checkout", "--quiet", "--detach", "FETCH_HEAD")
        if repo.is_dirty():
            raise RuntimeError(f"Unexpected changes in fresh checkout: {folder}")
        initialized = {folder: repo}
        for name in selected:
            module = folder / name
            parent = next(p for p in module.parents if p in initialized)
            relative = module.relative_to(parent).as_posix()
            # A directory pathspec can select several submodules. Require exactly
            # the requested gitlink and the revision recorded by its parent.
            expected = initialized[parent].revision().submodule_commit(relative)
            git(parent, "submodule", "update", "--init", "--checkout", "--depth=1", "--", relative)
            child = Repository(module)
            if child.revision().commit != expected:
                raise RuntimeError(f"Expected submodule {name} at {expected}")
            initialized[module] = child
    return repo
