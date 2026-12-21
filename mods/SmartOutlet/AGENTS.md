# Smart Outlet index

Build from the repository root with `python -B -m mods.SmartOutlet.build_smart_outlet`.
See the [repository index](../../AGENTS.md) for shared workflows and tools.

- [Architecture](ARCHITECTURE.md): behavior, state ownership, input/HUD and
  native-contract boundaries when changing runtime code.
- [Commented INI](Assets/SmartOutlet.ini) and [schema](Settings/SmartOutlet.settings.json)
  define profile keys, defaults and constraints.
- [Validation](ARCHITECTURE.md#validation) separates editor coverage from live flow and persistence.
- [Editor dependencies](ARCHITECTURE.md#editor-dependencies-and-provenance): required identities,
  reconstruction and revalidation conditions.
- [Changelog](CHANGELOG.md): player-facing notes for the next Nexus release.

- [Shared BPT ownership](../../docs/blueprint-text-maintenance-rule.md): decision
  boundaries for proposed tool, process or shared parser changes. Routine mod
  authoring uses the [BPT workflow](../../tools/BlueprintText/docs/blueprint-workspace.md).
