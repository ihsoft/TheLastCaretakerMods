# Repository Git coordination

This guide defines how to perform an already authorized Git mutation; it does
not authorize one. Create a commit only after the user explicitly requests or
approves that concrete commit scope. Editing, building, testing, installing, or
preparing a release does not imply permission to commit.

All agents share one working tree and one Git index. Exact path ownership alone
does not prevent another process from staging files between an index check and
`git commit`; the whole staging-and-commit transaction requires one lock.

## Normal commit

Run the Python wrapper from the repository root with Git on PATH. Leave the
index empty. Give each file its own argument after `--`, including deleted
files and both sides of a rename. Use exact repository-relative paths.
Quote names containing spaces. Commas and pathspec characters are literal.

```text
python -B -m tools.repository --owner pipeline-task -m "Serialize Git mutations" -- tools/repository/git.py tools/repository/__main__.py
```

The wrapper holds the checkout's `git-transaction` lock while checking HEAD
and the index, staging the named files, checking the exact staged set and
`git diff --cached --check`, committing and verifying the resulting file set
and empty index. Success prints JSON with the previous and new HEAD and paths.

- Use `--expected-head` with the full reviewed commit ID to reject a changed HEAD.
- `--wait-seconds` accepts 0 through 3600 seconds and defaults to 300. Zero
  reports contention immediately. A timeout includes available owner details.
- For authorized recovery only, `--use-existing-index` requires the entire
  staged set to match the supplied paths. It preserves the staged versions
  even when the worktree has changed since staging.

On failure before HEAD advances, the normal path unstages its own changes
and leaves worktree edits intact. Recovery leaves an existing index in place
on failure. After a crash or a failed post-commit check, inspect HEAD and the
index before deciding whether another commit is needed.

## Python Git API

Import `tools.repository` for Git operations in Python tools. Use the
[commit wrapper](#normal-commit) for commits. Git must be on PATH.

```python
from tools.repository import Repository

repo = Repository()
dirty = repo.is_dirty(["mods/Example", "tools/voyage_tools"])
files = repo.list_files("tools", include_untracked=True, exclude="tools/keys")
before = repo.revision("HEAD~1")
before.export("mods/Example/Project", destination)
```

`Repository()` uses this checkout. Pass another checkout's root explicitly.
Reads can run during a transaction. Working tree results can change between
calls. Use one `Revision` for all exports of the same snapshot. Its `commit`
is the resolved commit ID.

- Select literal repository-relative files or directories. `is_dirty` includes
  staged, unstaged and non-ignored new files by default. `list_files` returns
  repository-relative names from the index, including missing working files.
  Request untracked files explicitly. Always exclude `tools/keys` when
  enumerating the tools tree.
- `revision.export(paths, destination)` retains the selected directory structure.
  Use a disposable destination under the owning tool's `Tmp/` directory.
  Repeated exports can overlap when the bytes agree. On a collision or unsafe
  entry, discard the incomplete snapshot and correct the selection.
- For a local dependency, use `repo.clean_revision(origin=..., upstream=...,
  expected=...)` to check remotes, tracked changes and an optional pinned
  commit. Build from that revision to keep untracked files out. Use
  `revision.merge_base(ref)` or `revision.submodule_commit(path)` for provenance.
- `checkout_fork(destination, origin=..., upstream=..., revision=...)` returns
  a detached `Repository` in a **new** directory. Use a pinned commit or tag.
  Supply `local=` to fetch from a local fork and `submodules=` for specific
  gitlinks, listing each parent before its nested paths. A new checkout has
  its own lease. On failure, keep the diagnostic and retry in a fresh directory.

## Other Git mutations

Read-only commands need no lock. For an authorized exceptional operation
changing the index, HEAD, refs, branches, tags, stash or worktree through Git,
hold one Python context around every step, including verification and recovery.

```python
from tools.repository import git_transaction

with git_transaction("Update a reviewed ref", owner="release-task") as tx:
    tx.git("update-ref", ref, new_id, reviewed_id)
    actual = tx.git("rev-parse", ref).decode("ascii").strip()
    if actual != new_id:
        raise RuntimeError(f"Unexpected value of {ref}: {actual}")
```

Use the normal wrapper for commits. Do not start a second transaction inside
the first. Coordinate overlapping file edits separately. Builds, tests and
edits on disjoint paths can proceed concurrently.

## Lock and recovery

The OS holds a file lock in the ignored `.tools/repository-locks/` directory.
The lock file remains between operations. A live owner publishes diagnostics
in `git-transaction.json`. A crash releases the OS lock and can leave stale
diagnostics that the next owner replaces. Never delete a lock to bypass a wait.
Use the Python gate in every session sharing this checkout. The retired
PowerShell mutex used a different lock and cannot coordinate with this one.

## Regression test

`python -B -m unittest tools.repository.tests.test_git` runs real Git operations
and competing workers in disposable repositories under `Tmp/tests/`. It checks
exact files, recovery, failed staging, timeouts and owner death without
using this checkout's index, HEAD or transaction lock.
