# Smart Outlet index

Use the [repository index](../../AGENTS.md) for shared rules and knowledge.

- [Architecture](ARCHITECTURE.md): behavior, state ownership, input/HUD and
  native-contract boundaries when changing runtime code.
- [Build and authoring](BUILD.md): project copies, candidate creation, validation
  and installation commands, including complete INI replacement and recovery.
- [Public producer](build_smart_outlet.py) cooks maintained project assets
  and creates the additive LogicMod candidate and release manifest.
- [Installer](../../tools/voyage_tools/docs/release-installation.md#python-candidates) deploys a candidate and its complete
  packaged INI. [Commented INI](Assets/SmartOutlet.ini) owns rule keys and defaults.
- [Editor and game checks](BUILD.md#validation-boundary) separate controller logic from live flow and persistence.
- [Editor dependencies](ARCHITECTURE.md#editor-dependencies-and-provenance): required identities,
  reconstruction and revalidation conditions.
- [Changelog](CHANGELOG.md): player-facing notes for the next Nexus release.

- [Shared BPT ownership](../../docs/blueprint-text-maintenance-rule.md): decision
  boundaries for proposed tool, process or shared parser changes. Routine mod
  authoring uses the [BPT workflow](../../tools/BlueprintText/docs/blueprint-workspace.md).
