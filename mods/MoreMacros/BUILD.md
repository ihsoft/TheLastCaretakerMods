# More Macros candidate

Configure the game and engine paths for the checkout as described in the
[Python build guide](../../tools/voyage_tools/docs/release-build.md#python-builds).
From the repository root, run the producer with the configured project interpreter.

```powershell
python -B mods/MoreMacros/build_more_macros.py
```

The [producer](build_more_macros.py) uses `PatchMod` with
`ContentPlugin("MoreMacrosCatalogue")`. The [project cook](../../tools/voyage_tools/docs/release-build.md#maintained-unreal-projects)
ships eight stock input action overrides, the trigger, the shared parent,
two action components, two definitions and their icons. Keep the input
overrides in the cook. Only editor stand-ins use `BlueprintText.Role=stub`.

## Installation and upgrades

Close the game. For a V1 upgrade, uninstall the old version first. For a
manual installation remove only `MoreMacros.pak`, `MoreMacros.ucas` and
`MoreMacros.utoc` from `Voyage/Content/Paks/LogicMods/`. Leave other mods
and their loaders in place. Before rolling back to V1, remove the V2 patch.

Use the returned `releaseManifestPath` with the
[release installer](../../tools/voyage_tools/docs/release-installation.md#python-candidates).
Check for `MoreMacros_P.pak`, `MoreMacros_P.ucas` and `MoreMacros_P.utoc` in
`Voyage/Content/Paks/` and the descriptor at
`Voyage/Mods/MoreMacrosCatalogue/MoreMacrosCatalogue.uplugin`.
The descriptor enables catalogue discovery. A visible picker entry alone
does not verify dispatch.

## Gameplay check

Test a custom action twice, hold its key and then release and press again.
Check that the result replaces the stock error and that holding does not
repeat the operation. Assign a stock macro to the same slot, then switch
back without restarting. Check the keyboard and number pad mappings.

Bind Fill Tasks, track a repair and a multi-unit recipe sharing a material,
and put part of the total in the backpack. Verify the combined shortfall.
Before opening Tasks, check the HUD counts for both a fully supplied
component and a partially supplied one. Move an item manually and check the
counts again before opening Tasks. Compare them with the Tasks screen.
Press again to check that no excess transfers. Check a direct item,
an empty task list and a container with nearby access disabled. Rebind the
action and check that the hint, old slot and new slot follow the assignment.
For changes to discovery, also try the [independent example](../HelloMacro/BUILD.md).
For Harvest Pears, start with a known backpack pear count and nearby orchard
tree count. With only unripe or absent fruit, the card must report
`Picked/trees: 0/<tree count>`. Press once with ripe fruit, then press again
before new fruit ripens. The backpack gain must match the first card's picked
count, and the second press must neither add the same fruit again nor leave
extra pear pickups on the ground. Check that non-orchard plants are excluded
from the tree count. Repeat with a full backpack to confirm that fruit remains
on the tree.

## Editor declarations

Create editor and BPT copies through `PatchMod.copy_project()` with the
[producer's project and plugin](build_more_macros.py). The [generated Voyage module](Project/EditorSupport/Source/Voyage/RuntimeContracts.h)
uses the [shared primary asset base](../../tools/voyage_tools/docs/release-build.md#voyage-primary-assets).
Keep the [definition and class names paired](ARCHITECTURE.md#extension-contract).
The class supplies the default `Macro` type. The producer needs no per-action
ID table. See [input and account declarations](ARCHITECTURE.md#input-and-account-declarations)
for stock identities and the editor-only account mirror.

Update the [local selection](Project/EditorSupport/Declarations.json) with
[declare](../../tools/voyage_tools/docs/release-build.md#editor-declarations-for-blueprint-graphs).
Reviewed mappings and native registrations supply the task and inventory
types and signatures.
BP_Base_Character supplies the personal VoyageFabricatorComponent. The
native Gather raw materials handler supplies the inventory exclusions.
The macro catalogue supplies the Inventory action. The eight editor input
assets reference the game's macro slots. MessageContent and the player
controller use the [stock HUD card contract](../../docs/voyage-hud-messages-knowledge.md).
The stock HUD and Playing widget supply the `GameStateTopWidgets` and
`TaskListWidget` references. Native registration tables identify
`UVoyageTaskListWidget::PlayerInventoryChanged()` as a private reflected
callback with no arguments or return value. Preserve the editor-only
[callback exception for Fill Tasks](ARCHITECTURE.md#fill-tasks).

The `BP_FarmingSeed` and `FarmingSeedFruitSocket` editor stubs are independent
copies of PearFix's reconstruction from inspected stock identities on Steam
build `25982825` with Unreal Engine 5.8.2. The seed and fruit editor declarations
mirror the types those assets need to load. Their `SeedInfo` and fruit-socket
identities compiled in the More Macros project and the tree counter was checked
in game on Steam build `27024100`; the stubs are excluded from its release
container. Revalidate these inputs when the affected stock identities or layouts
change.
Recheck these declarations when the game changes.
