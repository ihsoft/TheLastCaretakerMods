# Repository PowerShell execution

Use the shared launcher for Windows PowerShell repository commands, from the
repository root. This also applies to older examples beginning with
`powershell.exe -File` or a direct `.ps1` invocation: keep the script and its
parameters, replace the host prefix.

```powershell
python -B tools/run_powershell.py tools/Validate-VoyageModSettings.ps1 -SchemaPath ./mods/Example/Settings/Example.settings.json -DefaultIniPath ./mods/Example/Assets/Example.ini
```

Use the available Python 3 executable; when `python` is not on `PATH`, use its
absolute path. Do not rely on a tool's requested shell, the current `$PSHOME`,
or a bare `powershell.exe` to select the script environment.

The launcher selects the system's 64-bit Windows PowerShell by absolute path,
checks that it is Desktop 5.1 before starting the target, disables profiles,
and supplies only the Windows PowerShell system module directories. It excludes
inherited Core, custom and user module paths. Repository modules should be
imported by their own paths. The launcher preserves the working directory,
standard streams and target exit code. It prints the selected executable and
version to stderr. A missing script or unsupported host fails before the target
runs. Fix the reported path or host before retrying.

Arguments after the script path go to Windows PowerShell's `-File` interface.
Its existing limitations, including array parameters across a native command
boundary, still apply. This launcher does not serialize PowerShell objects.

An entry point that explicitly documents PowerShell 7 remains an exception;
follow that entry point's host requirement. The launcher does not attempt to
port its implementation to 5.1 or silently choose a host based on the caller.

## Unreal queue integration

The [Unreal queue](unreal-coordination.md) is a Python API and CLI. Engine
producers enter it directly. The launcher only selects the legacy script
host. Explicit Windows PowerShell commands passed to the queue keep the
same host isolation.
