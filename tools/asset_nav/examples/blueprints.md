# Blueprint operations, bindings and calls

[AssetNav query index](../AGENTS.md)

## Blueprint logic

Use the [stock catalog](../catalog.md#stock-package-catalog) for static Kismet bytecode
and serialized bindings. Check the source export with
[strict inspection](../../voyage_tools/docs/asset-inspection.md#strict-python-inspection) before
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

## Blueprint delegate arguments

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
  Other checks remain open. Inspect the [control flow](values.md#blueprint-control-flow)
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

## Blueprint call paths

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
  reference. Use [native evidence](native.md#native-calls-and-subscriptions) separately.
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
