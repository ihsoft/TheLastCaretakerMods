# Cooked mods in AssetNav

[AssetNav query index](../AGENTS.md)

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

- `mods` lists the snapshots indexed for this build. Review `stale` and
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
[focused container inspection](../../asset-inspection.md) and the mod's sources.
