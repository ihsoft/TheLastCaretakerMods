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
