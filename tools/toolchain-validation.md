# Toolchain validation and bounded diagnostics

## Voyage Tools regression tests

Run the Python suite from the repository root. Keep the repository as the
top-level directory so that `unittest` resolves the package imports.

```text
python -B -m unittest discover -s tools/voyage_tools/tests -t .
```

## retoc import compatibility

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
use the [portable JSON round trip](uasset.md#json-round-trip) or
[container stress inspection](uasset.md#stress-inspection).

## Bounded native diagnostic

After a native tool hangs, crashes, or grows unexpectedly, use the bounded
runner instead of repeating an unbounded call:

```powershell
.\tools\Invoke-VoyageBoundedTool.ps1 `
  -Executable '.\.tools\bin\retoc.exe' `
  -Arguments @('--version') `
  -MemoryLimitMB 256 -TimeoutSeconds 10
```

It accepts a literal executable path and argument array, limits the process
tree, and writes stdout, stderr, and a compact report below `Tmp/tool-runs/` by
default. Check `status`, `exitCode`, `stdoutPath`, `stderrPath`, and `reportPath`.
`-AllowFailure` is for an expected diagnostic failure; inspect the returned
status explicitly. The report records arguments, so do not pass secrets. This
runner is resource containment, not authorization for filesystem mutation.
