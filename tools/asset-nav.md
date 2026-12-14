# AssetNav

AssetNav indexes serialized references, properties and Blueprint logic in the
installed game's stock containers, including maps and plugin mounts. It links
Blueprint classes to USMAP fields, Unreal function registrations and
static evidence of native calls and delegate operations. Use the
[Voyage Tools Python environment](release-build.md#python-builds) from the
repository root. Run `python -m tools.asset_nav --help` for commands or add
`--help` after a command for its options.

## Choose a query

Start from the question you need to answer now. Pick one row, then follow
the evidence. The commands below follow `python -m tools.asset_nav`.
Each linked section gives runnable examples. Specify a command even for
an initial lookup. Running the module without one starts or resumes a build.

| Decision or symptom | First query | What to check next |
| --- | --- | --- |
| I know part of an asset name. | [`find`](#stock-asset-graph) | Use the full virtual package path if several leaves match. Use `view` for an offline browser snapshot. |
| I might replace a shared asset. | [`users --depth 2`](#stock-asset-graph) | Follow consumers further as needed. Use `refs` for dependencies, `path` for a chain, `evidence` for the exact field and `unresolved` for unmatched links. |
| I need a stored value or all assets using it. | [`search` or `objects`](#stock-asset-properties) | Inspect `props` and follow `get` through templates. For a computed value, switch to `origins`. |
| The HUD and full screen disagree. | [`users` on the shared widget class](#check-nested-widget-overrides) | Compare `get --object` on each owner. Match evidence by package and export ordinal. Use [`access`](#instance-access-paths) to find candidate paths to the live instance. |
| I know a field or function name but not the owner. | [`reads`, `writes` or `callers`](#blueprint-logic) | Check [`lineage`, `fields`, `method` or `methods`](#reflected-classes-and-functions) for declarations, flags and signatures. |
| I need to know what an event runs. | [`functions`, `logic` or `calls`](#blueprint-logic) | Follow [`calltree` or `callpath`](#blueprint-call-paths) for inherited implementations. Select the correct `--entry` in a shared event graph. |
| Two callers produce different results. | [`arguments` on the callee](#blueprint-arguments-and-local-values) | Compare actual inputs and output destinations. Use [`origins --hops 2`](#blueprint-values-and-effects-across-calls) to follow a result through helpers. |
| Several writes could supply a value. | [`flow --at` and `origins --at`](#blueprint-control-flow) | Use the statement offset of the **use**. Check which writes reach it and what conditions each requires. |
| I may call a helper or change an event. | [`effects` on the entry function](#blueprint-values-and-effects-across-calls) | Check indirect writes and delegate operations. Narrow with `--target` for one field or event. Inspect opaque calls separately. |
| An update is missing or a handler is passed through a helper. | [`bindings` by event or handler](#blueprint-delegate-arguments) | Check `propagation.routes` even if `handler` is null. Check [`native` and `native-sites`](#native-calls-and-subscriptions) for native registrations, including when Blueprint results are empty. |
| The game updated. | [`compare`](#compare-steam-builds) | Keep the previous catalog. Check reported candidates against actual mod sources. |
| The task is catalog maintenance. | [`build`](#stock-package-catalog) | Read [coverage and diagnostics](#read-coverage-and-diagnostics) before retrying or replacing a catalog. |

**Before drawing a conclusion**, check coverage, truncation and any
`gaps`, `stops` or unresolved targets. Static paths describe possibilities.
Verify the source expression and distinguish it from observed runtime
behavior. If the index is unavailable, stale or inconclusive, including
zero matches, continue with [focused inspection](asset-inspection.md)
and the relevant code. Catalog maintenance is optional for research.

## Stock asset graph

Queries read SQLite for the installed Steam build. Use [focused inspection](asset-inspection.md#find-an-asset-or-query-mappings)
and relevant code for missing or inconclusive evidence.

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
the actual path taken and the active implementation of a virtual call require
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
  indicate a delegate passed into the function. Check
  [Blueprint delegate arguments](#blueprint-delegate-arguments) for
  caller-specific handlers in `propagation.routes`.
- A `declaration` points into a binding export. For component events
  such as `OnClicked`, `owner` is the component property. For animation
  and input bindings, search by animation, action, key, touch event or
  handler. Check the original entry for modifiers and trigger conditions.
- Review `logicCoverage` for the entire catalog. Operations without a
  target name remain visible in `logic` but cannot match by target.
  Missing handlers and unreadable exports also limit negative results.

### Blueprint delegate arguments

Search `bindings` by event or handler. For subscriptions and removals
without a local handler, AssetNav follows delegate inputs through resolved
Blueprint calls. It checks each caller's arguments against required branch
outcomes. Use `--package` to restrict the package containing the operation.
Callers can be in other packages.

```powershell
python -m tools.asset_nav bindings "Runtime Tick B" --package Ultra_Dynamic_Sky
python -m tools.asset_nav bindings "Call UDW Runtime Tick"
python -m tools.asset_nav bindings "High Priority Updates 1" --depth 2
python -m tools.asset_nav bindings "Immediate and Unrepeated Updates" --limit 120
```

On Steam 27024100, `Bind Event to Runtime Tick` chooses A or B using
`Tick A`. The caller supplying `Call UDW Runtime Tick` passes false,
so the subscription appears only under B. Four call sites pass a variable
`Weather Tick`. Both events remain possible for those calls. In the third
example, follow the delegate through `Cache Float` or `Cache Color` and
`Set Apply Property Event Binding`. Check both the group and whether the
operation subscribes or removes the handler.

- The outer `total` counts operation sites. The original `handler` and
  `logicCoverage.subscriptionsWithoutHandler` describe local evidence.
  `propagation.total` counts matching call chains at one site. One handler
  can occur on several chains. A handler search selects its own routes,
  while an event search also shows unresolved routes.
- Read `binding` for the source export, bind location and receiver where
  available. Follow `calls` from the caller towards the operation. Inspect
  `control.required` at each step and at the final site. A `matched` check
  agrees with a known boolean or a byte comparison in a compiled switch.
  Other checks remain open. Inspect the [control flow](#blueprint-control-flow)
  and original expressions before relying on a result.
- `--depth` allows up to eight call boundaries and defaults to four.
  Use zero for the original local search. `--limit` bounds the site list
  and each route list separately. Check both `truncated` fields. A traversal
  limit can make a handler search incomplete even when it returns no rows.
- Review `unresolved`, `stop`, `skipped` and control gaps. For example,
  the last query includes a temporary delegate with no identified assignment at statement
  1339 in `Cache Properties`. Unknown writes, cycles, dynamic dispatch,
  mutable references, delegate storage in fields and native calls can
  leave a chain incomplete. Verify actual registration, removal and
  event delivery on the live instance separately.

### Blueprint call paths

Use `calltree` to follow calls from a receiver package and function.
Use `callpath` to find one shortest static route to an exact function name.
Qualify a Blueprint destination with `--target-package` to require a
specific declaring package. Full package paths and unique leaves work.

```powershell
python -m tools.asset_nav calltree BP_Module_Recycler CanRecycleItem --hide-native
python -m tools.asset_nav callpath BP_Module_Recycler CanRecycleItem CalculateRemainder --target-package BP_Module_MasterRecycler
python -m tools.asset_nav callpath BP_Module_Recycler CanRecycleItem Divide_IntInt
python -m tools.asset_nav callpath BP_Module_Recycler Timeline__UpdateFunc K2_SetRelativeRotation
python -m tools.asset_nav calltree BP_Module_Recycler Timeline__FinishedFunc
```

The Recycler calls `CalculateRemainder` directly from `CanRecycleItem`
and through `GetRemainder`. Both lookups reach the parent Blueprint.
The tree shows both incoming sites, expanding a given receiver, function
and event entry only once. The shortest path takes the first route.

- `source` and `target` identify the implementation. `receiverPackage`
  preserves a different receiver when execution enters a parent.
  `site` identifies the call in the source bytecode.
- `direct` requires the referenced Blueprint package, function export
  ordinal and name to agree. A `native` edge ends at a `/Script/`
  reference. Use [native evidence](#native-calls-and-subscriptions) separately.
- `virtual` and `inherited-virtual` identify the nearest matching function
  on the assumed receiver or its ancestors. A live subclass may override it.
  A call in another object's context needs its own receiver. Check
  `stops` for gaps. `nameOnly` lists up to three same-name exports for
  inspection. Traversal never follows those suggestions.
- Event stubs can share an `ExecuteUbergraph_*` function. `target.entry`
  selects the statement offset passed by that stub. To start inside
  the function, supply `--entry` with an offset from the same build.
  The traversal follows explicit jumps and saved continuations, takes
  both sides of conditions and stops at unsupported transfers. Check
  `gaps`. In the example, the Timeline update reaches rotation calls
  that the finished event does not. Use `calls` for the entire function.
- Both commands default to four hops. Increase `--depth` for longer
  chains. The tree lists edges breadth first, with `--limit` defaulting
  to 20. `--hide-native` omits explicit script references from this list.
  A depth limit or an unresolved target can leave a real path undiscovered.

These routes show possible calls. Ordinary functions contribute all their
indexed sites. The search does not propagate argument values, evaluate
branch conditions or infer delivery through timers and delegates.

### Blueprint arguments and local values

Use `arguments` on the **called** Blueprint function. Each row pairs a
caller's operands with the parameters of the resolved implementation.
Use `origins` to focus on one input or to find assignments inside a function.

```powershell
python -m tools.asset_nav arguments BP_Module_MasterRecycler CalculateRemainder --caller-package BP_Module_Recycler
python -m tools.asset_nav origins BP_Module_MasterRecycler CalculateRemainder ItemCount --caller-package BP_Module_Recycler
python -m tools.asset_nav origins BP_Module_Recycler GetRemainder Remainder
python -m tools.asset_nav arguments Ultra_Dynamic_Sky "Bind Event to Runtime Tick"
```

On Steam 27024100 the Recycler passes two different values for `ItemCount`.
`CanRecycleItem` passes its own `InventoryAmount`. In `GetRemainder`, follow
`base` and `source` from `Data.ItemCount` to the `Value` output of
`Map_GetKeyValueByIndex`. The third query finds three assignments to
`Remainder`. Two write zero. Statement 423 uses the output named
`Renainder` in the parent function. Inspect the branches before deciding
which assignment applies to a particular item.

- For incoming calls, filter by `--caller-package` or exact function name
  with `--caller`. Check `match` for the dispatch evidence and `skipped`
  for unresolved calls or other implementations with the same name.
  Use the caller's export, `site.statement` and `site.field` to verify the
  expression in the original bytecode. A count mismatch gives
  `stop: argument-count` without guessing parameter positions.
- Inputs have a `value`, outputs have a `destination` and mutable references
  have both. A return occupies no operand position. Its destination is
  available for a direct assignment. A const reference can have `OutParm`
  and still be an input. For example, the last query shows the handlers
  supplied as `Event`. Confirm the registration separately.
- For an input, `origins` lists incoming values. For a local, output,
  mutable reference or return, it lists recognized writes in the named
  function. Use `arguments` for the incoming side of a mutable reference.
  Read `source` for a preceding definition and `inputs` for the arguments
  of a call. Native output tracing requires a decoded declaration.
- `--limit` defaults to 20 rows. `--depth` (1 to 8, default 3) expands
  local definitions and call inputs within a function. Add
  [`--hops` to origins](#blueprint-values-and-effects-across-calls) to follow
  resolved Blueprint calls. Tracing follows whole local variables
  across joins when a single definition reaches the use on every path.
  For alternatives in `candidates`, use [origins with --at](#blueprint-control-flow).
  Inspect `stop` for possible writes, unknown signatures and depth limits.
  Partial updates and aliases can hide writes. Check `state` for empty or
  unavailable bytecode.
  An empty result leaves the value unknown.

### Blueprint values and effects across calls

Use `origins --hops` for a value and `effects` for possible changes made by
a function and its callees. Both use the existing function index. Choose
the receiver package to preserve dispatch through inherited functions.

```powershell
python -m tools.asset_nav origins BP_Module_Recycler CanRecycleItem RemainderAmount --hops 2 --depth 6
python -m tools.asset_nav origins BP_Module_Recycler GetRemainder Remainder --at 552 --hops 1 --depth 6
python -m tools.asset_nav origins BP_Module_MasterRecycler CalculateRemainder ItemCount --caller-package BP_Module_Recycler --hops 2
python -m tools.asset_nav effects BP_Module_MasterRecycler OnInventoryAdd_Event --target CurrentProgressMax
```

On Steam 27024100 the first query shows two inputs to `SelectInt`.
One can come through `GetRemainder`. Inspect its `alternatives` and
`gaps` because some paths lack a known assignment. The other uses
`CalculateRemainder` directly with `InventoryAmount`. In the second
query, follow the write at 423 into the parent's `Renainder` result.
The bytecode calls integer division, multiplication and subtraction.
The two zero writes are separate alternatives.

- A positive `--hops` expands Blueprint returns and output arguments.
  A call's `inputs` hold the expressions at that site. Its `result` lists
  definitions that can reach a return. A parameter's `argument` summarizes
  the supplied value. For an input query, inspect `value` for each caller
  and `forwarded` for another incoming parameter. Caller filters apply
  to the first boundary. With zero hops, `origins` retains its original
  [local and incoming modes](#blueprint-arguments-and-local-values).
- `effects` lists indexed property writes, output assignments and delegate
  subscription, removal, clear and broadcast operations. Use `--target`
  for an exact field, output or event name. Each row retains a call
  `path`, argument values and required branch outcomes. Multiple paths
  can reach the same instruction. Use `origins` for deeper value analysis
  and `bindings` to follow a delegate to its handler.
- In the fourth example, the event stub copies `Amount` at 18 and enters
  the shared graph at 7091. The graph passes that value to `AddToProgressMax`.
  The write at 102 requires `IsRecyclingFromInventory` to be false.
  `frameCopies` records consecutive copies immediately before the call
  that target this exact graph export. A later write can replace a copy.
  To start in an event graph, supply `--entry`.
- `--hops` accepts 0 to 8 and defaults to 3 for `effects` and 0 for
  `origins`. Local `--depth` defaults to 5 and 3 respectively. The default
  `--limit` is 20. Inspect `truncated`, `stops`, `skipped`, `gaps` and
  individual `boundary` values. Recursion, expansion limits, unknown
  receivers, aliases and partial container updates can hide sources or
  effects. A native call can expose its arguments while its implementation
  remains opaque. A missing output write leaves the result unknown.
  Check the original export and verify the actual path in the game.

### Blueprint control flow

Use `flow` to list reachable branches, their boolean expressions and
successors. Use `--at` to inspect a particular **statement offset** from
the same build. This is the `statement` in a call or assignment, distinct
from the array index in `field`.

```powershell
python -m tools.asset_nav flow BP_Module_Recycler GetRemainder --depth 4
python -m tools.asset_nav flow BP_Module_Recycler GetRemainder --at 306 --depth 4
python -m tools.asset_nav origins BP_Module_Recycler GetRemainder Remainder --at 552 --depth 4
```

On Steam 27024100 the call at 306 requires both validity checks to pass.
The third query walks backwards from just before the return at 552.
It stops at the last recognized write on each path. Check each row's
`control.required` for the outcomes needed to reach that write.

| Write | Required outcomes | Source of `Remainder` |
| --- | --- | --- |
| 423 | Actor valid at 29 and its VoyageBaseInventoryComponent valid at 123 | `CalculateRemainder` output `Renainder` |
| 478 | Actor invalid at 29 | Zero |
| 529 | Actor valid at 29 and component invalid at 123 | Zero |

- `arguments` and `origins` include control evidence for each reported site.
  `required` contains outcomes shared by all modeled paths to that statement.
  A loop can visit a test more than once. An empty list can mean that paths
  have merged. Conditions are necessary along the modeled paths and do not
  establish that a path is feasible or ran in the game. Both branches are
  explored even for literal conditions.
- `origins --at` applies to locals and output slots. Check `stops` for paths
  with no definition or a possible intervening write. Conditions on a write
  describe reaching the write itself. Further checks may precede the use.
  Review `gaps` for invalid transfers, unsupported instructions and traversal
  limits. Where control flow is incomplete, local tracing can still show
  evidence from a straight-line block.
- For `ExecuteUbergraph_*`, supply `--entry` to `flow` or `origins --at`.
  Use the offset from an event stub or an explicit `LatentActionInfo` callback
  targeting this function on self. For example, on Steam 27024100,
  `arguments BP_Inventory_Container_Base SpawnInitialLoot --caller-package BP_Inventory_Container_Base`
  shows entry 30 and `resumeSites` containing 428. Inspect statement 428
  separately to understand what requested the continuation. The entry alone
  cannot establish that the callback ran.
- When several entries reach a site, check `control.entries` and
  `resumeEntries`. Run `flow --entry` for each relevant offset. Saved
  continuations are tracked separately per path. Dynamic entry points
  and delivery through timers or delegates may be missing.

### When a Blueprint search returns no bindings

**Zero Blueprint matches leave native subscriptions unknown.** A private
reflected callback can exist without a serialized Blueprint caller or
binding. Check [registered functions](#reflected-classes-and-functions)
for its owner, flags and signature. Then check [native calls and subscriptions](#native-calls-and-subscriptions).
A declaration alone cannot establish that a live instance receives notifications.

## Instance access paths

Use `access` when you know the owning Blueprint and the widget class but
need a path to an instance. Supply two package names or full package paths.
Results are static candidates in order of increasing field count.

```powershell
python -m tools.asset_nav access BP_VoyageHUD BP_VoyageTaskListWidget
python -m tools.asset_nav access BP_VoyageCentralWidget BP_VoyageTaskListWidget
python -m tools.asset_nav methods PlayerController --name GetHUD
```

The first query starts with an existing HUD. `GetHUD` returns the base
`HUD` type. Check the actual player controller, HUD validity and subclass
before using the following steps.

1. The HUD class default selects `BP_PlayingWidget` through
   `GameStateTopWidgetClasses["Playing"]`. Its key is a string.
   The candidate **instance** lookup is `GameStateTopWidgets["Playing"]`,
   keyed by name. Both declarations constrain the same widget base type.
   Verify that the game populated the entry under that key and that the
   object is valid and of the expected class.
2. On that object, check `TaskListWidget`. The declared field on
   `VoyageGameStateWidget` and the [nested widget](#check-nested-widget-overrides)
   in the Playing tree agree on the type. The second query instead goes
   through `BP_VoyageTaskViewWidget.TaskListWidget_1` on the Tasks screen.
   Both paths end at the same class. Check the bound widget on the right owner.

Read `steps` to evaluate each match. `requires` lists runtime checks still open.

- `paired-fields` links a class selector to a possible object field by
  owner, naming convention (`XClass` and `X`, or `XClasses` and `Xs`),
  compatible shape and matching registered value class. `selection.source`
  identifies the effective serialized default. `selection.entry` is the
  zero-based map entry. Only string and name keys are supported.
- `tree-and-name` requires a unique widget name matching an object field.
  `template.treeExports` follows the generated class, widget tree, root and
  panel slot/content links to the template export. `tree-name-and-type`
  also checks the registered field type against the child class hierarchy.

`--depth` defaults to four field accesses. `--limit` defaults to 20 paths.
The search skips cycles and cannot follow arbitrary assignments, factory
calls or dynamically added children. With mapping-only coverage, paired
fields are unavailable. For an older catalog run plain `build` to add
field types without rescanning packages. Empty results leave access open.

**A path cannot establish live state or subscriptions.** The
[Fill Tasks example](../mods/MoreMacros/ARCHITECTURE.md#fill-tasks) records
the separate in-game verification. A successful direct refresh does not
explain a missed notification.

## Reflected classes and functions

Use these queries even when the Blueprint has no visible call site.

```powershell
python -m tools.asset_nav method PlayerInventoryChanged
python -m tools.asset_nav methods BP_VoyageTaskListWidget --name PlayerInventoryChanged
python -m tools.asset_nav lineage BP_VoyageTaskListWidget
python -m tools.asset_nav fields BP_VoyageHUD --name GameStateTopWidgets
python -m tools.asset_nav fields BP_PlayingWidget --name TaskListWidget
```

- `method` finds an exact function name across owners. In the HUD example,
  `UVoyageBaseBadgeWidget` takes an `InPlayerState` argument. The registration
  on `UVoyageTaskListWidget` is private, native, returns `void`, takes no
  arguments and lacks `BlueprintCallable`. Check the stock flags even when
  [editor declarations](../mods/MoreMacros/BUILD.md#editor-declarations)
  expose more access.
- `lineage` follows exported Blueprint parents, then the USMAP hierarchy.
  Supply a full Blueprint package, unique leaf or generated class name,
  USMAP class name or registered C++ class name. Check `stoppedAt`. A
  generated class needs a unique export name and matching USMAP parent to
  contribute local declarations. When `mapped` is false, known ancestors
  can still supply declarations.
- `fields` and `methods` list declarations on the selected class and its
  ancestors, nearest first. Use `--local` for just the selected class,
  `--name` for an exact case-insensitive member name and `--limit` to
  change the default of 20 results. Private declarations on a base class
  retain their original access.
- `fields` reports USMAP types and serialization slots. For example,
  `VoyageHUD` declares `GameStateTopWidgets` as `Map<Name, Object>`.
  When the shipping registration also identifies the target,
  `valueKind` distinguishes a class from an object and `valueClass`
  supplies its type constraint. For maps these describe the value.
  [Property queries](#stock-asset-properties) can return no serialized
  value for this field. Neither query shows the contents of a live map.
- `methods` reads reflected functions from the shipping image. Use
  [`functions`](#blueprint-logic) for Blueprint scripts. The `native` flag
  is independent of registration. `dataSectionOffset` identifies the
  registration record relative to the start of `.data`. It gives no
  location for the function body.

Read `signature` before relying on parameters. `decoded` reports Unreal
property types and flags. For example, `out` records `CPF_OutParm` and may
also appear on a const reference. Exact C++ spelling can differ. `partial`
keeps available details when a type target is unknown (`?`) or a delegate
or field path lacks a full description. `unavailable` provides a reason.
An unknown signature gives no evidence about the number of arguments.

Check `reflection` for sources, counts and signature coverage. The Win64 UE 5.8
reader requires a mapped owner and matching class link and function registration.
`unmatchedLinks` counts gaps among the links recognized on those owners.
Unreflected C++ functions and unsupported layouts can escape the index.
With `mapping-only` status, `lineage` and `fields` remain available. Function
queries report the diagnostic. Continue with [focused inspection](executable-inspection.md)
when coverage is insufficient.

## Native calls and subscriptions

Use `native` with a class or Blueprint package and an exact callback name.
Use `native-sites` to search all owners by callback name. Add `--event`
to search resolved event fields. Use `--candidate-event` separately to
investigate tentative matches. These queries read SQLite.

```powershell
python -m tools.asset_nav native BP_VoyageTaskListWidget PlayerInventoryChanged
python -m tools.asset_nav native-sites PlayerInventoryChanged
python -m tools.asset_nav native-sites OnInventoryChanged --event
python -m tools.asset_nav native-sites OnInventoryChanged --candidate-event
python -m tools.asset_nav native-sites PlayerTaskAdded --event
python -m tools.asset_nav native-sites OnProgress
python -m tools.asset_nav native-sites BuildUI
python -m tools.asset_nav native-sites OnInventoryRemove
```

In the HUD example, `PlayerInventoryChanged` has direct call matches for
`GetTasks`, `PlayerTaskChanged` and `PlayerRepairTaskChanged`. The binding
site checks the result of `GetInventory(PlayerInventory)`. A null result
skips both the add and the immediate call on that path. The event search
also finds a separate callback for `GetInventory(PlayerVault)`. Always
check the source argument before choosing the inventory to investigate.
For `PlayerTaskAdded`, the earlier `GetTotalNumTasks` call on the same
object identifies `VoyagePlayerState` as the source type. Several task
events share this source in the same function.

### Read the evidence

- `dispatch.thunkRva` identifies the Unreal dispatch wrapper. A recognized
  direct call or jump after argument processing supplies a candidate
  `targetRva`. A wrapper can contain inlined logic or indirect dispatch.
  A missing target leaves the implementation unresolved.
- `callMatches` identifies direct calls in the target's code range whose
  destination matches a single indexed wrapper transfer. Inlining, shared
  compiler helpers and unrecognized wrappers limit attribution. Check
  `scan`, `directCalls` and `indirectCalls`. Even a complete range can
  contain mutually exclusive branches. These matches do not establish
  execution order, reachability or every effect.
- `delegateSites` lists recognized attempts to add a callback unless already
  present (`addUnique`) or remove a matching pair (`remove`). `name-only`
  can belong to another class, including in a class-scoped query.
  `same-receiver-call` means an immediate direct call matches the callback
  on the same receiver register. The call is separate from event delivery.
- `form` distinguishes a direct helper call from an inline removal. For
  the latter, `comparisonRva` locates the receiver lookup and `siteRva`
  locates the count decrement on the matched path. A search for a pair
  alone cannot establish removal.
- `source.kind` identifies a returned object (`return`) or a prior call on
  the same object (`receiver`). `eventOwner` declares the matching multicast
  field, which may be inherited. Only rely on a local null check when
  `condition` is present. Earlier conditions and caller behavior remain
  open. Local tracing stops at register clobbers and control flow joins.
  A branch to the field load itself still executes that load. A branch
  that can bypass the load breaks the trace.
- `eventCandidate` uses a possible callback owner's object field and that
  field's declared type to interpret the two member offsets. The assumed
  receiver class still needs independent verification. These results are
  excluded from `--event`. Neither search covers sites whose event remains
  unknown. Try the callback name and inspect the source when in doubt.
- `weakReference` records a recognized weak pointer lookup. Its optional
  `receiverFieldOffset` identifies the field address passed to the lookup.
  To get an `eventCandidate` with `fieldKind: WeakObject`, the field's
  declared type must also lead to a unique matching multicast field.
  For example, inspect `SourceInventory` in the `BuildUI` results.
- `counterpartHint` links a possible add/remove pair by `siteRva`. It
  requires one indexed native callback owner, one add and one removal at
  the same member offset, and no conflicting local evidence. Its nested
  `event` belongs to the **other** site. For example, the removal for
  `OnInventoryRemove` points to an add with a known event. This link
  cannot establish that both operations use the same inventory instance.
  Neither event filter uses the hint.
- `--limit` bounds each list independently, default 20.
- RVAs are relative to this build's image base. For a specific instruction
  question use [executable inspection](executable-inspection.md) on the
  same build. The declaration's `dataSectionOffset` uses a different origin.

**Active subscriptions remain unknown.** These patterns cover a subset of
Win64 UE 5.8 code generation. In particular, removals, bulk cleanup, sparse
delegates and indirect calls can be missed. Zero matches leave native
behavior open. Check focused evidence and, when needed, the live instance.

### Build native evidence

Plain `build` adds the native index to a matching completed catalog without
revisiting packages. The optional decoder uses `pefile` and `capstone` from
the Python environment or `.tools/energy-inspection-python/`. See
`reflection.behavior` in the report and `nativeCoverage` in query results.
Compare `directHelperCalls` with `delegateSites` to identify calls with
unresolved arguments. Subtract `inlineRemovals` from the removal count for
that comparison. `namedEvents` and `candidateEvents` count separate sets
of sites. `weakReferences` counts lookups, including `weakFieldOffsets`
with a traced receiver field. `counterpartPairs` counts pairs once.
`counterpartEventHints` counts sites without a resolved event whose
counterpart has one. These diagnostics overlap the site counts.
An unavailable decoder leaves
the rest of the catalog usable and reports the reason. Restore the
dependencies and rerun `build`, or continue with focused inspection.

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
  child has no local edits. Check [properties](#stock-asset-properties)
  and [consumers](#stock-asset-graph) for the affected package.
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
  see committed batches. Blueprint logic and reflection require the completed pass.
  Property queries also require template resolution.
- `--retry` adds previously partial and failed packages after pending work.
  Each is attempted at most once per invocation, fewest attempts first.
  Repeated bounded retries reach later packages even if earlier ones keep
  failing. Retrying the same input may reproduce the same issues.

### Replace a catalog

Queries check the installed Steam build, schema, engine, strict mode,
mapping path, published CUE4Parse revision, ACL mode and stock container
paths before returning data. This checks metadata only. Builds also compare the package
inventory on resume. Plain `build` upgrades matching catalogs to schema 9
in place. It revisits packages with missing function data to store
parameter declarations, compressed bytecode and entry offsets in
`function_data`. From schema 7 it also revisits packages with calls lacking a
`/Script/` reference or an event graph. From schema 6 it also revisits
packages with direct native class parents.
Schema 5 additionally needs packages with subscriptions or unsubscriptions.
Schema 4 also needs packages with Function or supported delegate binding
exports. Schema 3 needs all packages.

The reflection index records the path, size and modification time of the
mapping and shipping executable. If only the executable changed, verify the
installed build and run `build` to refresh registrations. Use `--rebuild`
after replacing a mapping or changing the reader revision, even during a
schema upgrade. A changed Steam build gets its own directory.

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
| Cross-build evidence and local mod review | [asset_compare.py](asset_compare.py) and [asset_impact.py](asset_impact.py) |
| Reference extraction, traversal and offline snapshots | [asset_graph.py](asset_graph.py) and [HTML template](asset_graph.html) |
| Local fields, template resolution, effective values and search | [asset_properties.py](asset_properties.py) |
| Kismet expressions and binding declarations | [asset_kismet.py](asset_kismet.py) |
| Blueprint operation storage and lookup | [asset_logic.py](asset_logic.py) |
| Blueprint event entries, call receivers and traversal | [asset_call_sites.py](asset_call_sites.py) and [asset_calls.py](asset_calls.py) |
| Blueprint parameters, expressions and local definitions | [asset_values.py](asset_values.py) and [asset_arguments.py](asset_arguments.py) |
| Blueprint branches, saved continuations and reaching writes | [asset_control.py](asset_control.py) |
| Values, effects and branch checks across Blueprint calls | [asset_interprocedural.py](asset_interprocedural.py) and [asset_conditions.py](asset_conditions.py) |
| Blueprint handlers passed through function parameters | [asset_blueprint_delegates.py](asset_blueprint_delegates.py) |
| Class hierarchy, declaration storage and queries | [asset_native.py](asset_native.py) |
| Instance field candidates and UMG tree traversal | [asset_access.py](asset_access.py) |
| Win64 UE 5.8 registration tables and signatures | [asset_registration.py](asset_registration.py) |
| Native evidence, storage and queries | [asset_behavior.py](asset_behavior.py) |
| Dispatch wrappers, direct transfers and calls | [asset_dispatch.py](asset_dispatch.py) |
| Native delegate sites, event fields and guards | [asset_delegates.py](asset_delegates.py) |
| Local register tracing for delegate arguments | [asset_flow.py](asset_flow.py) |

Keep game-specific behavior in the repository. Follow the
[toolchain maintenance guide](toolchain-maintenance.md) for reader updates.
Run the focused tests from the repository root.

```powershell
python -m unittest tools.test_asset_nav tools.test_asset_properties tools.test_asset_logic tools.test_asset_calls tools.test_asset_arguments tools.test_asset_blueprint_delegates tools.test_asset_interprocedural tools.test_asset_native tools.test_asset_behavior tools.test_asset_access tools.test_asset_compare tools.voyage_tools.tests.test_inspection
```

After a change to stored data, compare an isolated `--run` with the active
catalog on matching inputs. Check coverage, individual reference fields
and the nested widget example before replacing the active index.
