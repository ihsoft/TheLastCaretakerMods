# More Macros architecture

More Macros routes actions from the game's macro editor to Blueprint
components. Fill Tasks, Harvest Pears and the independently packaged
[HelloMacro](../HelloMacro/ARCHITECTURE.md) share the `BP_MacroAction` parent.

## Action discovery and dispatch

The [stock macro editor](../../docs/voyage-macros-knowledge.md) owns the
picker, bindings and hints. Each provider publishes its definitions and
component metadata in its content plugin registry. The picker finds a
definition by its `Macro` primary ID. The host finds the implementation
by its Blueprint's `GeneratedClass` tag. DML loads
`/Game/Mods/MoreMacros/ModActor` from the host container.

ModActor inherits BP_MacroCore. It waits two seconds after BeginPlay and
repeats that wait while Asset Registry is loading. It scans
`/Game/Mods/MoreMacros/Actions` recursively once and loads generated classes.
The query sets `bSkipARFilteredAssets`
to false so the Blueprint records carrying `GeneratedClass` are visible.
ModActor skips records without the tag and classes outside the
`BP_MacroAction` hierarchy. It attaches each matching component and passes
the instance to the inherited `RegisterAction`. The shared parent lives at
`/Game/Mods/MoreMacros/BP_MacroAction`, outside the scanned tree. Providers
mounted after the scan need a new actor startup.

`BP_MacroCore.RegisterAction` reads the component's inherited `Definition`
and skips missing definitions or icons. `ActionsByIcon` maps each texture
to one `BP_MacroAction` instance. Reusing an icon replaces the previous entry.
On Started, `HandleMacroInput` reads the current slot, skips unassigned
slots and invalid components, and binds the component's `ExecuteMacro`
override to `K2_SetTimerForNextTickDelegate`. The component needs no startup
logic or input bindings.

The inherited `BP_MacroAction.ShowResult(Heading, Message)` waits a separate
engine frame before updating the
[shared macro card](../../docs/voyage-hud-messages-knowledge.md#replacing-a-stock-macro-card).
The delay lets the native unavailable message run first. Multiple results
pending on the same component share the latest heading and message.
The default `ExecuteMacro` reports “Action has no implementation” when
a child omits its override.

## Fill Tasks

Fill Tasks uses the primary ID `Macro:DA_Macro_FillTasks` and the icon
`/Game/Mods/FillTheTasks/T_FillTasks`.

BP_FillTasks sums positive repair part `NeedAmount` values across targets.
It calls `VoyagePlayerState.GetTasks` once to count item requirements,
including tasks hidden from the HUD. Only positive amounts contribute. For a
recipe, multiply each immediate ingredient by the task amount. An item
without ingredients contributes itself. Non-item objectives are skipped.

The destination is the pawn's WeightInventory. Subtract its contents from
the combined requirement for each material. The tracker can include nearby
stock in its availability count, so subtracting each repair's HaveAmount
would undercount what the player still needs to carry.

GetMaterialSources reads the [personal fabricator cache](../../docs/voyage-item-fabrication-and-pickup-knowledge.md#personal-build-menu-and-nearby-materials)
once per invocation and applies the menu's source filters. A missing
fabricator or empty cache supplies no sources. TransferFromStorage snapshots
matching slot indices for traversal and rechecks membership and the current
shortfall as transfers mutate the inventories. The HUD reports units moved
and units still missing across all materials.

After each collection pass, even if nothing moved, `RefreshTaskTracker`
gets the player controller's `VoyageHUD` and follows
`GameStateTopWidgets["Playing"].TaskListWidget`. It calls
`PlayerInventoryChanged()` once on that live list to refresh the visible
task rows. The full Tasks screen owns a separate list. If the HUD, Playing
entry or task list is unavailable, execution continues to `ShowResult`.
The direct refresh was verified in Voyage on Steam build `27024100`.

## Harvest Pears

Harvest Pears is an Inventory action with primary ID
`Macro:DA_Macro_HarvestPears`. `BP_HarvestPears` scans fruit actors within
2,000 cm of the player. It accepts an attached, unmarked pear whose scale is
at least 1 and whose item is `DA_Item_TreeFruit_Pear`.

The result counter separately scans `BP_FarmingSeed` actors within the same
radius and counts those whose `SeedInfo` is `DA_Seed_Coffee`. It includes trees
without ripe or attached fruit. The editor project contains stock tree and
fruit-socket stubs for the `SeedInfo` reference; neither is packaged.

The action adds one pear to the player's `WeightInventory`. Only a positive
`AddItem` result permits removal of the fruit through
`VoyagePersistentSubsystem.DestroyActor` and increments the picked count.
`CollectActor` is not used on the fruit: its detachment path creates a separate
pickup. The HUD title is `Harvest Pears`; the detail is
`Picked/trees: <picked>/<trees>`. Eligibility and the one-pear transaction are
separate graphs beneath `ExecuteMacro`. The tree count was verified in Voyage
on Steam build `27024100`.
