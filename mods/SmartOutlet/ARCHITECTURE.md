# Smart Outlet architecture

## Behavior and identity

Smart Outlet adds selectable smart input/output modes to resource-storage sockets.
`SmartOutlet` is the technical identifier; **Smart Outlet** is the display name.
The generic controller is `BP_OutletController`.

The [commented INI](Assets/SmartOutlet.ini) owns settings and defaults. Each
optional section is named `<Blueprint>.<Class_C>:Input` or `:Output`, using the
owner's class object path without its folders. Lookup is case-sensitive and
uses the actual owner class; it does not inherit a base class's settings.
`BP_StorageProfile` caches the two independently validated mode rules by class,
including classes with no supported modes. Configuration is read once per session
by the mod-owned copy of the shared sectioned INI parser.

Every native socket on a supported storage can select its own mode. New ports
start normal. The mapped Interact 3 action (V by default) cycles smart input,
smart output, normal, skipping absent or invalid modes. If neither mode exists,
the mod offers no action. The hint reads `Set <next> (now: <current>)`; smart mode
labels include their actual Enable/Disable percentages. Normal releases control
back to the game. Resource amount and capacity come from native getters without
resource-specific conversion.

Modes that fail the INI's required-value, range or threshold-order checks are
omitted independently. Output opens at or above Enable and closes at or below Disable;
input opens at or below Enable and closes at or above Disable. Between them,
the previous enabled state is retained. `BP_OutletController.Refresh` reads the
live amounts and requires positive capacity. It passes the fill fraction and
previous state to `BP_OutletRule.ShouldEnable`, then calls `ApplyState` even
when the decision preserves the previous state.

The selected mode is stored in the owner's tags as
`SmartOutlet.Mode.v1.<socket>.<input|output|normal>`. Explicit normal is saved.
A saved mode no longer supported by the configuration falls back to normal.
Each port has its own choice; shared mode rules remain immutable.

Each controller stores its latch on the storage actor in namespaced `Tags`:
`SmartOutlet.Latch.v1.<socket>.<mode>` means open;
`SmartOutlet.LatchKnown.v1.<socket>.<mode>` distinguishes an explicit closed
state from a missing record. Missing state starts open, then normal boundary
checks apply immediately. Cleanup retains the tags.
Tags are per socket/mode; switching mode retires the previous mode's markers.

`UnlockSaltWaterTank` makes the existing tank technology available at Tier 11,
matching the stock Fresh Water Tank technology
(`DA_Skill_Engineering_Large_Water_Tank`) on the supported game build.
Learning it remains the player's action with the stock research
cost and native recipe/component grants. Disabling the setting does not revoke
learned recipes. See the shared
[research contract](../../docs/voyage-scanning-and-recipe-unlocks-knowledge.md).

## Runtime ownership

`ModActor` subscribes to `VoyagePersistentSubsystem.OnActorAttached` and makes
one initial pass over existing `VoyageModuleActor` instances. For supported
classes it owns one transient controller per native socket view component.
Actor ticks are disabled; discovery does not run periodically.

After a next-tick delay, a controller resolves its storage module and named
socket, then restores the selected mode. Entering smart control captures the
original port type and bandwidth. It restores the mode's latch, opens
the type to `ST_Any`, requests the selected direction and applies limits.
Leave native automatic initialization intact. `GetPlugType` identifies the
cable end and cannot supply a saved direction for return to Normal.
See the shared [socket control contract](../../docs/module-socket-runtime-control-knowledge.md)
for native direction restrictions and network notifications.

Switching smart modes preserves the original bandwidth snapshot and restores
the previous indicator before capturing the new rule's material slot. Returning
to normal restores captured fields and material. Normal makes no subsequent
resource writes; re-entering smart mode captures the then-current stock state.

`OnModuleValueChanged` drives threshold evaluation. Limit changes are written
through the live `Port` reference. The comparison is captured before the write;
`BroadcastConnectionsChanged` runs only after an actual input/output limit
change. `OnModuleSocketConnectionChanged` schedules a coalesced next-tick
reconciliation. Unchanged limits do not trigger another notification.

Storage EndPlay destroys its controller. Cleanup unbinds module delegates and
restores the captured port type, bandwidth and material when their objects
remain valid. ModActor EndPlay removes its attachment listener and destroys
its controllers. Missing visuals do not block resource control. A negative
indicator slot disables visuals; out-of-range slots are ignored.

## Input and HUD

`WBP_PortModeAction` owns the presentation lifecycle. The manager listens to
the native detector's `OnHoverChanged` and reads `GetHoverReference`. Selection
matches the socket view component, its native collision box or its mesh by
object identity. A connected cable plug is deliberately not a socket target;
the user must aim at the storage socket. No extra collision shape is created.

The stock `IAV_InteractThree` action drives one change per press, with a held
latch reset on completion/cancel. Input and presentation are gated by the
active game HUD. The mod creates a stock button-info container, assigns its
stock card class before `SetActions`, and attaches its own hint host to
`CentralInputActionContainer`. It leaves stock cards and mappings intact.

