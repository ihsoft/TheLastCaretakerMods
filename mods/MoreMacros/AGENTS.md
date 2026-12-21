# More Macros index

Build from the repository root with `python -B -m mods.MoreMacros.build_more_macros`.
See the [repository index](../../AGENTS.md) for shared workflows and tools.

- [Architecture](ARCHITECTURE.md) explains action discovery, dispatch and inventory
  updates. For input changes, preserve the [eight stock slot identities](ARCHITECTURE.md#input-and-account-declarations).
- [Gameplay checks](VALIDATION.md) cover rebinding, repeat use and each action.
- [Stock macro contracts](../../docs/voyage-macros-knowledge.md) explain the
  picker, native action limits and slot bindings.
- For new actions, see the [extension contract](ARCHITECTURE.md#extension-contract).
  Rebuild the [independent example](../HelloMacro/AGENTS.md) when changing
  the public parent or editor declarations.
- [Changelog](CHANGELOG.md) records player-visible changes.
