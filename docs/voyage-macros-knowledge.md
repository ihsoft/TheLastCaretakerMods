# Voyage macro editor and execution

These contracts come from the stock macro cards, class registrations and
native call paths on Steam build 27024100. Gameplay confirmed the catalogue
and input behavior for independently packaged Inventory actions.

## Getting an action into the picker

The editor enumerates primary IDs of type `Macro`, resolves each
`VoyageItemMacro` and filters by `Archetype`. Give each new definition a
unique name under `/Game/Data/Assets/Macros/`. In a maintained Unreal project
the [shared editor base](../tools/voyage_tools/docs/release-build.md#voyage-primary-assets)
supplies the native default type for `VoyageItemMacro`. Check the cooked
registry for both the primary type and asset name. Use the
[content plugin registry layout](voyage-cooked-asset-toolchain-knowledge.md#additive-content-plugin-registries)
to publish the metadata alongside the cooked packages.

An object can load by path while its primary ID is missing. With the
provider's descriptor disabled, a direct load succeeded but the ID remained
absent from `GetPrimaryAssetIdList(Macro)` and the picker. Loading a LogicMod
entry actor alone does not register macro definitions.

## Which controls and help text appear

`BP_MacroEditorWidget` supplies the widget classes. Its native parent
`VoyageMacroEditorWidget` chooses rows by the selected definition's
`ActionClass` ancestry.

| Class or setting | Effect |
| --- | --- |
| DepositFiltered, DropFiltered, LootFiltered, RecycleFiltered and subclasses | Category and quality controls. DepositSimilar is outside this group. |
| LootFiltered and subclasses | Also selects targets around the player or under the cursor. |
| QualityCompare other than Any | Adds the quality threshold. |
| Base VoyageMacroAction on an Inventory definition | Keeps the common Type, Action, HUD QR code and Bind rows. A macro input binding exposes Slot. |

The Loot category picker reads the subsystem's cached list of registered
`VoyageItemCategoryAsset` objects. A hidden category or hidden ancestor
excludes an entry. The picker does not require nearby items in that category.
A Loot query with no candidates can still display "Nothing to loot".

The Action help combines generic `Macro/InfoAction` text with the native
description getter on the action class default object. The base getter returns
empty text. An item description does not supply this paragraph.

## Native execution and Blueprint callbacks

The subsystem calls availability and execution through native virtual methods
on the action class default object. The base class, its two abstract
intermediates and all twelve concrete actions inspected expose no reflected
execution override. A Blueprint function named Execute cannot replace that
virtual call. The base availability method always returns false with
`Macro/Unavailable` ("Macro is not available"). The subsystem posts this
result before reaching the action's execution method.

Some handlers reach Blueprint code on other objects. For example, LootFiltered
can invoke the target's Loot completion delegate. `BP_FarmingSeed` provides
OnLoot through GetInteractiveProvidedActions. The callback receives no
originating macro or slot, and ordinary unfiltered Loot can select the same
target. It cannot reliably distinguish two custom actions.

## Binding and presentation

`VoyageCharacterInputControlsComponent` binds `IA_Macro1` through
`IA_Macro8` under `/Game/Game/Input/Character/` to one native `Started`
handler. It matches the action to a slot (0 through 7), finds the assigned
row and passes its ID to the subsystem. This handler does not broadcast
`OnPostAction`. Slot input alone says nothing about radial, action bar or
nested Sequence execution.

The stock `IMC_Character_Keyboard` has a `Pressed` trigger on each F1–F8
and NumPad 1–8 binding. Enhanced Input evaluates the mapping before the
action. An additional explicit action trigger returning `None` cannot veto
an already triggered explicit mapping. Even a transition from `None` to
`Ongoing` fires `Started`.

`VoyageMacroSubsystem.GetInputSlotMacro` exposes the row ID, display name
and icon. For the definition's primary ID, read the live game instance
subsystem `VoyageAccountSubsystem`, check `Save` and match `InputSlot` in
`Save.Macros`. The row's `MacroItem` is the primary ID. This path works
without opening the editor or loading a save from disk. The row ID belongs
to the player's macro and can differ between rows using the same definition.

The game rebuilds the children of `ContextInputMacroRoot` after binding
edits. Let the game own the hint for registered actions. For independent
widgets, the parent RightStack uses right-to-left flow. For result text, see
[replacing a stock macro card](voyage-hud-messages-knowledge.md#replacing-a-stock-macro-card).
