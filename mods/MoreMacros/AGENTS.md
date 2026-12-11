# More Macros index

Start with the [repository index](../../AGENTS.md) for shared rules and
knowledge. For a new mod, follow its
[starting workflow](../../docs/new-mod-rule.md).

- **Read first for every mod task:** [Architecture](ARCHITECTURE.md) records the
  goal and the current verification status.
- [Changelog](CHANGELOG.md): player-facing notes for the next Nexus release.
- Follow the [project build rules](../../docs/unreal-project-rule.md#public-command-conventions)
  and [More Macros build guide](BUILD.md). Mark editor-only stand-ins with
  `BlueprintText.Role=stub` so the project build excludes them.
- [Stock macro contracts](../../docs/voyage-macros-knowledge.md) explains the
  picker, native action limits and slot bindings.
- [External action example](../HelloMacro/AGENTS.md) shows how to add a new
  action without editing the host.
- Rebuild the [independent example](../HelloMacro/BUILD.md) when changing the public parent or editor declarations.