The transparent owner widget's UI Tick refreshes selection, visibility and
attachment because the native HUD can clear/rebuild its row. Hint text is
cached to avoid recreating the card each frame. This is UI maintenance, not
resource polling. Cleanup unbinds listeners and removes only owned widgets.

## Indicator material

The controller assigns a per-socket dynamic instance of `M_PortGlow` to the
selected mode's mesh material slot (the rim in the supplied profiles). `ColorTint` is red
while disabled and green while enabled. The material is lit and opaque:
base color is `ColorTint * 0.12`,
metallic is 0.25 and roughness is 0.5. Emissive is
`ColorTint * GlowStrength * (0.525 + 0.475 * sin(2*pi*Time/period))`.
The default glow strength is 2.0; the pulse ranges from 5% to 100% of that
intensity. `GreenPulseSeconds` is 6 and `RedPulseSeconds` is 2. The material
compares the green and red channels of `ColorTint` to select the period.
Material Time follows game pause; animation needs no actor tick or timer.
This is a simple tinted surface without stock trim textures; geometry is
unchanged. Bloom and exposure affect the halo and perceived pulse contrast.

The maintained material lives in `Project/Content/Mods/SmartOutlet/M_PortGlow.uasset`.
Edit that asset through a working project to tune its appearance; normal builds
do not generate or reconstruct it.
See [self-contained materials](../../docs/voyage-cooked-asset-toolchain-knowledge.md#self-contained-materials-in-additive-mods)
for the shader packaging contract.

## Source and package boundaries

The [maintained project](Project/Voyage.uproject) owns the assets.
The [local selection](Project/EditorSupport/Declarations.json) supplies
[generated declarations](../../tools/voyage_tools/docs/release-build.md#editor-declarations-for-blueprint-graphs).
See [editor provenance](#editor-dependencies-and-provenance) for the required
stock input and widget identities. Preserve the generated layout checks for
`ModuleSocketIOData`. Write members by reference so that changes to the
port type or limits leave all other live port data intact.

The [public producer](build_smart_outlet.py) discovers seven authored packages
under `/Game/Mods/SmartOutlet/`. The LogicMod entry is
`/Game/Mods/SmartOutlet/ModActor.ModActor_C`.

The container triplet installs directly into `Voyage/Content/Paks/LogicMods`.
The package contains no replacement stock Blueprint, native DLL, game INI,
stock mesh, or stock material. `EditorBootstrap` is an editor-only BPT stub
excluded from the release inventory. Project configuration enables SM6 and
inline material shader code; it is not installed as game configuration.

## Editor dependencies and provenance

Reviewed mappings and native registrations supply the selected fields,
functions and delegates. Keep the named action struct limited to its
graph use and set `bEnabled` explicitly. Recheck owners, signatures and enum
values if a game update changes these contracts. No native module ships.

The following project assets are identity-only editor stubs, created through
Unreal factories rather than copied from cooked game content:

| Virtual package | Editor identity |
| --- | --- |
| `/Game/Game/Input/Character/IAV_InteractThree` | Boolean InputAction; stock third interaction action. |
| `/Game/Game/Input/Character/DA_Input_Context_Character` | VoyageInputContextAsset. |
| `/Game/UI/Game/Inputs/BP_ButtonInfoDetailed_Vertical` | Widget Blueprint with VoyageButtonInfoWidget parent. |
| `/Game/UI/Game/Inputs/BP_ButtonInfo_Vertical_Container` | Widget Blueprint with VoyageButtonInfoContainerWidget parent. |

These saved project assets are compilation dependencies, excluded from the
release by their `BlueprintText.Role=stub` metadata. The game supplies their full
runtime content. The widget parents come from stock generated-class metadata;
the button-info container's class property and SetActions signature come from
native reflection. UI selection uses the native detector and character HUD
contracts described in [input and HUD](#input-and-hud).

All release assets under `/Game/Mods/SmartOutlet` are mod-authored; the
sectioned parser is a relocated copy of the shared BPT library.

## Validation

For changes to the distributed INI or its format, use the [sectioned INI validator](../../tools/docs/mod-setup.md#sectioned-ini)
with [the schema](Settings/SmartOutlet.settings.json) and [the INI](Assets/SmartOutlet.ini).
Check owner names and case against the actual storage classes.

For changes to profiles, switching, socket state or research, run the
[project's tests](Project/Tests/test_outlet.py) with the [editor runner](../../tools/voyage_tools/docs/release-build.md#editor-tests).
The fixtures supply fill fractions directly. Verify real flow, notifications,
HUD hints, cleanup and settings after restart in game.

For persistence, close an output in smart mode and reload with a connected
load. Check actual flow as well as the indicator. Return to Normal and
check that the port policy and original bandwidth are restored. Reconnect
and verify that resource transfer resumes where the stock policy allows it.
Recheck affected identities and notification behavior when the native contract
changes. After an identity change, verify fresh discovery and loading with
the target loader.
