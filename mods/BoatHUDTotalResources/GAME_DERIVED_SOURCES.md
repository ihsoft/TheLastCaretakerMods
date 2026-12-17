# Game-derived source contracts

Reconstructed editor-only identities:

- `/Script/Voyage.VoyageBaseUserWidget : /Script/UMG.UserWidget`
- `/Script/Voyage.VoyageInGameWidget : VoyageBaseUserWidget`
- `/Script/Voyage.VoyageInGameVehicleWidget : VoyageInGameWidget`
- `/Script/Voyage.VoyageInGameBoatWidget : VoyageInGameVehicleWidget`
- `VoyageInGameBoatWidget.PetrolTB : UTextBlock`
- `VoyageInGameBoatWidget.BatteryTB : UTextBlock`
- `/Script/Voyage.EModuleResourceType::Electricity = 0`
- `/Script/Voyage.EModuleResourceType::Diesel = 16`
- `/Script/Voyage.VoyageModuleComponent.GetResourceAmount(EModuleResourceType) : double`
- `/Script/Voyage.VoyageModuleSubsystem : /Script/Engine.TickableWorldSubsystem`
- `VoyageModuleSubsystem.GetModulesInSameGrid(VoyageModuleComponent, out Array<VoyageModuleComponent>)`
- stock package `/Game/UI/Game/HUD/BP_VoyageIngameBoatHud`

The mapping records `Petrol = 1` and `Diesel = 16`. `BatteryTB` and
`PetrolTB` are separate `UTextBlock` leaves in the stock HUD. Both use size
`10`, `VoyageRoboto` Regular, specified color `(0.5, 0.5, 0.5, 1.0)`, centered
justification, and uppercase transformation.

## Cooked HUD and editor declarations

The handwritten editor declarations were based on Steam build
`27024100` (UE 5.8.2). [StockAssets.json](Project/StockAssets.json) records
the accepted source build and parent recipe. The shared
[inheritance step](../../tools/release-build.md#inheriting-a-cooked-game-blueprint)
relocates the stock HUD into `Project/Content/Mods/Boat/`. Keep both
`BP_VoyageIngameBoatHud_O.uasset` and its unchanged `.uexp` as the child's
read-only parent. Raw extractions and containers stay outside the project.

The [editor module](Project/EditorSupport/Source/Voyage/) mirrors the native
widget hierarchy. The reviewed game mappings supply the reflected field
order for unversioned loading, including settings and input types in
[BoatHudContracts.h](Project/EditorSupport/Source/Voyage/BoatHudContracts.h).
`VoyageInGameWidget` also declares the reflected event
`PostInterfaceSettingsChanged(const FVoyageCustomGameUserSettings&)`.
Generic object references and placeholder delegates cover unused fields.
These declarations support editor deserialization only. The game supplies
the native implementation.

When the game changes, check the HUD selection, inherited fields, event
signature and resource identities against the new build. The parent refresh
does not regenerate these declarations. Recheck both resource totals and
the original HUD controls in game after contract changes.
