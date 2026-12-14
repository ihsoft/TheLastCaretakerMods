# Blueprint values, effects and branches

[AssetNav query index](../AGENTS.md)

## Blueprint arguments and local values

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

## Blueprint values and effects across calls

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

## Blueprint control flow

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
