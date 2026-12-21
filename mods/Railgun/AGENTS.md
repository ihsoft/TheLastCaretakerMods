# Railgun index

Build from the repository root with `python -B -m mods.Railgun.build_railgun`.
See the [repository index](../../AGENTS.md) for shared workflows and tools.

The user owns model geometry. The agent may move or wire model files, but must
not alter GLB geometry unless explicitly requested.

- [Architecture](ARCHITECTURE.md):
  the current station, weapon, HUD, item, skill, registry, and their data flow.
  Read when changing behavior, asset ownership or game contracts.
- [Model](RESOURCES.md#model), [images and audio](RESOURCES.md#images-and-audio)
  and [translations](RESOURCES.md#translations) identify the assets to edit
  and bindings to preserve.
- [Primary assets](ARCHITECTURE.md#primary-assets-and-research) cover item,
  skill and registry changes.
- [Settings parser](ARCHITECTURE.md#settings-parser): the mod-owned shared INI
  component, reload policy and schema bindings.
- [Loader checks](ARCHITECTURE.md#settings-parser) cover live settings and ammunition cards.
- [Changelog](CHANGELOG.md): player-facing notes for the next Nexus release.
- [Shared INI recipe](../../docs/runtime-configuration-patterns-knowledge.md):
  canonical defaults, entry reload, and complete INI distribution.
- [Input integration](../../docs/voyage-input-integration-knowledge.md): stock
  actions, contexts, and remapping when changing controls.
- [Item fabrication](../../docs/voyage-item-fabrication-and-pickup-knowledge.md)
  and [recipe unlocks](../../docs/voyage-scanning-and-recipe-unlocks-knowledge.md):
  stock consumers of Railgun's primary assets.
