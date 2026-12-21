# DonkLiftKeyboardControl architecture

The game loads the mod's child Blueprint at the original
`/Game/Blueprints/Vehicles/BP_Forklift_Possesable` path. Its parent is the
stock forklift relocated to `/Game/Mods/DonkLiftKeyboard/BP_Forklift_Original`.
The child implements two overrides. Unreal compiles them from the maintained
project. The stock implementation stays in the parent.

`ReceiveBeginPlay` calls the inherited function, creates a deferred
`ChildActorComponent`, sets its class to `ModActor_C` and finishes registration.
Each forklift owns its helper. It requires no DML loader or additional instance
field. `GetProvidedActionsBP` supplies the two reset actions through the
standard HUD. The child also exposes a pure `GetDriveActionValues` function
so the helper can read the owning forklift's input.

W/S gradually move throttle forward or reverse, and A/D gradually steer.
Releasing these keys holds the current input. X resets throttle to neutral. C
centers steering. The HUD shows the reset hints in English or Russian according
to game language, with English fallback. There is no external settings file.
On exit the steering input clears. Already turned wheels may remain visually
turned until the forklift is entered again.

## Streamed map compatibility

Existing forklifts in cooked world cells address inherited properties by
unversioned index. The child must declare zero fields. Even a compiler-generated
`UberGraphFrame` would shift the indices. The helper owns the control state.

The cells also import the class, its default object, native subobjects,
component templates and nested objects at their original public paths.
The [producer](build_donk_lift_keyboard_control.py) requests
`preserve_instances=True` on [PatchMod.inherit](../../tools/voyage_tools/docs/release-build.md#inheriting-a-cooked-game-blueprint).
After compilation the engine creates inherited overrides for the parent's
construction script nodes in the working copy. This also restores the
lever and light templates and their nested components. The editor module
supplies the native vehicle subobjects and their attachment hierarchy.

The producer checks public paths, classes and archetypes in the packed
container. For a game update, also resolve the actual world cell imports and
perform the [streaming check](MOD-RULES.md#mod-specific-game-check).

## Control and standard HUD

The forklift and JetSki share the stock keyboard layout. The builder redirects
only the `MouseKeyboard` entry in `DA_Input_Context_Forklift.InputMappingContext`
to the mod's private layout. This keeps the original keyboard asset available
to the JetSki and preserves the forklift's other device mappings.

`GetDriveActionValues` provides bindings for the four direction actions and
two reset actions. The helper reads their values on the owning pawn through
`GetBoundActionValue`. It subtracts backward from forward and left from right,
integrates the result using `DeltaSeconds` and clamps each command to
the full range from −1 to 1. It calls `SetThrottleInput` and `SetSteeringInput`
on the pawn. The native percentage display follows the resulting inputs.

`BrakeHeld` and `CenterHeld` detect the initial press of each reset action.
The default bindings are X and C. Losing player control clears the held
flags, accumulated inputs and steering velocity and returns the pawn to neutral.

The child override targets `VoyageVehiclePawn.GetProvidedActionsBP`, the function's
declaring owner, to supply enabled `Central` actions for X/C. `Central` is the
lower E/H row; `Context` is the center fork row. The visible lower row is
`BP_DynamicPlayerInputHorizontalWidget_Bottom.ContextInputActionsRoot`, not
`BP_VoyageIngameForklift_C.KeybindRoot`. Native action collection uses a `TSet`,
so action order can vary, including after pause. Labels use
`VoyageGameUserSettings.CustomSettings.LanguageType` (`English=1`,
`Russian=11`), with English fallback.

## Project and packaging

The [maintained project](Project/Voyage.uproject) contains the child, helper,
private keyboard layout, two reset actions, imported input context and
the cooked parent. The build refreshes
the parent only when its source changes or either file is missing. The
[stock record](Project/StockAssets.json) identifies its source, Steam build
and the editor profile used to generate the native declarations. The build
updates those declarations alongside the parent before the same cook.

The [DataAsset import](../../tools/voyage_tools/docs/release-build.md#importing-editable-stock-dataassets)
refreshes the forklift context independently and checks that the keyboard
entry still points to the expected stock layout before redirecting it.
The single `DonkLiftKeyboardControl_P` container ships all seven packages.
The editor module and marked dependency stubs stay out of the release.
[Game-derived sources](GAME_DERIVED_SOURCES.md) describes the generated
declarations and the graph-specific settings retained in the project.
