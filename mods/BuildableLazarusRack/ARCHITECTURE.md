# Buildable Lazarus Rack

## Research and construction

The [engineering skill](Project/Content/Data/Assets/Skill/Modules/DA_Skill_Engineering_LazarusSeedChamber.uasset)
grants the [chamber item](Project/Content/Data/Assets/Modules/DA_Item_Module_LazarusSeedChamber.uasset)
through `VoyageSkill.Items` at tier 21 for four points. The content plugin
registers both DataAssets under [independent IDs](source-provenance.md#skill-and-item).
They share the compact rack icon and description.
The item owns the construction and repair recipes, ten-second build,
five-second dismantle and a placement generator with a 20 m trace.
Edit these values in the [project](BUILD.md#sources).

The item spawns `BP_LazarusSeedChamber`, an independent `VoyageModuleActor`.
Its native `ModuleComponent.ItemAsset` points back to the chamber item
so maintenance can resolve the rack. The mesh has simple collision, two
rear resource ports and lower and upper pod mounts. Its placement bounds
meet the collision feet at floor level. No switch, growth console or feed
containers are needed. The mod leaves the facility Blueprint and its growth
logic intact.

The actor retains its original class path. The plugin supplies no migration
for the old skill or item IDs. In a save from the experimental patch, existing
chambers survived loading and a new chamber could be built. Dismantling an
older chamber prompted an unknown-recipe warning. Test saved buildings and
recipe ownership separately.

The actor references the [compact mesh](source-provenance.md#compact-chamber-mesh)
directly. Its Nanite geometry, collision and sockets ship in the mod.
The four surface materials, ring meshes, ring materials and particle systems
resolve in Voyage. The packed mesh needs usable ray-tracing geometry for
the fabricator preview. The [producer](BUILD.md#build-and-install) also
requires a complete Nanite decode.

Keep the compact chamber outside the `VoyageLazarusRack` hierarchy. The
stock pod recognizes that parent and can refrigerate or feed a human on
power alone. That would bypass this chamber's water requirement.

## Power and water

The actor overrides the native `ModuleComponent` class with
`VoyageCustomModuleComponent`. Both native consumption maps specify 2.5 kW.
The requested state stays On even when the chamber is empty. Voyage manages
the buffers and resource debits. An instantaneous cable reading can differ
from the module's available power.

| Chamber condition | Light and catch | Water and seed |
| --- | --- | --- |
| Empty, powered | Lamp, steam and catch enabled | Inlet closed, process disabled |
| Occupied, powered, insufficient water | Lamp, steam and minimum mist | Inlet open, seed clock runs |
| Occupied, powered, sufficient water | Lamp, steam and mist | Support starts once supply is stable |
| Unpowered | Lamp, steam, catch and mist off | No support, attached pod stays in place |

On initialization and occupancy changes the actor updates the inlet and
enables or disables the optional `PodSupport` process. It broadcasts the
routing change once. The process requires power and consumes 100 L/h of
fresh water at full rate. A docked pod keeps the inlet open through outages.

`OnModulePowerStateChanged` updates the light, steam and mist even while
the actor sleeps. `RefreshSupply` reconciles power with `HasPower()`.
Support also requires an enabled process with positive capacity and
completed cycles at or above capacity, allowing a 0.1% shortfall.
The first covered sample starts the clock at zero. Subsequent covered
samples must account for two seconds before refrigeration starts. The
first failed sample ends support. A short water interruption between
samples can go unnoticed. Recovery requires no cable event or redocking.

## Update schedule

The chamber uses one actor tick. Voyage owns the separate module update
and resource accounting. `UpdateChamber` configures demand on the first
check and on occupancy changes.

| State | Actor work |
| --- | --- |
| Empty, player away | Stop ticking after initialization, recovery and any release cleanup. |
| Empty, player nearby | Check every 0.2 s. Only a powered chamber searches within 105 cm of the lower mount. |
| Saved pod awaiting seed data | Retry recovery every second even when the player is away. |
| Occupied, settled | Check attachment, supply, seed and presentation once per second at any distance. |
| Lifting, filling or draining | Check pickup and advance motion each frame. Keep regular supply and seed checks at one second. |
| Empty after pickup | Check for late stock effects every 0.2 s for four seconds, even after the player leaves. |

`PlayerTrigger` starts disabled and uses the parent bounds so it does
not enlarge the placement footprint. At BeginPlay the chamber enables
a 3 m Pawn overlap query and checks for the local player already inside.
Entry wakes an empty chamber. Exit stops new searches. Neither event
gates recovery of an attached pod.

The initial check finds existing children. `OnActorAttached` wakes the
chamber for a stock pod attached to its root, covering later restoration
without interrupting a live catch. `OnActorDetached` schedules a next-frame
check for the current pod only. The chamber verifies physical separation or
pickup before release. The periodic check also covers a missed notification.
EndPlay removes the subscriptions.

`PlanSupplyCheck` counts a scheduled occupied tick as a sample even if its
delta is just under one second. During motion it accumulates frame time.
Choose the next occupied interval on a service pass so the last animation
frame cannot postpone a pending sample. `ChangeCheckInterval` restarts the
tick only when the interval changes. Detach forces a restart to clear any
remaining wait.

## Pod lifecycle

- The lower Lazarus socket accepts a loose pod with a living Human Seed.
  A refrigerated seed qualifies even when there is no active countdown.
  An empty pod, a dead seed or a developed human does not qualify.
  Check eligibility before opening the socket, again at capture and
  when restoring a saved child. A physical latch alone cannot establish it.
- A matching physical latch starts persistent attachment and a one-second
  lift. A saved attachment returns to the upper mount without replaying the
  lift. Grabbing a released pod or moving it clear of the cradle rearms capture.
- Only transitions call the seed's native refrigeration methods. Exposure
  after cooling starts a fresh two-hour countdown. Docking without support
  or taking an already exposed pod preserves its remaining time.
- Pickup and chamber destruction restore the original screen, clear the
  tank and release the pod. A short cleanup window handles late stock
  timeline and particle updates on released pods. It skips pods attached
  to another rack.

## Presentation

The Human Seed stays visible. The pod never develops into a human.
At the upper mount the water can begin rising as soon as the process
covers demand. Completing the fill requires refrigeration. The fill takes
10 seconds and the drain runs twice as fast. A reversal continues from the
current level. The chamber synchronizes the stock glass timeline, hides
both growth previews and draws its own moving water surface. The stock
mist follows the level and remains visible at minimum density while the
pod has power. Active support at the upper mount adds the emissive rings
and rack effect.

The chamber temporarily replaces the existing pod widget with
`WBP_SeedStorageScreen`. Transient references keep the original instance
alive for restoration. The chamber reacquires the screen after loading.
`RACK LINK ERROR` refers to unavailable growth control. The temperature
line follows `CoolingPod` alone, showing cyan `TEMPERATURE NOMINAL` during
support and amber `TEMPERATURE CRITICAL` otherwise. The display never
controls the seed clock.

The player verified construction, dismantling, reversible docking, supply
transitions, the visible seed and the two temperature states in Voyage.
Repeat the [in-game checks](BUILD.md#in-game-check) after changing those
contracts. Check native resource delivery and restored attachments in game.
