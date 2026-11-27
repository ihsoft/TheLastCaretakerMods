# PearFix architecture

PearFix restores fruit registration on orchard trees and resolves two attached
pears competing for one fruit slot. It ships an additive DML actor at
`/Game/Mods/PearFix/ModActor`.

## Repair scope

The orchard is identified by the stock SeedInfo object path
`/Game/Data/Assets/Farming/DA_Seed_Coffee.DA_Seed_Coffee`, despite that asset's
internal name. Its `VoyageSeedFruitInfo_0` supplies the fruit-info reference.
Stock collision exclusion and ripening use the tree's `Fruits` map, not every
attached actor. An unregistered attached pear can therefore block growth while
remaining outside the update loop that would make it collectible.

`RepairTreeOnLoad` examines directly attached, valid fruit actors. For an
unregistered pear of the expected item, `RestoreFruitRegistration` requires
one matching tree-owned socket with a valid component, socket name and fruit key.

- **Free slot.** The pear must be full-size (`Scale.X >= 1`) and within 25 cm
  of the socket. The mod registers the existing actor and preserves its
  transform. Stock updates handle ripeness and pickup.
- **Occupied slot.** A nearby socket can match by the same distance check.
  When the tree exposes just one socket and its key is occupied, that key
  also identifies the slot if the attached pear has shifted. Replacement
  requires exactly one entry in `Fruits`. Its actor reference must resolve to
  a different fruit of the same item directly attached to this tree.
  `ReplaceDuplicatePear` writes the unregistered pear into that slot and
  reads back the actor identity. Only after it matches does the mod set the
  survivor's world scale to one, set `IsRipe` and destroy the former occupant.
  The survivor keeps its attachment and becomes immediately collectible.

Both repairs write the existing actor reference, stock fruit-info reference
and `GrowTimer = 1` into `VoyageSeedFruitGrowInfo`. They clear the repaired
key from `RemovedFruits`, preserving other keys. Stock updates recalculate
space and growth. A later pass skips the registered survivor.

## Automatic lifecycle

BeginPlay binds `VoyagePersistentSubsystem.OnActorRestored` and `OnActorAttached`.
Handlers resolve the relevant tree from the supplied actor or its attachment
and add it uniquely to `PendingTrees`. One initial player-ready snapshot covers
trees that existed before subscription. Subsequent work comes from events;
there is no periodic world scan or location-wide polling.

The first pending tree schedules a non-looping five-second timer. Further events
join that batch without extending its deadline. `ProcessPendingTrees` drains the
queue and releases its references; it does not schedule another pass by itself.
A later event can create a new batch. The delay allows asynchronous tree setup
to progress, but is not proof that arbitrary asset loads have completed. Repair
guards still apply at execution time. EndPlay unbinds both handlers, cancels the
timer and clears queued references. See the shared
[persistence lifecycle](../../docs/vehicle-and-hud-modding-patterns-knowledge.md#actor-attachment-and-save-restoration)
for event ordering and readiness boundaries.

## Player feedback

Each successful fruit registration increments `PendingRepairCount`. A stock HUD
card displays `Pears fixed: N` for 20 seconds, with no body, under the key
`PearFix.Repaired`. N counts repaired fruits, including multiple fruits on one
tree; healthy checks produce no card. The count is cleared only when
`AddMessageBySlot` accepts delivery. If the HUD is unavailable, pending successes
accumulate and can be delivered once it is ready.

Tick handles player readiness and pending notification delivery, not tree
searches. There are no diagnostic hotkeys, audit history or diagnostic cards.
Text is English. The stock
[message-card interface](../../docs/voyage-hud-messages-knowledge.md) owns layout
and delivery semantics.

## Source and compatibility boundaries

### Editor input provenance

The maintained stock-path compilation inputs reflect Steam build `25982825`
and are authored with Unreal Engine 5.8.2. The `BP_DynamicMeshActor`,
`BP_DynamicMeshActor_Fruit` and `BP_FarmingSeed` editor stubs are reconstructed
from inspected stock reflection and Blueprint identities through BlueprintText;
their saved editor-role metadata marks them as stubs. `FarmingSeedFruitSocket` is an
editor-reconstructed user-defined struct preserving the stock struct and member
identities. Native declarations in `DiagnosticContracts.h` and
`PersistentContracts.h` mirror inspected types and delegate signatures; value
structs preserve field order. These are maintained compilation inputs, not
copies of stock gameplay implementations. Revalidate them against current
mappings and affected stock packages when those identities or layouts change.

The maintained Blueprint asset is the runtime source; BPT exports are temporary.
`Project/EditorSupport` contains editor-only native reflection declarations;
stock-path Blueprint stubs provide compile-time dependencies. Neither enters
the release container. The builder prepares dependencies from the game and
enforces the pin in `game-build.json`; only ModActor is packaged.

The free-slot repair was validated after save loading and streamed arrival.
The occupied-slot repair was confirmed in game after loading the Lazarus save
where the tree's own unregistered pear blocked growth. Persistence across a
subsequent save and reload is a separate check. Recheck the map and struct
identities, socket matching and lifecycle when a game update changes them.
