# Buildable Lazarus Rack

## Research and construction

The tier 21 engineering skill costs four points. The producer replaces the
skill's horn grant with the existing location-only Lazarus Rack item,
gives both assets the compact rack icon and description, and assigns the
item a placement generator with a 20 m trace. Construction takes 10 seconds
and dismantling takes 5 seconds. The construction and repair recipes use
separate part counts in [the producer](build_lazarus_rack.py).

The item spawns `BP_LazarusSeedChamber`, an independent `VoyageModuleActor`.
Its native `ModuleComponent.ItemAsset` points back to the same patched item
so maintenance can resolve the rack. The mesh has simple collision, two
rear resource ports and lower and upper pod mounts. Its placement bounds
meet the collision feet at floor level. No switch, growth console or feed
containers are needed. The mod leaves the facility Blueprint and its growth
logic intact.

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

`HasPower()` controls electrical effects and capture. Full support also
requires an enabled process with positive capacity and completed cycles
within 0.1% of capacity or higher for two continuous seconds. Losing either
resource ends support immediately once the native readings change. No cable
event or second docking is needed for recovery.

## Pod lifecycle

- The lower Lazarus socket accepts a loose pod with a living Human Seed.
  A refrigerated seed qualifies even when there is no active countdown.
  An empty pod, a dead seed or a developed human does not qualify.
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
contracts. Editor tests can inject process results but cannot establish
native resource delivery or saved attachment behavior.
