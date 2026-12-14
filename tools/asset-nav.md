# AssetNav

AssetNav indexes serialized references, properties and Blueprint logic in the installed
game's stock containers, including maps and plugin mounts. Use the
[Voyage Tools Python environment](release-build.md#python-builds) from the
repository root. Run `python -m tools.asset_nav --help` for commands or add
`--help` after a command for its options.

| Question | Start here |
| --- | --- |
| Which packages use this asset? | [Graph and field evidence](#stock-asset-graph) |
| Where does this value come from? | [Properties and templates](#stock-asset-properties) |
| Why does the HUD show a different row? | [Nested widget overrides](#check-nested-widget-overrides) |
| Which Blueprints call this function, read a field or bind an event? | [Blueprint logic](#blueprint-logic) |
| How do I resume or replace an index? | [Catalog maintenance](#stock-package-catalog) |

## Stock asset graph

Queries read SQLite for the installed Steam build. If the graph is missing,
stale or inconclusive, including zero results, continue with
[focused inspection](asset-inspection.md#find-an-asset-or-query-mappings)
and relevant code. [Building the catalog](#stock-package-catalog) is optional
for asset research.

```powershell
python -m tools.asset_nav find Mooring
python -m tools.asset_nav refs BP_ModuleCable_Mooring
python -m tools.asset_nav users DA_Cable_Mooring --depth 2 --limit 10
python -m tools.asset_nav path BP_ModuleCable_Mooring SM_CableReel_Electric
python -m tools.asset_nav evidence BP_ModuleCable_Mooring SM_Mooring_CableSocket_Out
python -m tools.asset_nav unresolved DA_Cable_Mooring
python -m tools.asset_nav view DA_Cable_Mooring
```

- `find` matches a literal fragment. For other queries give an exact virtual
  package name such as `/Game/Data/Assets/Cable/DA_Cable_Mooring` or a unique
  leaf name. Use the full name when a leaf exists under multiple mounts.
- `refs` follows outgoing links. `users` walks incoming links. The arrows
  always point from the referencing package to its target. Each reached
  package appears once with a shortest hop from the preceding level.
  `path` returns one shortest directed chain from source to destination.
  `--depth` defaults to one hop for lists and six for paths.
- Restrict every hop with `--kind object` (paired ObjectName and ObjectPath),
  `soft` (AssetPathName), `typed` (a type followed by a quoted asset path)
  or `table` (TableId). These identify serialized forms. They do not
  establish whether the game loads a dependency at runtime.
- `evidence` lists occurrences for one directed pair. `ordinal` is the
  original zero-based source export index and `field` is a JSON Pointer
  inside it. `reference` preserves the target path and its object suffix.
  `unresolved` lists occurrences without a matching catalog package.
  List queries return up to 20 rows by default. Use `--limit` to see more.
- The graph excludes same-package references, native script packages and
  arbitrary text. Dynamic references, unsupported representations and
  unreadable exports can leave gaps. Check `coverage`, the parser revision
  and package statuses before drawing conclusions. A negative result applies
  only to the indexed forms and depth. Follow up with focused inspection.
- `view` writes a standalone HTML snapshot under `Tmp/tools/AssetNav/views/`
  once no packages are pending. Each call returns a new file, even for the
  same starting package. Open that file in a modern browser
  with gzip DecompressionStream support. Click a name to navigate, or a count
  to inspect the fields. Regenerate the snapshot after rebuilding the graph.

## Stock asset properties

Use the [stock catalog](#stock-package-catalog) to compare a serialized
instance with its templates or find all readable exports using a value.
If the index is unavailable, incomplete or inconclusive, continue with
[strict inspection](asset-inspection.md#strict-python-inspection) and relevant code.

```powershell
python -m tools.asset_nav objects BP_PlayingWidget --type BP_VoyageTaskListWidget_C
python -m tools.asset_nav props BP_PlayingWidget --object TaskListWidget
python -m tools.asset_nav get BP_ModuleCable_Mooring BlockedErrorText --cdo
python -m tools.asset_nav get DA_Cable_Mooring /Properties/DropVariations/0/RenderAsset/AssetPathName --export 0
python -m tools.asset_nav search bShowAllTasks --value false --type BP_VoyageTaskListWidget_C
```

- `objects` lists readable exports. Select one for `props` or `get` by
  zero-based `--export`, exact `--object` name or `--cdo` (class default
  object). Ambiguous selections require a more specific selector.
- `props` lists visible top-level fields. `get` returns declarations nearest
  first. Each `depth` indexes the `chain` of objects starting with the
  selected export. Check `found` and `stoppedAt` before interpreting absence.
- `search` matches a property name across packages. Each result identifies
  its declaring package and export in `source` and `sourceOrdinal`.
  Filter by export `--type` or exact serialized `--value` (JSON or a plain
  string). JSON numbers compare by value, so `1000000`, `1000000.0` and
  `1e6` match each other. Strings and booleans remain distinct from numbers,
  including inside objects and arrays. The filter applies after resolving
  overrides. Use `--local` for all explicit declarations or `--overrides`
  for those shadowing another declaration, even if their values are equal.
- For lists, `--limit` defaults to 20. Use `--full` only when a value preview
  is insufficient. Property queries read SQLite without launching Unreal.

The nearest declaration in the export's `Properties` wins, including
`false`, zero, null and empty containers. `local` means a declaration on the
selected object with no known serialized ancestor value. `override` means an
explicit declaration shadows an ancestor. `inherited` points to an ancestor.
Resolve a nested JSON Pointer **within the winning top-level value**.
A missing member stays unknown. AssetNav does not merge struct fragments,
append arrays or rebind object references to a live instance.

The reader follows an explicit `Template` first. Only when it is absent
can an exact generated class supply its CDO or a CDO follow its superclass
to the parent CDO. Unreadable targets and cycles stop traversal. Native
defaults, construction scripts and live changes can affect runtime values.

### Check nested widget overrides

A package path can lead through a widget's class defaults even when the
owner overrides a property on its nested widget. Use `--overrides` to find
those owners, `get` to see the value being shadowed and `evidence` to
verify both links on the same owner.

```powershell
python -m tools.asset_nav search ItemWidgetClass --type BP_VoyageTaskListWidget_C --overrides
python -m tools.asset_nav get BP_PlayingWidget ItemWidgetClass --object TaskListWidget
python -m tools.asset_nav get BP_VoyageTaskViewWidget ItemWidgetClass --object TaskListWidget_1
python -m tools.asset_nav users BP_VoyageTaskListWidget --depth 2
python -m tools.asset_nav evidence BP_PlayingWidget BP_VoyageTaskListWidget
python -m tools.asset_nav evidence BP_PlayingWidget BP_VoyageTaskItemLargeWidget_Hud
```

Match `/Class` and `/Properties/ItemWidgetClass/ObjectPath` by source package
and `ordinal`. In `BP_PlayingWidget`, the nested `TaskListWidget` selects
`BP_VoyageTaskItemLargeWidget_Hud` over the class default
`BP_VoyageTaskItemLargeWidget`. Compare with `TaskListWidget_1` in
`BP_VoyageTaskViewWidget`, which inherits the default. Verify each owner
with [strict inspection](asset-inspection.md#strict-python-inspection).
Ordinals are local to a package. Serialized overrides alone cannot establish
live widget state.

## Blueprint logic

Use the [stock catalog](#stock-package-catalog) for static Kismet bytecode
and serialized bindings. Check the source export with
[strict inspection](asset-inspection.md#strict-python-inspection) before
relying on a match. If evidence is incomplete or absent, continue with
the asset and relevant code. Native C++ bodies, runtime subscriptions,
control flow and the active implementation of a virtual call require
separate investigation.

```powershell
python -m tools.asset_nav functions BP_Steering
python -m tools.asset_nav logic BP_Steering GetInteractText
python -m tools.asset_nav calls BP_Steering GetInteractText
python -m tools.asset_nav callers GetAttachParentActor --package BP_Steering
python -m tools.asset_nav reads ModuleComponent --package BP_Steering
python -m tools.asset_nav writes ArgumentName --package BP_Steering
python -m tools.asset_nav reads CopyRT_MID --package Landmass_FunctionLibrary
python -m tools.asset_nav bindings "State Change - Wind Intensity" --package BP_Deco_FlagPole
python -m tools.asset_nav bindings OnInventoryAdd --package BP_Module_MasterRecycler
python -m tools.asset_nav bindings OnClicked --limit 5
```

- `functions` lists readable Function exports. `decoded` means a nonempty
  statement list. `empty` and `unavailable` distinguish an empty list from
  absent or malformed bytecode. `logic` shows all indexed operations in a
  function. `calls` selects its ordinary call sites. Each site keeps its
  source export `ordinal`, enclosing `statement` (CUE4Parse StatementIndex),
  token and JSON Pointer `field`. Sites are in serialization order.
- `callers`, `reads`, `writes` and `bindings` search exact names across
  packages. ASCII case is ignored. Limit the **source** with `--package`.
  Check `owner` and `reference` for same-name matches. In
  `BP_Steering.GetInteractText`, `GetAttachParentActor` identifies
  `Actor` in `/Script/Engine`. The virtual call `GetItemName` carries
  only a name. A native method may have no Blueprint callers at all.
- Reads include instance and default fields plus struct members, including
  fields on temporary structs. Writes follow assignment destinations
  through contexts, members and indexed containers. A member assignment
  can therefore appear for both the member and its enclosing field.
  The receiver of an object access is read. Local slots are excluded.
  Passing a field as an argument can appear as a read even when the callee
  modifies it by reference. A cooked path can retain the field name while
  losing the owner. For example, `CopyRT_MID` is searchable with a null
  `owner` and `reference`. Check the receiver in the source expression.
- `bindings` matches an event or handler. A `bind` creates a delegate.
  A `subscribe` adds one to an event. In `BP_Deco_FlagPole`, the bind of
  `OnWindIntensityChange` immediately precedes the subscription to
  `State Change - Wind Intensity`. The two expressions use the same local
  slot. `binding` points to the bind even when unrelated instructions
  intervene or multiple subscriptions reuse that slot, as in
  `BP_Module_MasterRecycler`. The index also distinguishes unsubscribe,
  clear and broadcast operations.
- Local tracking stops at branches, known entry offsets, unknown statements
  and possible changes to the slot, including calls that receive it as an
  argument. A new bind replaces the previous one. A null `handler` can also
  indicate a delegate passed into the function. For example, inspect the
  callers of `Bind Event to Runtime Tick` in `Ultra_Dynamic_Sky` to see
  who supplies its `Event` parameter. AssetNav does not propagate arguments
  between functions.
- A `declaration` points into a binding export. For component events
  such as `OnClicked`, `owner` is the component property. For animation
  and input bindings, search by animation, action, key, touch event or
  handler. Check the original entry for modifiers and trigger conditions.
- Review `logicCoverage` for the entire catalog. Operations without a
  target name remain visible in `logic` but cannot match by target.
  Missing handlers and unreadable exports also limit negative results.

## Stock package catalog

```powershell
python -m tools.asset_nav build
python -m tools.asset_nav build --retry --limit 100
python -m tools.asset_nav build --run sample --limit 100
python -m tools.asset_nav find Mooring --run sample
```

- `build` (also the default without a command) creates or resumes the catalog
  under `artifacts/asset-nav/steam-<build>/`. Each catalog allows one writer.
  A named `--run` uses a separate directory under `Tmp/tools/AssetNav/`.
  Pass the same name to every command for that catalog.
- `--limit` bounds package attempts for this invocation. Progress commits in
  batches of 50. Resume with `build` to finish pending work. Graph queries
  see committed batches. Blueprint logic requires the completed pass.
  Property queries also require template resolution.
- `--retry` adds previously partial and failed packages after pending work.
  Each is attempted at most once per invocation, fewest attempts first.
  Repeated bounded retries reach later packages even if earlier ones keep
  failing. Retrying the same input may reproduce the same issues.

### Replace a catalog

Queries check the installed Steam build, schema, engine, strict mode,
mapping path, published CUE4Parse revision, ACL mode and stock container
paths before returning data. This checks metadata only. Builds also compare the package
inventory on resume. Plain `build` upgrades matching catalogs to schema 6
in place. Schema 5 needs a new pass over packages with subscriptions or
unsubscriptions. Schema 4 needs packages with Function or supported
delegate binding exports. Schema 3 needs all packages. Changing the
reader revision requires `--rebuild` even during a schema upgrade.
A changed Steam build gets its own directory.

```powershell
python -m tools.asset_nav build --rebuild
```

Use `--rebuild` once to start over for the same build, for example after a
reader change. It discards any **staged** pass. Subsequent plain `build`
commands resume that pass. Allow space for both catalogs. Queries keep
using the active catalog if it still matches the source.

The replacement uses `rebuild.sqlite` and `rebuild.json` until all packages
have been attempted. AssetNav checks export and template counts, SQLite
integrity and source identity before replacing `catalog.sqlite`. A finished
`partial` pass can replace the active catalog. If validation or file
replacement fails, the old database stays in place. Resolve the reported
problem and use `build` to retry. Retire obsolete catalogs when no longer
needed.

### Read coverage and diagnostics

The CLI prints JSON to stdout and progress or diagnostics to stderr.
`report.json` summarizes the active catalog and its last productive pass.
Read `invocation` for that pass and the top-level counts for the whole index.

| Exit | Meaning |
| --- | --- |
| 0 | Successful query, including zero matches, or a complete build. |
| 1 | Execution error. Check the diagnostic and use focused inspection as needed. |
| 2 with JSON | Build has pending work (`incomplete`) or finished with known gaps (`partial`). |
| 2 without JSON | Invalid command or arguments. Check the command's `--help`. |

- The catalog uses [strict inspection](asset-inspection.md#strict-python-inspection).
  Each `packages` row stores a container path and the virtual name from the
  package header when available. Compare `exports` with `readable`. Join
  `issues` by `path`. A null `ordinal` means a package-level issue.
- For ACL animation errors involving `CUE4Parse-Natives`, use the
  [ACL build](toolchain-maintenance.md#cue4parse-and-acl) and rebuild the
  catalog. For unreadable `VoyageScatterPointTile` objects, check the other
  exports in the map cell separately. The available scatter point mappings
  alone do not establish how the game serialized the points.
- `refs` records individual occurrences. The `edges` view groups matching
  occurrences by directed package pair. `graph.links` counts those pairs,
  while `resolved` and `unresolved` count occurrences.
- `objects` preserves export identity, `properties` stores local JSON fields
  and `bases` records the immediate template or the reason traversal ended.
  Use the reader for complete exports.

## Maintaining AssetNav

| Responsibility | Owner |
| --- | --- |
| Stock inventory, strict export recovery and published reader identity | [Voyage Tools inspection](voyage_tools/inspection.py) |
| CLI, source checks, schema upgrades, batches and publication | [asset_nav.py](asset_nav.py) |
| Reference extraction, traversal and offline snapshots | [asset_graph.py](asset_graph.py) and [HTML template](asset_graph.html) |
| Local fields, template resolution, effective values and search | [asset_properties.py](asset_properties.py) |
| Kismet expressions and binding declarations | [asset_kismet.py](asset_kismet.py) |
| Blueprint operation storage and lookup | [asset_logic.py](asset_logic.py) |

Keep game-specific behavior in the repository. Follow the
[toolchain maintenance guide](toolchain-maintenance.md) for reader updates.
Run the focused tests from the repository root.

```powershell
python -m unittest tools.test_asset_nav tools.test_asset_properties tools.test_asset_logic tools.voyage_tools.test_inspection
```

After a change to stored data, compare an isolated `--run` with the active
catalog on matching inputs. Check coverage, individual reference fields
and the nested widget example before replacing the active index.
