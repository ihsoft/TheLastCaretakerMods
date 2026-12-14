# More Macros candidate

Configure the game and engine paths for the checkout as described in the
[Python build guide](../../tools/release-build.md#python-builds).
From the repository root, run the producer with the configured project interpreter.

```powershell
python -B mods/MoreMacros/build_more_macros.py
```

The producer uses `DmlMod` to select assets from a temporary copy of the
maintained project. It cooks ModActor, BP_MacroCore, BP_MacroAction,
BP_FillTasks, BP_HarvestPears, both macro definitions and their icons in
one [project cook](../../tools/release-build.md#maintained-unreal-projects). The eight
`IA_Macro` input actions are editor stand-ins marked `BlueprintText.Role=stub`.
The host ships the shared parent once for all extensions. Keep its package path
stable and [rebuild HelloMacro](../HelloMacro/BUILD.md)
when changing its public contract. The ZIP includes the DML container
in LogicMods and the MoreMacrosCatalogue content plugin descriptor.
The builder packages the project's cooked registry and verifies its package
inventory. Use the printed `releaseManifestPath` with the
[release installer](../../tools/release-installation.md) after closing the game.
For a local candidate built from uncommitted changes, run

```powershell
python -B -m tools.voyage_tools.install --release-manifest "<releaseManifestPath>" --allow-dirty-source
```

For a clean candidate, omit `--allow-dirty-source`.

## Gameplay check

Bind Fill Tasks, track a repair and a multi-unit recipe sharing a material,
and put part of the total in the backpack. Verify the combined shortfall.
Before opening Tasks, check the HUD counts for both a fully supplied
component and a partially supplied one. Compare them with the Tasks screen.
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

Create editor and BPT copies through `DmlMod.copy_project()` using the
[producer's project](build_more_macros.py). The [Voyage module](Project/EditorSupport/Source/Voyage/TaskContracts.h)
uses the [shared primary asset base](../../tools/release-build.md#voyage-primary-assets).
Keep new `VoyageItemMacro` definitions under `/Game/Data/Assets/Macros/`.
The class supplies the default `Macro` type. The producer needs no per-action
ID table. When changing discovery, check both the definition and its
[component registration](ARCHITECTURE.md#action-discovery-and-dispatch).

Most game-specific editor declarations come from Steam build 27024100,
Unreal Engine 5.8. The reviewed mapping and native registration tables provide
the repair task layout, inventory types and inventory operation signatures.
BP_Base_Character supplies the personal VoyageFabricatorComponent. The
native Gather raw materials handler supplies the inventory exclusions.
The macro catalogue supplies the Inventory action. The eight editor input
assets reference the game's macro slots. MessageContent and the player
controller use the [stock HUD card contract](../../docs/voyage-hud-messages-knowledge.md).
The stock HUD and Playing widget supply the `GameStateTopWidgets` and
`TaskListWidget` references. Native registration tables identify
`UVoyageTaskListWidget::PlayerInventoryChanged()` as a private reflected
callback with no arguments or return value. Only the editor declaration
in `HudMessageContracts.h` marks it Blueprint-callable.

The `BP_FarmingSeed` and `FarmingSeedFruitSocket` editor stubs are independent
copies of PearFix's reconstruction from inspected stock identities on Steam
build `25982825` with Unreal Engine 5.8.2. The seed and fruit editor declarations
mirror the types those assets need to load. Their `SeedInfo` and fruit-socket
identities compiled in the More Macros project and the tree counter was checked
in game on Steam build `27024100`; the stubs are excluded from its release
container. Revalidate these inputs when the affected stock identities or layouts
change.
Recheck these declarations when the game changes.
