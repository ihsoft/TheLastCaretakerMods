"""Serialize a complete Git mutation in this checkout, including staging and rollback."""

from contextlib import contextmanager
from datetime import UTC, datetime
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import time

if __package__:
    from .file_lock import try_lock
else:
    from file_lock import try_lock


ROOT = Path(__file__).resolve().parents[1]
RESOURCE = "git-transaction"


def _owner(record):
    try:
        data = json.loads(record.read_text(encoding="utf-8-sig"))
        return (f"{data['owner']} running {data['operation']} on {data['hostName']} "
                f"(pid {data['processId']}) since {data['acquiredAtUtc']}")
    except (OSError, ValueError, KeyError, TypeError):
        return "owner details unavailable"


@contextmanager
def git_transaction(operation, *, owner=None, wait_seconds=300, repo=ROOT):
    """Hold one OS lease through the entire mutation. The JSON is diagnostic only."""
    if not operation.strip() or not math.isfinite(wait_seconds) or not 0 <= wait_seconds <= 3600:
        raise ValueError("Supply an operation and a wait between 0 and 3600 seconds")
    if any(os.environ.get(key) for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR")):
        raise ValueError("Unset Git repository/index overrides before starting a transaction")
    repo = Path(repo).resolve(strict=True)
    directory = repo / ".tools/repository-locks"
    directory.mkdir(parents=True, exist_ok=True)
    record = directory / (RESOURCE + ".json")
    lock = directory / (RESOURCE + ".lock")
    deadline = time.monotonic() + wait_seconds
    while (lease := try_lock(lock)) is None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(f"Git transaction busy: {_owner(record)}")
        time.sleep(min(0.1, remaining))

    with lease:
        data = dict(schemaVersion=1, repositoryRoot=str(repo), resource=RESOURCE,
                    operation=operation, owner=owner or f"process-{os.getpid()}",
                    processId=os.getpid(), hostName=socket.gethostname(),
                    acquiredAtUtc=datetime.now(UTC).isoformat())
        tmp = record.with_suffix(".writing")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        tmp.replace(record)
        transaction = _GitTransaction(repo)
        try:
            top = Path(os.fsdecode(transaction.git("rev-parse", "--show-toplevel").rstrip(b"\r\n")))
            if top.resolve() != repo:
                raise ValueError(f"Unexpected Git checkout: {top}")
            yield transaction
        finally:
            transaction.active = False
            record.unlink(missing_ok=True)


class _GitTransaction:
    def __init__(self, repo):
        self.repo = repo
        self.active = True

    def git(self, *args):
        if not self.active:
            raise RuntimeError("Git transaction has ended")
        result = subprocess.run(["git", "--literal-pathspecs", *args], cwd=self.repo,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode:
            detail = (result.stderr or result.stdout).decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"git {args[0]} failed ({result.returncode}): {detail}")
        return result.stdout

    def _files(self, *args):
        output = self.git(*args, "--no-renames", "--name-only", "-z", "--")
        return {os.fsdecode(name) for name in output.split(b"\0") if name}

    def _staged(self):
        return self._files("diff", "--cached")

    def _head(self):
        return self.git("rev-parse", "--verify", "HEAD").decode("ascii").strip()

    def _path(self, path):
        absolute = Path(os.path.abspath(self.repo / path))
        if (not absolute.is_relative_to(self.repo) or absolute == self.repo or
                not absolute.parent.resolve().is_relative_to(self.repo) or absolute.is_dir()):
            raise ValueError(f"Expected an exact file inside {self.repo}: {path}")
        return absolute.relative_to(self.repo).as_posix()

    def commit(self, paths, message, *, expected_head=None, use_existing_index=False):
        """Commit a reviewed file set while the caller holds git_transaction."""
        if isinstance(paths, (str, Path)):
            paths = [paths]
        files = sorted({self._path(path) for path in paths})
        if not files or not message.strip():
            raise ValueError("Supply exact files and a nonempty commit message")
        before = self._head()
        if expected_head is not None and expected_head != before:
            raise ValueError(f"HEAD changed: expected {expected_head}, found {before}")
        existing = self._staged()
        if existing and not use_existing_index:
            raise ValueError(f"Index already contains staged paths: {sorted(existing)}")
        # A missing directory (or one replaced by a file) is still a recursive
        # pathspec. Check HEAD, since a staged deletion is absent from the index.
        tree = self.git("ls-tree", "-r", "-z", "--name-only", before, "--", *files)
        tracked = {os.fsdecode(name) for name in tree.split(b"\0") if name}
        if extra := tracked.difference(files):
            raise ValueError(f"Expected an exact tracked deletion, found additional paths: {sorted(extra)}")

        def check(actual, phase):
            if actual != set(files):
                raise ValueError(f"{phase} paths differ: expected {files}, found {sorted(actual)}")

        try:
            if not use_existing_index:
                self.git("add", "--", *files)
            check(self._staged(), "Staged")
            self.git("diff", "--cached", "--check")
            self.git("commit", "-m", message)
        except BaseException as error:
            if not use_existing_index and self._head() == before:
                staged = sorted(self._staged().intersection(files))
                if staged:
                    try:
                        self.git("restore", "--staged", "--", *staged)
                    except (OSError, RuntimeError) as rollback:
                        raise RuntimeError(f"{error}. Could not unstage {staged}: {rollback}") from error
            raise

        after = self._head()
        if after == before:
            raise RuntimeError("Git reported success without advancing HEAD")
        check(self._files("diff", before, after), f"Committed in {after}")
        if remaining := self._staged():
            raise RuntimeError(f"Created {after} but staged paths remain: {sorted(remaining)}")
        return dict(commit=after, previousHead=before, paths=files, lockResource=RESOURCE)
