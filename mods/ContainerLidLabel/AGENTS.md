# ContainerLidLabel index

Build from the repository root with `python -B -m mods.ContainerLidLabel.build_container_lid_label`.
See the [repository index](../../AGENTS.md) for shared workflows and tools.

- [Architecture](ARCHITECTURE.md): ModActor lifecycle, exact supported classes,
  display ownership, and editor-only C++ boundaries.
- [Maintained project](Project/Voyage.uproject): source assets; temporary BPT
  exports and previews support graph review.
  Use the shared [BPT workflow](../../tools/BlueprintText/docs/blueprint-workspace.md) for edits.
- [Validation](ARCHITECTURE.md#validation) covers container selection, settings
  and display lifecycle when changing these behaviors.
- [Editor dependencies and provenance](ARCHITECTURE.md#editor-dependencies-and-provenance):
  follow the shared [game-derived data rule](../../docs/game-derived-data-rule.md).
- Settings: [schema](Settings/ContainerLidLabel.settings.json) and
  [distributed INI](Assets/ContainerLidLabel.ini); follow the shared
  [configuration pattern](../../docs/runtime-configuration-patterns-knowledge.md).
- [Changelog](CHANGELOG.md): cumulative player-facing changes for publication.
