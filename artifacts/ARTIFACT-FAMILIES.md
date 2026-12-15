# Retained artifact families

Generated data below this directory stays ignored. The shared
[generated-output lifecycle](../docs/artifact-lifecycle-rule.md) determines
when a result is worth keeping beyond the current work cycle. Disposable
logs, build output, one-off checks and ordinary readbacks belong in `Tmp/`.
Retained game-derived inputs keep relevant Steam build and asset provenance.

| Family | Owner and creator | Consumer and retention value | Owning contract |
| --- | --- | --- | --- |
| `UnrealEditorSupport/providers/**` | Shared UnrealEditorSupport tool | Reuse validated native editor providers across disposable project copies; bounded disposable cache, revalidated against current inputs before reuse | [Editor support](../tools/unreal-editor-support.md) |
| `asset-cache/**` | Shared game-asset retrieval; populated by `Get-VoyageAssetJson.ps1` through the inspector | `Get-VoyageAssetJson.ps1`, `Get-VoyageAssetSummary.ps1` and research reuse the real stock cache | [Complete asset JSON](../tools/asset-inspection.md#complete-asset-json-or-package-inventory) |
| `asset-nav/steam-*/` | AssetNav, built by `python -m tools.asset_nav` | Mod research reuses the stock graph, serialized properties, template chains, Blueprint logic, reflected declarations and native call evidence across sessions. Keep the previous baseline through [update review](../tools/asset_nav/examples/updates.md#compare-steam-builds). Retire catalogs once their consumers no longer need them. | [AssetNav](../tools/asset_nav/catalog.md#stock-package-catalog) |
| `asset-nav/steam-*/mods/` | AssetNav, built by `python -m tools.asset_nav index-mod` | Mod authors reuse selected cooked snapshots for cross-mod dependencies, override checks and combined queries. Replace one snapshot when its containers change. Retire it with the build or when no longer needed. | [Mod catalogs](../tools/asset_nav/examples/mods.md) |
| `asset-nav/steam-*/projects/` | AssetNav, built by `python -m tools.asset_nav index-project` | Agents inspect saved editor packages and compare project and cooked inventories across sessions. Refresh changed projects and retire unused snapshots with the stock catalog. | [Project catalogs](../tools/asset_nav/examples/projects.md) |
| `asset-cache/<version>/_summaries/**` | Shared compact-summary subsystem; created by `Get-VoyageAssetSummary.ps1` for validated stock JSON | Research calls reuse content-addressed derived summaries; removing an obsolete game-cache version also removes its summaries | [Compact Blueprint structure](../tools/asset-inspection.md#compact-blueprint-structure) |
| `installations/<Mod>-V<N>/**` | Named mod and shared release installer | Exact finalized ZIP and original manifest for upload and rollback | [Release workflow](../docs/release-and-installation-rule.md), [release installation](../tools/release-installation.md#release-installation) |

Earlier noncanonical directories can have restore dependencies. Do not rename
or remove them while a restore or mod-specific migration still refers to their
exact path or hash.

Documenting a present family records its owner and contract; it does not make
every existing run permanently valuable. Consult the owner before cleanup.
