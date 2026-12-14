# Reviewing a game update

[AssetNav query index](../AGENTS.md)

## Compare Steam builds

Keep the last known stock catalog until the update review is complete.
After updating the game and selecting its reviewed mapping, build the new
catalog. Use the previous Steam build ID as the baseline. For example,
with a retained `27024100` baseline, run from the repository root:

```powershell
python -m tools.asset_nav build
python -m tools.asset_nav compare 27024100
python -m tools.asset_nav compare 27024100 --package BP_VoyageTaskListWidget --depth 2
```

With one ID, AssetNav checks the target against the installed game.
With two IDs, `compare <before> <after>` reads both retained catalogs
offline. Equal IDs provide a self-check. `--run` selects a temporary
**target** only. Both inputs must have schema 7, 8 or 9, matching
embedded build IDs and no pending packages. Comparison opens read-only
transactions and never upgrades or rebuilds either input. A missing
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

### Review mod candidates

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
