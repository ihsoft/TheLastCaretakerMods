# Unreal execution queue

Use the queue for engine builds, commandlets, cooks and editor sessions. It
serializes cooperating tools across repository copies and projects sharing
the same queue directory. Python project builds and editor tests enter it
automatically. Process checks use psutil, included in the
[Python build setup](../../voyage_tools/docs/release-build.md#prepare-a-checkout). For standalone
queue use, install it with `python -m pip install -r tools/runtime/requirements.txt`.

## Entry points

The [Unreal launch API](../../UnrealEditorSupport/docs/unreal-editor-support.md#launch-unreal-from-python)
queues individual launches. For a multi-step Python producer, keep the entire
synchronous operation inside one reservation, including subprocess gaps,
validation and rollback.

```python
from tools.coordination.unreal import engine_slot

with engine_slot("Build Example"):
    prepare_project()
    cook_and_validate()
```

For a manual external session, give the executable and its arguments after `--`.

```text
python -B -m tools.coordination.unreal --operation "Open Example" -- "/path/to/UnrealEditor" "/path/to/Example.uproject"
```

Warn the user before launching Unreal. The queue waits indefinitely by default.
Set `--timeout 60` before `--`, or `engine_slot(..., timeout=60)` in Python,
to limit the wait in seconds. The queue timeout applies only before acquisition.
The launch API's `timeout` limits the running process. The CLI forwards the
command's exit code. Changes in queue position, owner or blocking editor
processes appear on stderr.

BPT engine operations and integration tests, editor support, resource tools
and the shared cook test acquire the Python queue directly. Offline JSON edits,
CLI help and SearchCatalog run without an editor reservation.

A synchronous nested tool inherits the active reservation. Never copy
`CODEX_UNREAL_QUEUE_LEASE` to an independent task, launch concurrent engine
work in a reservation or leave children running after release.

## Recovery

Tickets are ordered by admission under an OS-held scheduler lock. Each request
holds its own OS lease, so a dead owner/waiter is removed without age guesses
or PID-based ownership assumptions. State lives in `Codex-Unreal-Queue` under
Python's temporary directory (`tempfile.gettempdir()`).
Do not manually delete a live queue or its locks. Editor processes left after
a producer crash continue to block the next engine launch. Recovery of the
producer's asset transaction remains its own responsibility.

An existing manual editor causes waiting and is never closed by the tool.
External launches do not acquire the reservation, so all agents must follow the
[shared execution rule](../../../docs/unreal-project-rule.md#shared-unreal-execution).
File ownership, project backups, asset conflict checks and Git locks remain
separate. Offline process tests: `python -B -m unittest tools.coordination.tests.test_unreal`.
