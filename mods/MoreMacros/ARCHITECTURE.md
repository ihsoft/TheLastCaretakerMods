# More Macros architecture

More Macros routes actions from the game's macro editor to Blueprint
components. Fill Tasks, Harvest Pears and the independently packaged
[HelloMacro](../HelloMacro/ARCHITECTURE.md) share the `BP_MacroAction` parent.

## Action discovery and dispatch

The [stock macro editor](../../docs/voyage-macros-knowledge.md) owns the
picker, slot assignments and hints. Each provider publishes its definitions
and component classes in its own content plugin registry. The host requires no
startup actor, DML or runtime native module.

The host overrides only the eight `IA_Macro1` through `IA_Macro8` input
actions. Keep the stock mapping contexts intact. Another mod replacing the
same action can displace its trigger. Each action has a `BP_MacroTrigger`
with a zero-based slot. `UpdateState` compares the current value with
`LastValue` and dispatches only on the rising edge. It resolves the player
controller from the input object's outer and uses it as the world context.

1. `HandleMacroInput` reads the live `VoyageAccountSubsystem.Save.Macros`
   array and matches `InputSlot`. It neither loads nor writes a save file.
2. For `Macro:DA_Macro_<Action>`, derive the name `BP_<Action>_C`.
   `DiscoverActions` recursively queries `/Game/Mods/MoreMacros/Actions/`
   and compares registry `AssetName` values as names. Include loaded and
   on-disk records. A loaded class may lack a Blueprint's `GeneratedClass`
   tag, so a tag-only lookup can fail on repeat presses.
3. Resolve only the matching class. `AttachAction` checks the
   `BP_MacroAction` parent, adds one component to the controller and calls
   `ExecuteMacro` immediately. No action instance survives for reuse.

The trigger resets `bConsumedPress` on a fresh press and sets it after
dispatch. It returns `None` for release and for a handled press through
the hold, otherwise `Triggered` while actuated. The [stock mapping
trigger](../../docs/voyage-macros-knowledge.md#binding-and-presentation)
can still start native execution.

## Extension contract

Use one unique action name across all providers, ignoring case. Pair
`/Game/Data/Assets/Macros/DA_Macro_<Action>` with a child named
`BP_<Action>` anywhere below the actions directory. Subfolders do not
disambiguate names. Set the child's inherited `Definition` to the matching
asset for editing. The icon and localized display name are presentation only.

Keep the shared parent at `/Game/Mods/MoreMacros/BP_MacroAction`. Override
the parameterless `ExecuteMacro`. Finish once with `ShowResult(Heading, Message)`
on Self. A silent action must destroy its own component. The default
implementation reports “Action has no implementation”.

`ShowResult` saves the text, waits with `DelayUntilNextFrame`, resolves the
live controller and updates the [shared macro card](../../docs/voyage-hud-messages-knowledge.md#replacing-a-stock-macro-card)
once. It destroys the component after the write or if the controller is
unavailable. A brief flicker can precede the result.

## Input and account declarations

The eight input assets mirror the stock Boolean actions and their
`PlayerMappableKeySettings_0` on Steam build 27024100, UE 5.8.2. Preserve
`Macro1` through `Macro8`, the `ST_Keybinds` label and description references
and the `Macros` category in `ST_KeybindsCategories`. Check the stock assets,
their consumers and the cooked overrides when the game changes.

The [generated account mirror](Project/EditorSupport/Source/Voyage/RuntimeContracts.h)
declares the subset needed for Blueprint field reads. The reviewed mappings
supply `Save`, `Macros`, `InputSlot` and `MacroItem`. Native slot lookup and
in-game dispatch establish the live account path. Keep the generated layout
checks for `FVoyageMacro` when reading array elements. The host only reads
the account and leaves save ownership with the game.

The [editor selection](Project/EditorSupport/Declarations.json) uses the
[shared primary asset base](../../tools/voyage_tools/docs/release-build.md#voyage-primary-assets)
for macro definitions. Use the [project's catalogue](build_more_macros.py)
when making a `PatchMod` working copy. Native registrations supply the task
and inventory signatures. The personal fabricator comes from `BP_Base_Character`.
The stock Gather raw materials handler supplies inventory exclusions.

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

Before collecting, `BindTaskTracker` follows the local controller's
`VoyageHUD.GameStateTopWidgets["Playing"].TaskListWidget`. It binds the
live list's `PlayerInventoryChanged` handler to the destination backpack's
`OnInventoryChanged` event on every invocation. The multicast binding is
unique per receiver and handler. This also covers subsequent manual transfers.
The full Tasks screen owns a separate list.

Native registration identifies `UVoyageTaskListWidget::PlayerInventoryChanged()`
as a private callback with no parameters or return value. Preserve its
editor-only exposure for the graph's [stock HUD binding](../../docs/voyage-hud-messages-knowledge.md).
Collection proceeds if the HUD is unavailable. Binding by itself cannot refresh stale counts when no inventory
change occurs.

## Harvest Pears

Harvest Pears is an Inventory action with primary ID
`Macro:DA_Macro_HarvestPears`. `BP_HarvestPears` scans fruit actors within
2,000 cm of the player. It accepts an attached, unmarked pear whose scale is
at least 1 and whose item is `DA_Item_TreeFruit_Pear`.

The result counter separately scans `BP_FarmingSeed` actors within the same
radius and counts those whose `SeedInfo` is `DA_Seed_Coffee`. It includes trees
without ripe or attached fruit. The editor project contains stock tree and
fruit-socket stubs for the `SeedInfo` reference. The editor-only
`BP_FarmingSeed` and `FarmingSeedFruitSocket` copies derive from inspected
stock identities on Steam build `25982825` with UE 5.8.2. Revalidate the
selection if those identities or layouts change.

The action adds one pear to the player's `WeightInventory`. Only a positive
`AddItem` result permits removal of the fruit through
`VoyagePersistentSubsystem.DestroyActor` and increments the picked count.
`CollectActor` is not used on the fruit: its detachment path creates a separate
pickup. The HUD title is `Harvest Pears`; the detail is
`Picked/trees: <picked>/<trees>`. Eligibility and the one-pear transaction are
separate graphs beneath `ExecuteMacro`. The tree count was verified in Voyage
on Steam build `27024100`.
