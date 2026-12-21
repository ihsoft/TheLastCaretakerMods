# ContainerLidLabel index

Start with the [repository index](../../AGENTS.md) and its shared rules.

- [Architecture](ARCHITECTURE.md): ModActor lifecycle, exact supported classes,
  display ownership, and editor-only C++ boundaries.
- [Maintained project](Project/Voyage.uproject): source assets; temporary BPT
  exports and previews support graph review.
  Use the shared [BPT workflow](../../tools/BlueprintText/docs/blueprint-workspace.md) for edits.
- [Build and validation](BUILD.md): the public candidate builder, editor tests,
  package boundary, and installation entry point.
- The [candidate producer](build_container_lid_label.py) declares the project and
  INI schema. Install its manifest with the [shared installer](../../tools/voyage_tools/docs/release-installation.md#python-candidates).
- [Editor dependencies and provenance](ARCHITECTURE.md#editor-dependencies-and-provenance):
  follow the shared [game-derived data rule](../../docs/game-derived-data-rule.md).
- Settings: [schema](Settings/ContainerLidLabel.settings.json) and
  [distributed INI](Assets/ContainerLidLabel.ini); follow the shared
  [configuration pattern](../../docs/runtime-configuration-patterns-knowledge.md).
- [Changelog](CHANGELOG.md): cumulative player-facing changes for publication.
