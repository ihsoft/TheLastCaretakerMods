# Retained artifact families

Generated data below this directory stays ignored. The shared
[generated-output lifecycle](../docs/artifact-lifecycle-rule.md) determines
when a result is worth keeping beyond the current work cycle. Disposable
logs, build output, one-off checks and ordinary readbacks belong in `Tmp/`.
Retained game-derived inputs keep relevant Steam build and asset provenance.

| Family | Owner and creator | Consumer and retention value | Owning contract |
| --- | --- | --- | --- |
| `UnrealEditorSupport/providers/**` | Shared UnrealEditorSupport tool | Reuse validated native editor providers across disposable project copies; bounded disposable cache, revalidated against current inputs before reuse | [Editor support](../tools/UnrealEditorSupport/docs/unreal-editor-support.md) |
| `asset-cache/**` | Historical game-asset JSON and compact summaries from the retired inspector | Preserved for historical research only. Current queries use the live reader or AssetNav. Leave the store untouched. | [Asset inspection](../tools/voyage_tools/docs/asset-inspection.md) |
| `asset-nav/steam-*/` | AssetNav, built by `python -m tools.asset_nav` and its `paks` and `index-pak` commands | Mod research reuses the stock graph, serialized properties, template chains, Blueprint logic, reflected declarations, native call evidence and [PAK inventories and registrations](../tools/asset_nav/examples/mods.md#pak-files) across sessions. Keep the previous baseline through [update review](../tools/asset_nav/examples/updates.md#compare-steam-builds). Retire catalogs once their consumers no longer need them. | [AssetNav](../tools/asset_nav/catalog.md#stock-package-catalog) |
| `asset-nav/steam-*/mods/` | AssetNav, built by `python -m tools.asset_nav index-mod` | Mod authors reuse selected cooked snapshots for cross-mod dependencies, override checks and combined queries. Replace one snapshot when its containers change. Retire it with the build or when no longer needed. | [Mod catalogs](../tools/asset_nav/examples/mods.md) |
| `asset-nav/steam-*/projects/` | AssetNav, built by `python -m tools.asset_nav index-project` | Agents inspect saved editor packages and compare project and cooked inventories across sessions. Refresh changed projects and retire unused snapshots with the stock catalog. | [Project catalogs](../tools/asset_nav/examples/projects.md) |
| `installations/<Mod>-V<N>/**` | Named mod and shared release installer | Exact finalized ZIP and original manifest for upload and rollback | [Release workflow](../docs/release-and-installation-rule.md), [release installation](../tools/voyage_tools/docs/release-installation.md#release-installation) |

Earlier noncanonical directories can have restore dependencies. Do not rename
or remove them while a restore or mod-specific migration still refers to their
exact path or hash.

Documenting a present family records its owner and contract; it does not make
every existing run permanently valuable. Consult the owner before cleanup.
