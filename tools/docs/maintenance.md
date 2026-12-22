# Maintaining repository tools

Start with the [task index](../AGENTS.md) and the relevant public guide.
For an unexpected result, check the documented inputs, command help and
diagnostics. If they resolve it, stop there. For a real gap or tool change,
follow the [script rules](../../docs/repository-hygiene-rule.md#script-implementation)
and check [shared consumers](../graph/docs/graphify.md) before replacing a
contract. Preserve package-specific ownership rules.

Choose a package by the operation it owns. Keep the tools root for navigation.
Use Python module names in snake_case. Expose an operation as a function or
method that accepts values and returns a result or raises a useful exception.
Add a CLI only for a standalone task. Keep related operations together and
show the common invocation in the guide. Update the [catalog](tool-catalog.md)
and the relevant package index when public entry points change.

Keep unit tests, acceptance runners and fixtures in the owning package's
`tests/` directory. Run from the repository root. For example, to check
the graph cache without invoking Graphify, use

```text
python -B -m unittest discover -s tools/graph/tests -t .
```

Use the same pattern for another package or pass a dotted test module to
`unittest`. Choose checks by [failure risk](../../docs/testing-rule.md).
Engine acceptance and live testing are separate operations. Follow the
[Unreal queue](../coordination/docs/unreal-coordination.md) and
[game experiment rule](../../docs/game-experiment-rule.md) when relevant.

## External programs

Import the owning Python API for repository operations, including
[Git](../repository/docs/repository-git-coordination.md#python-git-api) and
[Unreal](../UnrealEditorSupport/docs/unreal-editor-support.md#launch-unreal-from-python).
Use `tools.runtime.commands` when a tool needs another executable.

```python
from tools.runtime.commands import run_tool

result = run_tool(work / "version", executable, "--version", cwd=work, timeout=10)
version = result.stdout.strip()
```

Choose a fresh directory under the operation's temporary workspace. Pass a
`Path` for an exact executable or a bare string for a program on PATH. Supply
each argument separately. The working directory defaults to the repository
root. `environment=` overrides selected variables for this child. The default
timeout is 60 seconds. Use `timeout=None` for long builds and exports.

Output stays on disk until read. `stdout_path`, `stderr_path` and `report_path`
locate the logs and JSON report. Arguments are recorded, so keep secrets out
of them. A failed command raises and identifies its logs. For a suspected
native crash, hang or memory issue use a [bounded diagnostic](../voyage_tools/docs/toolchain-validation.md#bounded-native-diagnostic).

- `publish_dotnet(log, project, destination, *options)` publishes a Release build
  using the installed .NET runtime. Supply project-specific flags as options.
- `install_wheels(log, target, requirements)` bootstraps binary dependencies
  with the current interpreter before psutil is available. Use a fresh staging
  target and one requirements path or a list. For the repository's own
  packages use [Voyage Tools setup](../voyage_tools/docs/toolchain-maintenance.md#python-dependencies).
