# Lazarus Return editor declarations

Steam build 27024100, UE 5.8. The cooked stock rack, its left display widget and the reviewed Voyage mappings supply the class, field and delegate identities. Recheck the affected declarations when updating the game.

- The editor Blueprint at `/Game/Blueprints/Modules/Utility/HumanGrowing/BP_Module_Lazarus_Rack` declares `OutputInventoryNew` with the stock inventory component type. Its parent and this field are sufficient to compile the cast and property read. The build includes only the mod's own actor.
- `Project/EditorSupport/Source/Voyage/LazarusContracts.h` supplies the editor reflection declarations. The stock rack owns `Inventory` and `OnPodEjected`. The stock left widget binds the two-argument callback. The pod owns `bHasHumanCurrent`. Inventory slot selection and transfer follow the game inventory component API. The persistence notifications use the actor callback contract shared with ContainerLidLabel.
- The packaged actor calls the game's native functions. The local C++ method bodies allow the editor to compile the Blueprint.
