# Toolchain validation and bounded diagnostics

## Voyage Tools regression tests

Run the Python suite from the repository root. Keep the repository as the
top-level directory so that `unittest` resolves the package imports.

```text
python -B -m unittest discover -s tools/voyage_tools/tests -t .
```

## retoc import compatibility

Run `python -m tools.voyage_tools.prepare retoc-cli` to install the reference
executable. For a private candidate, select `retoc-cli` in the
[private build](toolchain-maintenance.md#exporters-and-private-builds) too.

For a retoc reader/writer change, exercise both legacy import layouts on
one stock Blueprint from the installed build. Run against the published
tool or supply a [private publication](toolchain-maintenance.md#exporters-and-private-builds).

```text
python -m tools.voyage_tools.check_retoc
python -m tools.voyage_tools.check_retoc --candidate Tmp/VoyageTools/retoc-test
```

The candidate writes UE5_7 and UE5_8 split packages and converts both
back to UE5_8 containers. The export streams must agree and the expanded
header must be larger. The installed retoc verifies the rebuilt containers
and inventories. Strict CUE4Parse readback must match every original stock
export by ordinal. A failure names the diagnostic directory under
`Tmp/VoyageTools/`. Review the sample if its imports or readability change.
This check covers the two current writer profiles and the game's data.
It neither compares historical binary builds nor installs a mod.

## UAssetGUI JSON round trip

For fork development or a serialization question beyond Voyage Tools,
use the [portable JSON round trip](../../uasset/docs/uasset.md#json-round-trip) or
[container stress inspection](../../uasset/docs/uasset.md#stress-inspection).

## Bounded native diagnostic

If a native tool hangs, crashes or grows unexpectedly, reproduce the problem
on disposable inputs with a timeout and a hard memory limit for its process
tree. The command and the ordinary producer share their process and log
handling. Only the diagnostic requests a hard memory limit. Both reject
Unreal programs. Use the [Unreal launch API](../../UnrealEditorSupport/docs/unreal-editor-support.md#launch-unreal-from-python)
to keep engine work in the shared queue.

```sh
python -B -m tools.voyage_tools diagnose --timeout 10 --memory-mib 256 .tools/bin/retoc.exe --version
```

Use the exact executable path (`.tools/bin/retoc` on Linux). Put diagnostic
options before it. The remaining arguments go directly to the executable.
The working directory defaults to the repository root. Use `--cwd` to
reproduce a different working directory. Defaults are 60 seconds and 1024 MiB.
The command records arguments, so keep secrets out of them. The executable
retains the caller's filesystem permissions.

```python
from pathlib import Path
from tools.voyage_tools import diagnose_tool

report = diagnose_tool(Path(".tools/bin/retoc.exe"), "--version", timeout=10, memory_mib=256)
```

- Python returns `status` (`passed`, `exit-failed` or `timeout`) and the
  native `exitCode` when available. The CLI exits nonzero on failure.
  Setup and launch errors raise an exception. The runner stores the command,
  result and output under `Tmp/tool-runs/`. Follow `reportPath`, `stdoutPath`
  and `stderrPath` for details. Large output stays on disk.
- Windows requires 64-bit Python. A Job Object controls the process and
  descendants before the first instruction of the target runs. Its reported
  `peakMemoryBytes` can include a denied allocation across processes.
  Inspect the actual exit and logs to diagnose a memory failure.
- Linux requires a writable delegated cgroup v2 subtree with the memory
  controller enabled for children and `cgroup.kill`. The runner uses a new
  child of the nearest suitable ancestor, sets `memory.max` and disables
  swap there when supported. The diagnostic stops if containment is unavailable.
  Ordinary producers do not require cgroup delegation.
