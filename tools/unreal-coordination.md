# Unreal execution queue

Use the queue for engine builds, commandlets, cooks and editor sessions. It
serializes cooperating tools across repository copies and projects sharing
the same queue directory. Python project builds and editor tests enter it
automatically. Process checks use psutil, included in the
[Python build setup](release-build.md#prepare-a-checkout). For standalone
queue use, install it with `python -m pip install -r tools/requirements-processes.txt`.

```powershell
python -B tools/unreal_coordination.py --operation 'Build Example' -- `
  powershell.exe -File mods/Example/Build.ps1
```

Windows PowerShell commands use the [shared launcher](powershell-execution.md):
the queue selects the absolute system executable and isolates its module paths,
regardless of the caller's shell. The example above is safe from either
PowerShell edition. `Invoke-UnrealQueueEntry` uses this path automatically.
For an explicitly documented PowerShell 7 worker, supply its absolute executable
path; other executables keep their own environment contract.

The Windows [PowerShell queue adapter](Invoke-UnrealQueued.ps1) runs the
Codex Python interpreter even when a test passes another `-PythonPath` to
its worker. Local packages are specific to each interpreter. If the queue
reports missing `psutil`, check which interpreter received the dependencies.
The [cooked Blueprint example](blueprint-text-maintenance.md#cooked-blueprint-checks)
uses one interpreter for setup, queue and worker.

Wrap the entire producer, including its verification and rollback. BPT workspace
engine actions and both lower-level BPT engine scripts already join the queue.
Offline previews and JSON editing do not reserve it. A synchronous nested tool
inherits the current reservation; do not copy its environment token into an
independent task or start concurrent engine work inside one reservation.

The default wait is unlimited. Optional `-TimeoutSeconds` cancels only this
waiting request without starting its command. Queue state is printed when it
changes: requests ahead, current owner, or editor processes preventing launch.
Wait in the running tool session rather than repeatedly restarting it. The
wrapped command's failure is still a failure; contention itself is not.

Tickets are ordered by admission under an OS-held scheduler lock. Each request
holds its own OS lease, so a dead owner/waiter is removed without age guesses
or PID-based ownership assumptions. State lives in `Codex-Unreal-Queue` under
Python's temporary directory (`tempfile.gettempdir()`).
Do not manually delete a live queue or its locks. Editor processes left after
a producer crash continue to block the next engine launch. Recovery of the
producer's asset transaction remains its own responsibility.

An existing manual editor causes waiting and is never closed by the tool.
External launches do not acquire the reservation, so all agents must follow the
[shared execution rule](../docs/unreal-project-rule.md#shared-unreal-execution).
File ownership, project backups, asset conflict checks and Git locks remain
separate. Offline process tests: `python -B tools/test_unreal_coordination.py`.
