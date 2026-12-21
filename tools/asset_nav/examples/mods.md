# Cooked mods in AssetNav

[AssetNav query index](../AGENTS.md)

## PAK files

Use `paks` to find a file by its mounted path, identify its providers or
check for collisions before deploying mods. For Unreal package references
use [combined queries](#query-a-selection). [Search file contents](#search-pak-content)
or read an individual file with
[Voyage Tools](../../voyage_tools/docs/asset-inspection.md#read-pak-files) with the exact
archive and path from the result.

```powershell
python -m tools.asset_nav paks DefaultGame.ini
python -m tools.asset_nav paks AssetRegistry.bin --all-mods
python -m tools.asset_nav paks .locres --mod Railgun
python -m tools.asset_nav paks --conflicts
python -m tools.asset_nav paks --overrides
```

In MCP call `paks` with `{"fragment":"AssetRegistry.bin","all_mods":true}`
or `{"conflicts":true}`. Stock is always included. The two collision filters
include all registered mods by default. Repeat `--mod ID` to restrict the
comparison to specific builds. Without a filter or mod selection the query
lists stock alone.

Each result groups one full mounted path, ignoring case and slash direction.
For example, two plugins can ship `AssetRegistry.bin` in different directories
without a conflict. `providers` retains the exact spelling, byte count, archive
and mod ID (`null` for stock). `conflict` requires different mods and distinct
archives. `override` means stock and a mod supply the same path. Neither flag
predicts load order. `total` counts matching paths before `--limit`, including
`selectedTotal` with mod providers. Each returned path keeps all providers.

AssetNav checks stock PAK chunks and companions beside the `.utoc` files
registered by [index-mod](#index-a-build). For standalone or additional
PAKs, register the full list per ID for this Steam build.

```powershell
python -m tools.asset_nav index-pak ExtraFiles "$Paks\ExtraFiles.pak"
python -m tools.asset_nav paks --mod ExtraFiles
python -m tools.asset_nav index-pak ExtraFiles --clear
```

Registration is CLI-only. Repeating it replaces the explicit list after
successful reads. Clearing it leaves automatic companions in scope. A
PAK-only ID participates in `paks`. The `mods` query covers IoStore packages.
No command here installs files or discovers arbitrary installed mods.

Check `archives` for mount points and counts, including empty archives.
`missingSidecars` lists optional companions absent at query time.
`gaps` identifies unreadable archives and missing explicit paths. Their
previous entries are excluded. Zero results with gaps cannot rule out a
collision. Inspect registration and runtime loading separately.

## Search PAK content

Use `pak-search` (`pak_search` in MCP) with the same stock and mod selections
as `paks`. It indexes the selected formats and files on demand. Search text
is a literal, case-insensitive substring of a key, section, JSON pointer,
localization namespace or value. Use `--file` for the mounted path instead.

```powershell
python -m tools.asset_nav pak-search --file Voyage/Config/DefaultGame.ini --key PrimaryAssetTypesToScan
python -m tools.asset_nav pak-search --format plugin --key FriendlyName --file Paper2D.uplugin
python -m tools.asset_nav pak-search --format json --file Demo_en.json --key name
python -m tools.asset_nav pak-search --mod Railgun --file Railgun.locres --culture ru
python -m tools.asset_nav pak-search --mod Railgun --file Railgun.locres --key Railgun_Description
```

For a translated label, start with a short phrase and culture. From the
matching row keep the provider, file target, namespace and key. Remove the
culture filter to compare translations. For example, call `pak_search` with
`{"mod":"Railgun","file":"Railgun.locres","namespace":"","key":"Railgun_Description"}`.
An empty namespace is valid. The same key in another namespace or target
can identify unrelated text.

- `ini` preserves section, line, repeated keys and array operations in order.
  Section and key filters ignore case. Bare entries have a null key. Check the
  configuration hierarchy before concluding which setting takes effect.
- `json` covers JSON files. `plugin` covers Unreal plugin descriptors, plugin
  manifests and project descriptors. Results retain JSON types and pointers
  including array indices. Key filters match exact field names.
- `locres` reads localized strings. Namespace and key filters are exact.
  Culture comes from the containing directory. This cannot prove which
  language fallback or resource the game used.

Each row describes one occurrence. Check `coverage.documents`, `gaps` and
`truncated`. Selected mod rows precede stock. Use `--full` for clipped
strings and `--limit` for more rows. Use [registry](#asset-registrations)
for binary `AssetRegistry.bin` files.

## Asset registrations

When an item, macro or recipe is missing, check the cooked package and its
registration separately. The CLI and MCP query `registry` reads stock
`AssetRegistry.bin` entries and optionally the [selected mod PAKs](#pak-files).
For example, use `{"mod":"MoreMacros","package":"DA_Macro_FillTasks","full":true}`
in MCP, then follow the returned primary ID or package path.

```powershell
python -m tools.asset_nav registry --package DA_Macro_FillTasks --mod MoreMacros --full
python -m tools.asset_nav registry --primary Item:DA_Ammo_Railgun_FullRod --mod Railgun
python -m tools.asset_nav registry --package BP_VoyageIngameBoatHud --mod BoatHUDTotalResources
python -m tools.asset_nav registry --conflicts
```

- Search an object path or primary ID by fragment. Use `--type` for a
  primary type, `--asset-class` for the registered class, and `--primary`
  for a complete ID. Filters ignore case. `--package` accepts an exact leaf
  name or full virtual package path. Use the full path to disambiguate.
- Each row identifies a registry by `mod` (`null` for stock), `container`
  and mounted `path`. Its zero-based `ordinal` is a registry record index.
  One package can contain multiple registered objects. `--full` includes
  decoded tags. Only a pair of primary type and name tags supplies
  `primaryId`. The package path alone cannot establish a primary type.
- Compare `packageProviders` with the registry owner. A BoatHUD override
  can supply the same package as stock while relying on stock registration.
  With `--package`, top-level providers remain visible even when zero
  registrations match. Follow the exact package with `users` or `objects`.
  PAK-only registrations may have no indexed IoStore provider. Check
  `gaps`, `missingSidecars`, provider status and the actual containers.
- `--conflicts` compares all registered mods and stock by default. Restrict
  the comparison with repeated `--mod`. Different objects claiming one ID
  are flagged before filtering or limiting. A Blueprint and its generated
  class count together only with an explicit same-package `GeneratedClass`
  link under that ID in the same registry. Both records remain searchable.
  Check `mods` separately for competing providers of the same package.

Registry records are static evidence. Check [primary asset scan settings](../../voyage_tools/docs/release-build.md#voyage-primary-assets),
the [plugin discovery contract](../../../docs/voyage-cooked-asset-toolchain-knowledge.md#additive-content-plugin-registries)
and actual behavior in game. A registry entry cannot prove that a plugin
loaded or that the Asset Manager selected its object.

## Index a build

Use the exact cooked IoStore containers from a build or installation. Pass
all of one mod's `.utoc` files together under a stable ID. Each needs its
matching `.ucas` data. Loose editor assets, ZIPs and source files are outside
this index. For saved assets, use [project snapshots](projects.md). For local
source hints after an update, see [compare](updates.md#review-mod-candidates).

```powershell
python -m tools.asset_nav index-mod MoreMacros "$Paks\MoreMacros_P.utoc"
python -m tools.asset_nav index-mod StableGyro "$Paks\StableGyro_P.utoc"
python -m tools.asset_nav index-mod BoatHUDTotalResources "$BoatContainer"
```

Here `$Paks` is the game's `Voyage\Content\Paks` directory and `$BoatContainer`
is the exact path to the boat HUD mod's `.utoc`. Use an ID of up to 80 ASCII
letters, digits, dots, hyphens and underscores, starting with a letter or digit.
IDs are case insensitive. Use different IDs to compare alternative builds.

Register each ID once for the current Steam build. Queries refresh changed
inputs at the registered paths. AssetNav does not discover installations or
copy registrations from other Steam builds.

- Repeat the command to replace just that ID. Failed validation leaves its previous
  database in place. Check the exit code and coverage. A partial scan can publish
  readable exports with diagnostics and exit 2. The report counts references and
  templates within that snapshot alone. External targets resolve at query time.
- Each container is decoded separately with the stock dependencies mounted.
  A mod reference can only be followed if it survived decoding. Missing exports,
  dynamic lookups and native mod code can leave gaps.
- The snapshots live under `artifacts/asset-nav/steam-<build>/mods/`.
  Use the same `--run` on stock, mod and query commands for a temporary catalog.
  Queries require the [stock catalog](../catalog.md#stock-package-catalog).
  Indexing does not install a mod or change the stock catalog.
- Check `mods` after a rebuild or deployment. Input checks cover the stock
  source, mapping and container paths, sizes and modification times. They can
  miss replacements that preserve metadata. Reindex after known changes.
  The Steam ID identifies the game used to read the mod. Verify the mod's
  intended game version independently.

## Review providers

```powershell
python -m tools.asset_nav mods
python -m tools.asset_nav mod-users WBP_CompassHUD --depth 2
python -m tools.asset_nav mods --mod StableGyro --mod BoatHUDTotalResources
```

- `mods` lists the IoStore snapshots indexed for this build. Check
  [PAK files](#pak-files) separately for mounted file collisions. Review `stale` and
  `coverage` first. Stale snapshots are excluded from its relationship lists.
  `--all-mods` skips stale inputs and reports `excludedStale`. An explicitly
  selected provider must refresh successfully before a combined query can use it.
- `overrides` lists full virtual package paths shared with stock.
  `conflicts` lists paths supplied by multiple mods, including additive assets.
  Equal leaf names under different mounts are distinct.
- `crossModReferences` reports one reference field per source and destination
  package pair. If `stockAlsoProvides` is true, the consumer may work with
  stock alone. A reference by itself cannot establish a required mod dependency.
- `mod-users` follows incoming references across current indexed providers by
  default, including conflicting alternatives. Check `checkedMods` and
  `excludedStale` before interpreting an empty result. `providers` names mods defining
  the package itself. `possibleConsumers` gives one shortest example per
  referencing mod. Each hop identifies the source mod (`null` for stock),
  export ordinal and field. Alternative providers can produce paths that
  never coexist at runtime. Confirm each path with a specific selection.

For example, on Steam 27024100, both StableGyro and BoatHUDTotalResources
reference `WBP_CompassHUD`. Sharing a dependency is different from supplying
the same package.

## Query a selection

```powershell
python -m tools.asset_nav callers PlayerInventoryChanged
python -m tools.asset_nav callers PlayerInventoryChanged --mod MoreMacros
python -m tools.asset_nav callpath BP_FillTasks ExecuteMacro PlayerInventoryChanged --mod MoreMacros
python -m tools.asset_nav path BP_HarvestPears BP_DynamicMeshActor_Fruit --mod MoreMacros
python -m tools.asset_nav get BP_FillTasks Definition --cdo --mod MoreMacros
python -m tools.asset_nav view WBP_CompassHUD --mod StableGyro --mod BoatHUDTotalResources
```

Asset queries use stock unless you add `--mod ID` or `--all-mods`. A selected
provider replaces the entire stock package in the temporary query, including
its outgoing links, properties and functions. Two selected mods defining the
same package require separate queries. The tool never infers runtime priority
from file names or argument order.

Check `mods` for the selected IDs and `modPackages` for mod-owned paths in the
answer. In the offline view, search by mod ID or package. The selected node
shows its provider. Native reflection and call evidence still come from the
game executable.

On Steam 27024100 the stock caller search above is empty. With MoreMacros,
`BP_FillTasks.ExecuteMacro` calls the native `PlayerInventoryChanged` at
statement 8572. This establishes a static call site. Confirm the live
receiver and execution separately. For missing evidence, continue with
[focused container inspection](../../voyage_tools/docs/asset-inspection.md) and the mod's sources.
