# More Macros architecture

More Macros routes actions from the game's macro editor to Blueprint
components. Fill Tasks is bundled with the host. An extension such as
[HelloMacro](../HelloMacro/ARCHITECTURE.md) can ship independently.

## Action discovery and dispatch

The [stock macro editor](../../docs/voyage-macros-knowledge.md) owns the
picker, bindings and hints. Each provider publishes its definitions and
component metadata in its content plugin registry. DML loads
`/Game/Mods/MoreMacros/ModActor` from the host container.

ModActor inherits BP_MacroCore. It waits two seconds after BeginPlay and
repeats that wait while Asset Registry is loading. It scans
`/Game/Mods/MoreMacros/Actions` recursively once, loads the generated classes
and adds ActorComponents to itself. The query sets `bSkipARFilteredAssets`
to false so the Blueprint records carrying `GeneratedClass` are visible.
Records without the tag and classes outside ActorComponent are skipped.
Reserve this tree for action components. Providers mounted after the scan
need a new actor startup.

In BeginPlay each component calls `RegisterAction(Definition, Self, HandlerName)`
on its owner. BP_MacroCore indexes receivers and names by icon. Reusing an
icon replaces the previous registration. HandleMacroInput reads the current
binding on Started and skips unassigned slots and missing or invalid receivers.
`K2_SetTimerForNextTick` invokes the named parameterless function on the
receiver. Keep the registration string in sync with the function name.

ShowMacroResult waits a separate engine frame before updating the
[shared macro card](../../docs/voyage-hud-messages-knowledge.md#replacing-a-stock-macro-card).
The delay lets the native unavailable message run first. Multiple results
pending on that event share the latest heading and message.

## Fill Tasks

Preserve `Macro:DA_Macro_FillTasks` and the original icon package
`/Game/Mods/FillTheTasks/T_FillTasks` for existing bindings.

BP_FillTasks sums positive repair part `NeedAmount` values across targets.
It also reads `VoyagePlayerState.GetTasks` once, including entries hidden
from the HUD. Only item tasks with a positive amount contribute. For a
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
