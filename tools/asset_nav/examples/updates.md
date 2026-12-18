# Reviewing a game update

[AssetNav query index](../AGENTS.md)

## Compare Steam builds

Keep the last known stock catalog until the update review is complete.
After updating the game and selecting its reviewed mapping, use the previous
Steam build ID as the baseline. With a retained `27024100` baseline, run
these commands from the repository root.

```powershell
python -m tools.asset_nav compare 27024100
python -m tools.asset_nav compare 27024100 --package BP_VoyageTaskListWidget --depth 2
```

With one ID, AssetNav refreshes the installed target and its registered
cooked snapshots as needed before opening the comparison.
With two IDs, `compare <before> <after>` reads both retained catalogs
offline. Equal IDs provide a self-check. `--run` selects a temporary
**target** only. Both inputs must have schema 7, 8 or 9, matching
embedded build IDs and no pending packages. Comparison opens read-only
transactions. Explicit historical inputs stay unchanged. A missing
baseline leaves the historical comparison unavailable.
Comparison uses the shared operation data. It excludes entry routing,
receiver metadata, function signatures and raw bytecode operands.

### Interpret the comparison

- `summary` counts added, removed, changed, unchanged and inconclusive
  packages by full virtual name. A rename can appear as removal and
  addition. Use `--package` with a full name or a unique leaf across
  both inventories. The filter applies to totals and mod review.
- Check `readerChanges`, both source records and `mappingPathChanged`
  first. Differences in engine, CUE4Parse, strict mode or ACL mark the
  observations `reader-dependent`. Mappings normally differ across
  builds. A matching reader still cannot prove that a difference came
  from game behavior.
- `inconclusive` covers partial or failed reads, missing names and
  unavailable function bytecode. A lost header can match by container
  path. `coverageChanges` counts differences in these packages' recorded
  coverage. Check them separately, especially for mods replacing those
  packages. They do not contribute content changes or mod matches.
  `missingParentNames` counts otherwise identical exports with a parent
  label absent on one side, for example after a partial schema upgrade.
  Two different known labels still count as a change.
- `packagesByCategory` counts affected packages per category, with overlap.
  `differences` compares export metadata, local serialized properties,
  cross-package reference sites, function states and statement counts,
  and indexed Blueprint operations. Locations use export ordinals and
  field paths. Reordering exports can move many sites. Check object
  identity before attributing a field change. JSON object key order
  is ignored. Array order matters.
