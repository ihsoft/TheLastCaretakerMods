# Saved Unreal projects

[AssetNav query index](../AGENTS.md)

## Index a project

Use this layer for development, including changes saved to disk but not yet
committed. AssetNav reads UE 5.8 editor packages through CUE4Parse without
starting Unreal Editor, building a mod or installing it. It uses the installed
game and the matching reader. Combined queries use the [stock catalog](../catalog.md).

```powershell
python -m tools.asset_nav functions BP_HelloWorld --project HelloMacro
python -m tools.asset_nav projects
```

The ID is the directory name under `mods/`. The scan covers saved `.uasset`
and `.umap` files in `Project/Content` and `Project/Plugins/<plugin>/Content`.
Virtual roots are `/Game` and `/<plugin>`. A saved package name that disagrees
with the mount is a diagnostic. Unsaved editor changes, temporary BPT exports,
build scripts and generated cook output are outside this scan. Projects
without saved content have no packages to follow.

Each index lives in `artifacts/asset-nav/steam-<build>/projects/` separately
from [cooked mods](mods.md). A single-project refresh replaces only its own
database. For temporary work, use the same `--run` as the stock catalog.
Queries refresh saved files automatically. Inventory, size and modification
time checks detect added, removed and edited files, but can miss replacements
with preserved metadata. To force a fresh scan, run `index-project ID` or
`index-project --all`. Use these commands to maintain named runs too.

## Relocated cooked parents

For a [maintained cooked parent](../../voyage_tools/docs/release-build.md#inheriting-a-cooked-game-blueprint),
`index-project` uses the `cookedParent` destination and `steamBuildId` in
`Project/StockAssets.json`. It pairs the saved header with its sibling
`.uexp` and selects the reviewed USMAP for that build. A separate reader
loads dependencies from the installed game. Ordinary editor assets stay
isolated. Changes to the recipe, payload or selected mapping invalidate the
project snapshot. Reindex older snapshots of projects with split parents.

Check `cookedParents` in the index report, project inventory or combined
query. `versionMismatch` compares `sourceBuild` with `dependencyBuild`.
Even a complete read can mix versions. Check the original stock package
with [compare](updates.md#trace-schema-changes-to-exports) and refresh the
parent through its producer before release. A missing recipe, payload or
reviewed source mapping leaves an issue. AssetNav never guesses a build
from a filename or a successful parse.

## Coverage and stubs

Check `missing`, `stale`, `coverage` and the list of `stubs` in `projects`.
A partial index may have useful exports. Review the build's `issues` for
individual paths and ordinals. Exit 2 indicates partial results or failed
projects during a batch. Check the JSON before continuing.

Only a primary asset marked [`BlueprintText.Role=stub`](../../BlueprintText/docs/blueprint-workspace.md#editor-stub-identity)
is excluded. Its empty graphs and defaults must not replace the real parent.
Its path can still resolve to stock or another selected project. Unmarked
assets participate in source queries even when a producer later excludes
them. A shared project path does not establish a release conflict.

## Follow source dependencies

```powershell
python -m tools.asset_nav project-users BP_MacroAction --depth 2
python -m tools.asset_nav path BP_HelloWorld BP_MacroAction --project HelloMacro --project MoreMacros
python -m tools.asset_nav lineage BP_HelloWorld --project HelloMacro --project MoreMacros
python -m tools.asset_nav view BP_HelloWorld --project HelloMacro --project MoreMacros
python -m tools.asset_nav callers PlayerInventoryChanged --project MoreMacros
python -m tools.asset_nav get BP_FillTasks Definition --cdo --project MoreMacros
```

`project-users` considers all current project snapshots by default, including
alternative providers. Check `checkedProjects`, `excludedStale` and `missing`.
For a specific graph, select projects explicitly. As with cooked snapshots,
only one provider may replace a given stock path. Keep project and cooked
selections separate. The JSON legend `projectPackages` and the browser's
Project labels identify source packages.

For example, HelloMacro's saved `BP_HelloWorld` inherits from MoreMacros'
`BP_MacroAction`. Include both projects to resolve the parent. A folder name
inside `/Game/Mods/` alone cannot tell you which project supplies it.

Serialized export references retain their ordinal and field. A target found
only in the package header uses ordinal `-1` and an `import` or `soft-path`
entry. Header entries include editor dependencies. The saved Blueprint
bytecode may differ from a fresh compile. For authoring graphs and pins see
[BlueprintText](../../BlueprintText/docs/blueprint-workspace.md). Verify live behavior separately.

## Compare package inventories

```powershell
python -m tools.asset_nav project-diff StableGyro
python -m tools.asset_nav project-diff StableGyro StableGyroCandidate
```

The second ID selects a separately indexed [cooked build](mods.md#index-a-build)
and defaults to the project ID. Inspect `projectOnly`, `cookedOnly` and
`cookedStubPaths` against the actual producer. A matching path need not have
matching contents. A stub path in the build needs inspection because the
producer may have replaced it with another asset. Use `mods` for competing
cooked providers. Use `compare` for changes across Steam builds.
