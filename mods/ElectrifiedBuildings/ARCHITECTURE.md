# ElectrifiedBuildings architecture

## Controls and electrical ownership

The mod adds a cable socket to each supported control with exactly one resolved
building inlet. The inlet owns the electrical connection; the control owns the
socket's physical placement.

| Control | Discovery | Supply requirements |
| --- | --- | --- |
| Local light switch | `BP_Module_LightSwitch` | Location volumes containing the switch |
| Lift/transporter call button | `BP_PlatformControls` | Location volumes containing the button |
| Tall lever cabinet | Exact `BP_Module_GenericLever` with the stock cabinet mesh and local transform | Location volumes containing the cabinet |
| Warehouse door lever | `BP_Module_Generic_Switch` attached to an actor whose exact class is `BP_WarehouseDoor` | Location volumes containing the door |

Other generic switches and door variants are outside this discovery contract.
Classes are loaded from the game's packages; discovery uses no POI or instance list.
Exact control classes are required. Wall panels and tall cabinets also require the stock body mesh and local transform. Lift controls require the stock panel mesh.
`ResolveControlPlacement` supplies fixed actor-relative placement for each family. The tall cabinet socket sits on the right side when facing the lever, with the lightning symbol upright.

`IndexLoadedInlets` indexes positive values from enabled `RequirementsFills`
blocks on loaded `BP_Module_RoomOutlet` modules. `ResolveInletCandidates` matches
them against positive requirements from enabled `VoyageLocationVolume` blocks
applicable to the supply host. Membership uses inclusion and overlap sets, with
explicit exclusions taking precedence. Matching inlet actors are deduplicated.

Creation requires exactly one inlet **for that control**. With zero or multiple
candidates, no socket is created; later discovery events can reconsider the
control. Separate building supplies are not joined.

## Editions

The [Standard INI](Assets/ElectrifiedBuildings.ini) matches the runtime fallback
values. The [Expanded INI](Assets/Expanded/ElectrifiedBuildings.ini) enables
a reserve and bidirectional operation. Both use the same [schema](Settings/ElectrifiedBuildings.settings.json).

Offer both downloads on the same page under the same version as
`ElectrifiedBuildings — Standard` and `ElectrifiedBuildings — Expanded`.
Install one edition. Each manifest targets the same files, including
`ElectrifiedBuildings.ini`.

## Inlet reserve, socket direction and bandwidth

`ModActor` reads `Paks/LogicMods/ElectrifiedBuildings.ini` relative to the game
Content directory in `InitializeSettings`, before initial discovery on BeginPlay.
Reloading the save creates a fresh settings snapshot; there is no file polling.
The imported flat INI parser owns parsing and typed validation. Missing or invalid
values use `BatteryCapacityWh=0`, `BidirectionalSockets=false` and `AddedSocketBandwidthKW=30`.

With `BatteryCapacityWh=0`, the native inlet capacity and energy expiry are
untouched. A positive value sets each resolved inlet's capacity in Wh through its
native `VoyageCustomModuleComponent.MaxResources` entry.
Configuration changes capacity only; it never grants charge.
For a positive capacity, Electricity is removed from that inlet's `ActiveFlowResources` set so the native
no-incoming-flow timeout does not discard stored energy. The game continues to
charge the reserve and consume it for connected loads. Other resource entries
are untouched.

With `BidirectionalSockets=false`, the stock inlet stays untouched and added
sockets receive `ST_Output` policy before finishing spawn. With `true`, added
sockets keep `ST_Any`. The manager sets the inlet's electrical port policy
to `ST_Any`, requests the initial direction through `SetSocketDirectionType`
and notifies the network through `BroadcastConnectionsChanged`.
Configure each socket once so later discovery preserves the player's choice.
Keep the inlet's automatic initialization and default direction intact.
A mode change alone does not establish transfer beyond the inlet reserve.
Before finishing spawn, `AttachOutlet` converts a positive `AddedSocketBandwidthKW`
to watts and sets both `Port.Bandwidth.Input` and `Port.Bandwidth.Output` on the
added socket. Zero keeps its authored unlimited values (`-1/-1`). Cable bandwidth,
peer policies and available energy still constrain transfer.

