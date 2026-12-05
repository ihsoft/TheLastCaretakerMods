# More Macros candidate

From the repository root, run the producer with Python 3.

```powershell
python -B mods/MoreMacros/build_more_macros.py --allow-dirty-source
```

The producer cooks ModActor, DA_Macro_FillTasks and T_FillTasks on a temporary
project copy and builds a DML LogicMods ZIP. The build result includes the archive,
release manifest and container validation. Install using the shared
[release installer](../../tools/release-installation.md) with the candidate's
manifest, `-ExpectedMod MoreMacros`, `-LogicMods` and `-AllowDirtySource` for
an uncommitted candidate.

When upgrading from FillTheTasks, disable its old LogicMods triplet and
FillTheTasksCatalogue descriptor before enabling MoreMacros. Both actors
listen to the same macro slots.

## Editor declarations

The source of the game-specific editor declarations is Steam build 27024100,
Unreal Engine 5.8. The reviewed mapping and native registration tables provide
the repair task layout, inventory types and inventory operation signatures.
BP_Base_Character supplies the personal VoyageFabricatorComponent. The
native Gather raw materials handler supplies the inventory exclusions.
The macro catalogue supplies the Inventory action. The eight editor input
assets reference the game's macro slots. MessageContent and the player
controller use the [stock HUD card contract](../../docs/voyage-hud-messages-knowledge.md).
Recheck these declarations when the game changes.
