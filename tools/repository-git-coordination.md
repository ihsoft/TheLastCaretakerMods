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
python -B tools/commit_repository_changes.py --owner pipeline-task -m "Serialize Git mutations" -- tools/repository_coordination.py tools/commit_repository_changes.py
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

## Other Git mutations

Read-only commands need no lock. For an authorized exceptional operation
changing the index, HEAD, refs, branches, tags, stash or worktree through Git,
hold one Python context around every step, including verification and recovery.

```python
from tools.repository_coordination import git_transaction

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

`python -B tools/test_repository_coordination.py` runs real Git operations
and competing workers in disposable repositories under `Tmp/tests/`. It checks
exact files, recovery, failed staging, timeouts and owner death without
using this checkout's index, HEAD or transaction lock.