EndPlay conditionally restores the original capacity and inlet port type on
valid objects whose settings still match the mod's values.
Electricity membership is restored only on inlets where the mod removed it.
These ownership records are session state, not a separate energy or cable save
system. The game owns stored resource amounts and their consumption.

## Lifecycle

The loader creates `/Game/Mods/ElectrifiedBuildings/ModActor`. Its synchronous initial
scan handles controls already present. `VoyageModuleSubsystem.OnModuleRegistered`
and `OnModuleUnregistered` then trigger discovery and orphan cleanup.
`OnModuleGroupsChanged` subscriptions cover group initialization on relevant
modules: switches, call buttons, inlets and warehouse doors.

Event bursts queue one `SetTimerForNextTick` callback through `RefreshQueued`.
The callback clears the flag and refreshes the scene; it does not reschedule
itself. Existing sockets are reused. EndPlay cancels pending work, removes the
actor's delegate bindings and clears its watched-module list. There is no
recurring discovery timer or Blueprint Tick.

## Socket creation and saved identity

`BP_BuildingSocket` derives from native `VoyageVirtualActorSocket`. Its
`VoyageModuleSocketView` root uses the stock `DA_Socket_ElectricData` connector.
The game provides the mesh, interaction, cable controls and sounds.

`AttachOutlet` deferred-spawns the helper with the physical control as owner,
placing it in that control's level. Before finishing the spawn it reserves the
name `ElectrifiedBuildings_<host object name>_Power`, renames the actor, assigns
`SetSocketID` from the root component's object name, and attaches to the resolved
inlet with virtual group sharing enabled. Occupied actor names are collected
only for the first reservation in a refresh batch and reused within that batch.

The helper's BeginPlay calls `AddExternalSocket` on the inlet's module. After
spawn completion, the helper attaches to the physical control at its configured
offset and rotation. EndPlay calls `RemoveExternalSocket` on the registered
module if it is still valid. Failed spawn, root cast or rename paths leave no
usable helper; a later discovery event can retry the host.

Cable restoration uses the game's endpoint identity. Preserve the helper's
package/class, actor naming rule and native root-component name when changing
implementation or source layout. The mod has no separate cable-save format.

## Project dependencies

The [maintained project](Project/Voyage.uproject) supplies the manager,
building socket and mod-owned INI parser. The [producer](build_electrified_buildings.py)
cooks them once for both editions. Only the distributed INI differs.
The additive LogicMod excludes editor support from the payload.

The [local selection](Project/EditorSupport/Declarations.json) supplies
[generated declarations](../../tools/voyage_tools/docs/release-build.md#editor-declarations-for-blueprint-graphs)
for the editor. Voyage supplies runtime implementations.

`FModuleRuntimeRequirements` retains its full reflected field order for Blueprint
struct operations. The serialized socket root also requires the native order of
`ModuleSocketComponent`, `VoyageModuleSocketViewComponent` and nested structs,
including zero-valued fields. Nonserialized module/volume declarations expose
only the members used by the graphs. Empty method bodies supply editor reflection,
not gameplay implementations.

Keep the added socket's authored `Port.Type=ST_Any` and
`bAutoInitialize=false` explicit against the native defaults. Electricity
and unlimited bandwidth can be inherited. Recheck these effective values
after a game update. Collision-channel names in `DefaultEngine.ini`
match the stock socket's interaction responses. Reinspect affected declarations
when game changes or observed behavior contradict these contracts.

Shared contracts: [socket ownership](../../docs/boat-resource-socket-architecture-knowledge.md),
[port controls](../../docs/module-socket-runtime-control-knowledge.md),
and [saved endpoints](../../docs/mooring-cable-and-socket-knowledge.md).

## Validation

For reserve changes, run the [editor checks](../../tools/voyage_tools/docs/release-build.md#editor-tests)
on [this project](Project/Voyage.uproject). The [reserve tests](Project/Tests/test_inlet_reserve.py)
cover repeated discovery, cleanup and a later capacity change by another owner.

Check affected controls in game. Verify placement, rejection of ambiguous
inlets, transfer in both permitted directions and mode changes. Charge the
reserve and disconnect external power to check discharge. Check saved energy
and cable restoration separately after reload and location streaming.
