# More Macros index

Start with the [repository index](../../AGENTS.md) for shared rules and
knowledge. For a new mod, follow its
[starting workflow](../../docs/new-mod-rule.md).

- **Read first for every mod task:** [Architecture](ARCHITECTURE.md) records the
  goal and the current verification status.
- [Changelog](CHANGELOG.md) records player-visible changes.
- Use the [producer](build_more_macros.py) and [build guide](BUILD.md)
  under the [project build rules](../../docs/unreal-project-rule.md#public-command-conventions).
  Follow [V1 migration](BUILD.md#installation-and-upgrades) when upgrading.
- Keep input overrides scoped to the eight macro actions. Preserve the
  [input and account contracts](ARCHITECTURE.md#input-and-account-declarations).
  Check repeat use and stock bindings with the [gameplay checks](BUILD.md#gameplay-check).
- [Stock macro contracts](../../docs/voyage-macros-knowledge.md) explains the
  picker, native action limits and slot bindings.
- Follow the [extension contract](ARCHITECTURE.md#extension-contract)
  and [external action example](../HelloMacro/AGENTS.md) for new actions.
- Rebuild the [independent example](../HelloMacro/BUILD.md) when changing the public parent or editor declarations.