- Unchanged means equal **indexed evidence**. Unindexed bytecode operands,
  bulk data, native implementations and runtime behavior can change.
  Inherited values can change through a modified template even when the
  child has no local edits. Check [properties](assets.md#stock-asset-properties)
  and [consumers](assets.md#stock-asset-graph) for the affected package.
- `--limit` defaults to 20 packages, examples per category and evidence
  paths per mod. Counts and mod review include changes beyond the displayed
  packages. Long strings in examples are previews.

## Prioritize cooked mods

Before comparing, [index the relevant containers](mods.md#index-a-build)
against the target build, including old builds still in use. `compare`
reads the target's existing snapshots. It never scans an installation for
mods or infers the build used to cook a container. Check
`compatibility.indexedMods` and `staleMods` first. Missing and stale
snapshots provide no cooked evidence.

1. Check `compatibility.readErrors` for actual read failures by mod, package
   and export ordinal. Inspect the original diagnostic. Errors can have
   causes other than a layout change.
2. Review `compatibility.directOverrides` for cooked paths present in
   either stock inventory, including removed paths. Compare `cookedStatus`
   with `stockChange`. Failed or partial replacements appear first.
   `byStockChange` includes rows beyond the display limit.
3. Follow `stockSchemas` for the original packages and `cookedSchemas`
   for readable mod exports against the target mapping. A failed mod
   export has no inspectable fields. Its stock counterpart is a lead,
   never evidence of the unreadable bytes. Check `schemas.state` for
   unavailable or mismatched mappings.
4. Check [local source candidates](#review-mod-candidates) separately.
   Confirm actual package providers and load order before assigning blame.

With `--package`, the review filters by that stock path. Check
`compatibility.schemas.stock` for the two sets of export examples.
Use the unfiltered report for mod-only packages such as renamed parents.

### Check cooked schema coverage

`compatibility.cookedSchemas` includes every current mod snapshot, even
when no export matches a changed schema. With `--package`, only providers
of that path appear and all counts refer to that package. `total` and
`byCoverage` count mods before `--limit`. The counts `withReadErrors`,
`withUnmapped` and `withMatches` can overlap.

- Compare `readable` and `unreadable` with `declared`. A single read error
  can hide several exports. If a header lacks an export count, `declared`
  and `unreadable` are null. Check `unknownSizePackages` and `readErrorPackages`.
- `unmapped` counts readable exports whose type is absent from the target
  USMAP. Check `unmappedTypes` and `unmappedTypesTruncated`. A mod can
  define its own Blueprint classes outside the stock mapping.
- `exports` counts readable exports with a route to a changed schema.
  `coverage` is `complete` when all exports were read and their types mapped,
  `partial` when only some could be checked, and `unavailable` when none
  could be checked due to gaps or missing mappings. If the schema comparison
  itself is unavailable, match and unmapped counts are null.

For example, the old ScopeFix snapshot checked against Steam 27464364
had one readable export and two unreadable ones. Zero schema matches
applied only to the readable export. Check `readErrors` for the failed
RedDot and ElectricRifle exports.

## Compare USMAP layouts

Use exact USMAP names for classes and structs. Two Steam IDs select reviewed
mappings offline. Omit the second to use the installed build. The layout
query alone works without a stock catalog.

```powershell
python -m tools.asset_nav schema-diff 27024100 27464364
python -m tools.asset_nav schema-diff 27024100 27464364 --type VoyageItemDropVariation
python -m tools.asset_nav schema-diff 27024100 27464364 --type VoyageButtonInfoContainerWidget
```

Compare local slot counts, immediate parents, field types, zero-based slots
and fixed array extents. A pure move is `shifted`. A rename can appear as
removal and addition. With `--type`, check `lineage` for ancestor offsets.
Each offset includes the local spans of all preceding types, including
gaps. An unchanged local layout can inherit a changed parent. Enum member
values, native serializers and runtime behavior are outside this comparison.
Raise `--limit` for truncated types, fields, exports and routes.

## Trace schema changes to exports

```powershell
python -m tools.asset_nav schema-diff 27024100 27464364 --type VoyageItemDropVariation --users
python -m tools.asset_nav compare 27024100 27464364 --package DA_Weapon_ElectricRifle
python -m tools.asset_nav compare 27024100 27464364 --package BP_VoyageIngameBoatHud
```

`--users` needs both retained catalogs. Each build uses its own type
graph. It follows inheritance and embedded structs through containers,
including map keys and values. With no `--type`, it checks all changed,
added and removed layouts. A nested route requires a locally stored outer
field. Its array can be empty or an inner field absent. A class route
does not prove a specific field was serialized. Treat type-name matches
as candidates, especially for repeated Blueprint names. Check `unmapped`
and catalog coverage. Missing exports and unrecorded values leave gaps.

On these builds, the rifle used by ScopeFix reaches
`VoyageItemDropVariation` through `VoyageItem.DropVariations`. The struct
grows from four slots to five with `FarProxyMesh` at slot 1. In contrast,
the stock boat HUD's indexed data stays equal. Exports 1 and 2 use
Blueprint classes derived from `VoyageButtonInfoContainerWidget`, where
`PairKeyFirstActions` occupies slot 12 and `ShowPrimaryKey` moves to 13.
Check [relocated parents](projects.md#relocated-cooked-parents) separately.

## Review mod candidates

`modReview` checks the current local `mods/` tree against differences,
including uncommitted sources. It skips the scan when there are no content
changes. Check `scanned`, `noSources` and `unreadable` for coverage.

1. `project-path` matches a project asset under `Project/Content` or
   `Project/Plugins/<plugin>/Content` to a stock virtual package.
   Check whether it is an editor stub or part of the release.
2. `package-string` finds a stock path in project assets or source files
   in the mod root, Build, Scripts, Project/Source or Project/EditorSupport.
   Paths follow references within one catalog at a time. `--depth` sets
   the maximum number of stock hops from either kind of evidence
   (default 1, range 0 to 3). Each changed package gets one example path.
3. `parent-name` is a weaker hint. A local string names a changed
   Blueprint's direct native Voyage parent. Multiple classes may share
   that parent. This hint never seeds a dependency walk.

String matches use ASCII spellings and can include unused code. Dynamic
paths, generated edits, nonstandard layouts and native interactions can
be missed. Verify each candidate in its own build workflow. No match
establishes compatibility or rules out an impact.
