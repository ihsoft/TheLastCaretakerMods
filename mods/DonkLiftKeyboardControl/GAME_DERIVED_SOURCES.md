# Game-derived source and build inputs

This file records source contracts whose correctness depends on a specific
The Last Caretaker build, whether extracted automatically or reconstructed by
hand. Use this inventory to locate contracts affected by a game update.

## Game asset contracts

The editor declarations and Blueprint graphs rely on these native identities.

- `VoyageVehicleForkliftPawn : VoyageVehiclePawn`
- `VoyageVehicleForkliftPawn.SetSteeringInput` and `SetThrottleInput`
  each take one float
- `VoyageInputAction : InputAction` owns `Description : FText`
- `VoyageGameUserSettings.CustomSettings.LanguageType` resolves through
  `EVoyageLanguageType`, with `English = 1` and `Russian = 11`
- `EPlayerInputInterfaceActionType` uses `Central = 0`, `Context = 1`, and
  `Hidden = 2`
- The HUD graph builds `FPlayerInputInterfaceAction` values with explicit
  `bEnabled` and uses no delegate pins.

The stock `BP_Forklift_Possesable` supplies the native parent and
forward/backward/left/right action identities. The private keyboard layout
must preserve the stock `IMC_Forklift_Keyboard` mappings, including W/S/A/D, E, T,
mouse axes/buttons, H, Space, R, and F. The provided-action override must bind
to `VoyageVehiclePawn.GetProvidedActionsBP`.

The [builder](build_donk_lift_keyboard_control.py) imports
`/Game/Game/Input/Vehicle/DA_Input_Context_Forklift` and redirects only
`EInputDeviceType::MouseKeyboard` to the private layout under
`/Game/Mods/DonkLiftKeyboardControl`. Keep the imported DataAsset with its
generation tags. On a game update compare the authored layout with the
stock mappings separately. Only the context is refreshed automatically.

## Maintained parent

The [producer](build_donk_lift_keyboard_control.py) declares the source
`/Game/Blueprints/Vehicles/BP_Forklift_Possesable`. The shared
[cooked parent workflow](../../tools/voyage_tools/docs/release-build.md#inheriting-a-cooked-game-blueprint)
maintains `Project/Content/Mods/DonkLiftKeyboard/BP_Forklift_Original.uasset`
and its `.uexp` with [StockAssets.json](Project/StockAssets.json). Keep all
three in Git. The parent retains the game's export payload and bytecode.
The authored child under `Project/Content/Blueprints/Vehicles` references
`BP_Forklift_Original_C` directly.

## Editor declarations

The [editor profile](Project/EditorSupport/InheritedStubs.json) enables
[automatic generation](../../tools/voyage_tools/docs/release-build.md#editor-declarations-for-cooked-parents).
Keep the generated `VoyageInherited.h` and `VoyageInherited.cpp` in
[the Voyage module](Project/EditorSupport/Source/Voyage) with the stock record.
The build derives the field order, component names, classes and attachments
from the installed game and its reviewed mappings. Component names are
independent of member names, as in `SpringArmComponent` and `SprintArm`.

The profile records information the project needs beyond the serialized
fields. It names the editor classes used by the lever and light stubs, avoids
name collisions with the Water plugin and exposes fields to the graphs.
The `methods` list names the provided-action event and the two vehicle
setters. The generator resolves their signatures from the game's native
registrations. Keep the input context's reflected `EInputDeviceType` keys
and `UInputMappingContext` values. The provided-action event exposes the
value fields before the native callbacks. Keep `bEnabled` explicit and
handle the reset actions through their input bindings.

The five dependencies under `Project/Content/Blueprints` are marked editor
stubs for `BP_BuoyancyComponent`, `BP_DurabilityIndicatorComponent`,
`BP_DynamicWavesComponent`, `BP_Module_Generic_Switch` and `BP_ForkLiftLight`.
The stock input actions and both stock mapping contexts under
`Project/Content/Game/Input` also serve as editor dependencies. Voyage
supplies these classes and input assets at runtime. Only the imported
forklift DataAsset ships from that directory.

## After a game update

Build first to refresh the parent, declarations and input context. If a dependency changes
shape, inspect the affected graph, editor stub or profile entry.
Use [asset inspection](../../tools/voyage_tools/docs/asset-inspection.md) to review the new
stock class, component defaults, bindings and the imports of cells containing
forklifts. On Steam 27024100 the VoyageWorld2 cells
`5ZTSROSB22EMQNLBD8X9YB2WI` and `6F4949SZ4W5VI6HRL7MB4GRS9` each imported
55 public objects from the stock path. Locate the current cells again if
their names change. Follow the [game check](MOD-RULES.md#mod-specific-game-check).

Keep inspection dumps, original extraction and working cooks under ignored
`Tmp/DonkLiftKeyboardControl/`. Use the shared release workflow for archives.
