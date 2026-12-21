# Voyage item fabrication and pickup (mixed static and runtime evidence)

## Evidence boundary

This document separates item serialization, inventory ownership, transfer and
notifications. General mechanisms are not tied to a particular mod or game
build; static facts, runtime coverage and inferences are distinguished below.

Where a section refers to exact binary/schema evidence, it was obtained with
parser profile `UE5_8` from a prior game snapshot. Its exact Steam build ID
belongs with the extracted input's provenance and gates reuse of that input,
not the general ownership and event patterns. Recheck affected contracts when
changed assets, diagnostics or behavior give reason to doubt them.

## Distinct contracts

A working recipe requires more than a visible entry in the fabricator:

- Primary-asset registration and the game's configured scan roots establish
  manager identity/discovery. Research or another unlock path grants access;
  registration is not itself a recipe unlock.
- Package serialization must match the consumer's expectations. A registered
  and displayed item can still fail fabrication/pickup. The tested correction
  is described in the shared [serialization contract](voyage-cooked-asset-toolchain-knowledge.md#package-serialization-is-a-separate-compatibility-contract).
- Item recipe and drop configuration determine the fabricated output. Validate
  the spawned box's contents and loot interaction, not just the completion
  sound or a visible physical mesh.
- Inventory ammunition consumption and weapon ballistics are separate
  consumers. Fabrication/pickup tests do not establish firing compatibility.

## Registering a new module and research skill

1. Give the `VoyageItem` and `VoyageSkill` separate, unique package and
   object names under their [configured scan roots](../tools/voyage_tools/docs/release-build.md#voyage-primary-assets).
   Check `PrimaryAssetNameOverride` when duplicating a definition.
2. Set the skill's `Unlock` method, requirement and cost. Put the new item
   in `Items`. Check [ingredient grants](voyage-scanning-and-recipe-unlocks-knowledge.md#existing-technologies-can-be-enabled-at-runtime)
   separately. Wire both [module references](#dismantling-a-fabricated-module).
3. Ship an [additive catalogue](voyage-cooked-asset-toolchain-knowledge.md#additive-content-plugin-registries).
   In [AssetNav](../tools/asset_nav/examples/mods.md#asset-registrations),
   check the cooked `Skill:` and `Item:` IDs, their package providers and
   any stock overrides. In game, learn the skill, build and dismantle the module.

When changing identities, test old saves separately. An existing building
can load by its actor class while dismantling reports an unknown recipe.

## Dismantling a fabricated module

Check both directions of the reference. The item's `DroppedActor` selects
the class to build. The spawned actor's `VoyageModuleComponent.ItemAsset`
identifies the item to the maintenance system. Inspect the cooked component
and verify that its reference resolves to the actual dismantlable item,
including when an editor placeholder occupies that path during authoring.

On Steam 27024100 a custom module with `bIsDismantlable` set and working
simple collision had no dismantle prompt until its missing `ItemAsset`
reference was supplied. The prompt and removal then worked without a new
collider. Check simple trace hits and maintenance eligibility separately.
When testing a newly loaded mesh in the editor, wait for mesh compilation
before spawning the trace target so it can create its physics state.

## Ammo item does not require a complete weapon object graph

One authored `VoyageItemAmmo` export with valid primary registration, working
serialization and retained recipe/drop metadata can fabricate and be looted.
In the tested setup, no projectile subexports, `WeaponData`, bullet/case fields,
stock SFX/VFX or damage-type references are required for those two operations.
The stock secondary icon and `ScalePerItem` are also unnecessary there.

This does not establish an absolute minimum schema or removal safety for other
ammo/weapon consumers. Omitted properties can inherit native/class defaults;
absence in serialized output must not be read as a zero or disabled value.

## Craft amount and drop grouping are different settings

For a six-round recipe using stock ammo-box drop configuration:

- Omitting both `MaxDropCount` and `ScalePerItem` produced six boxes with one
  round each.
- Restoring only `MaxDropCount=50`, with `ScalePerItem` still omitted, restored
  one box containing all six rounds.

The second test isolates a sufficient grouping correction for this setup.
Keep an explicit suitable `MaxDropCount` when preserving this behavior; do not
assume `CraftAmount` alone controls how many items share one drop. It does not
prove that exactly `50` is necessary, establish the behavior of every other
limit, or equate drop grouping with inventory stack capacity.

## Caliber is numeric, and omission does not hide it

`VoyageItemAmmo.Caliber` is a float. In the tested item, omission retained
functional fabrication/pickup but yielded the native/class default `9.0`,
displayed as `9mm`. Explicit `45.0` displayed as `45mm`.

Do not use removal as a tooltip-hiding mechanism or attempt to put a weapon
name into this numeric property. An item-specific text override or hiding
mechanism would require separate consumer research and
validation; changing a shared formatter would affect other items.

## Validation boundary

For a reduction or new item, separately check discovery/unlock, fabrication,
output count and grouping, loot transfer, and presentation. Save/load and
multiplayer require their own tests. Retain a known-good artifact before a
change; parser reopen and container verification remain lower gates than
these actual gameplay consumers.

## Cooked JSON validation boundary

For a maintained Unreal project, saved DataAssets own the item object graph and
values. Compare their native readback with a fresh cook and inspect the actual
packed references through [Voyage Tools](../tools/voyage_tools/docs/asset-inspection.md). Stored
object and custom versions describe the package format. They do not imply a
runtime dependency on another item.

When [diagnosing a serialization gap](../tools/uasset/docs/uasset.md#json-round-trip),
use the matching mapping and engine profile. Compare any JSON conversion with
the fresh cook. Keep diagnostic outputs separate from mod sources and builds.
Item changes still need checks in the affected gameplay consumers.

For this filtered UE5.8 import layout, encode an unset import `PackageName` as
the explicit FName `"None"`, not JSON `null`. In the reviewed writer, a null
FName can serialize as name-map index zero, which is not guaranteed to resolve
to `None`. A repeated stable binary roundtrip can therefore preserve an
incorrect first write; semantic readback must compare against the intended
object and import identities. Do not generalize this to byte-identical `.uasset`
JSON roundtrips: fields such as name-map hashes can be recomputed by the writer.

## Personal build menu and nearby materials

On Steam build 27024100 the pawn's `VoyageFabricatorComponent` registers its
owner's root with the loot subsystem using `DefaultInventoryQueryRange`.
The spatial query follows the owner's movement. Blueprint callers can read
its cached inventory references with
`VoyageLootSubsystem.GetInventoryQuerySourceInventories(Fabricator, Inventories, Clear)`.
Set Clear to reset the output before filling it.

The personal menu's **Gather raw materials** action walks the fabricator's
`CurrentInventories`. The cache accessor omits the menu's
`bAllowNearbyQueries` check. To follow the menu's source policy, require a
live inventory with that flag, exclude the destination and skip
`PlayerInventory`, `PlayerVault` and `Hidden`. These paths share the query
origin and filters after that adjustment. Exact membership at range boundaries
has not been compared in game.

`VoyagePatternGatherMaterialsAction.OnExecute` expects the selected
`VoyageInventoryPatternItem` widget inside a `VoyageFabricatorWidget` and
uses a craft count of one. The internal helper accepting outstanding amounts
has no reflected Blueprint entry point. For a custom list, use
`FindSlotsByItem` and `EstimateRemoveAmount` on each source, then call
`TransferSlot` on the destination. Count the actual quantity returned.

## Filtered module inventories: refinery reference

### Inventory change notifications

In the inspected schema, `VoyageBaseInventoryComponent` declares reflected
multicast delegates including `OnInventoryChanged`, `OnInventoryAdd`,
`OnInventoryRemove` and `OnInventorySlotChanged`. These are not absent merely
because a mod's partial editor mirror does not declare them.
The stock `BP_Module_DieselGenerator` Blueprint obtains the internal inventory,
checks validity, and adds its parameterless `Sequencer inventory changed`
callback to `OnInventoryChanged`. That initialization path also explicitly
calls `Update Visualizations`. Thus a stock Blueprint subscription exists;
periodic polling is not required merely to bridge native-to-Blueprint access.
The mapping alone does not establish the delegate's signature type name or
every broadcast site. A consumer must still verify quantity-change coverage,
initial synchronization and save/load lifecycle, and avoid duplicate bindings.

The stock serialized delegate reference resolves to
`/Script/Voyage.InventoryDelegate__DelegateSignature`; its callback has no
parameters. The delegate property owner is
`/Script/Voyage.VoyageBaseInventoryComponent`. In the Diesel Refinery,
`ReceiveBeginPlay` performs the binding and initial visualization update.
The exact inherited `/Script/Voyage.PersistentInterface:OnPersistentActorPostLoad`
event (integer `Version` parameter) defers a visualization update with
`DelayUntilNextTick`; that post-load branch does not itself rebind the delegate.
Runtime coverage of this event-driven pattern includes stack additions/removals,
deposit-all, independent instances and empty or partial inventories across
save/load. It does not establish every native broadcast site or other modules'
lifecycle contracts.

### Manual transfer between character and module inventories

**Static facts** describe the reflected API and ownership path; **runtime
facts** cover normal character-to-module transfer, not every inventory subclass
or combination of stacks. The mechanism does not depend on a particular mod.

**Static facts.** For a character-to-module action, the source is the character's
`VoyageBaseCharacter.WeightInventory`; the target is the physical module's
`GetInternalInventory()` result. Capture the character before possession and
retain that owned reference: querying the possessed pawn afterwards selects
the operator station, not the character. Do not find these owners by periodic
world scans or infer them from whichever inventory window is open.

The native slot transfer is called on the **destination**:

```text
moved = destination.TransferSlot(source, sourceSlot, -1, requestedAmount)
```

`Source`/`SourceSlot` identify the live source entry; `TargetSlot=-1` requests
native destination-slot placement. The return value is the amount moved, not
the remaining count. Receiver and argument direction are part of the contract;
do not infer them from another transfer method's name. Using the native transfer
avoids implementing a separate remove/add transaction or synthesizing slot data.

For slot-based transfers, obtain indices using
`source.FindSlotsByItem(exactItem)`, snapshots them in a function-local array,
then reads each current slot with `GetSlot` before transferring. Recheck item
identity and quantity, cap each positive request by the remaining transfer
budget, and check that the returned count is positive and no greater than the
request before continuing.
Keep the snapshot, remaining budget, current slot and moved amount local to
this invocation. Inventory callbacks can re-enter availability logic during a
mutation; transaction scratch state must not share the actor members that
those callbacks update.

For interchangeable items with a positive unit weight, a weight-limited
destination exposes `GetRemainingWeightSpace()`. Dividing this by the item's
`Weight` and rounding down gives the maximum number of whole units that fit.
For a positive request, `source.RemoveItem(item, requested, -1, true)` draws
from matching stacks. A positive return value can be passed as
`FVoyageItemData.ItemCount` to a single `destination.AddItem` call with
stacking and notifications enabled. This count-only path creates fresh item
data and suits items whose per-instance state can be discarded. Removal and
addition are separate mutations. The consumer owns the outcome if the
destination accepts only part of the debit or refuses it entirely.

Eligibility is checked before mutation and again on execution, not only when
rendering the action hint. The module's item validator must accept the exact
item; native transfer remains responsible for its inventory transaction and
capacity handling. A count budget is distinct from native mass/slot limits.
See the [validator argument caveat](#component-and-interaction-contract): its
inventory argument is not guaranteed to be the module's destination inventory.

**Runtime facts.** Character-to-module slot transfer updates the displayed
count and action availability and respects the consumer's item-count limit.
Both source and target
`OnInventoryChanged` subscriptions keep the availability cache current without
a new polling timer. Initialization explicitly refreshes it; exit/EndPlay and
re-entry unbind old subscriptions. The action's `Started` handler is the single
mutation entry point; its provided-action delegate does not duplicate it.

**Limits and reasonable inference.** The earlier symptoms of reversed transfer
and occupied weight with no visible contents demonstrate that plausible
inventory calls are not enough to validate a transaction. They do not prove
that every other transfer API is broken, or uniquely identify the cause of
every inconsistent state. Exhaustive partial/split-stack conservation, failure
paths and multiplayer remain outside confirmed runtime coverage. Function-local scratch state is a
defence against synchronous callbacks, not proof that all delegates broadcast
synchronously on every native path.

See [action/hint ownership](vehicle-and-hud-modding-patterns-knowledge.md#action-execution-and-action-presentation-are-separate-contracts).

### Native removal and compensating resource additions

Bounded native inspection establishes that
`VoyageBaseInventoryComponent.RemoveItem` returns the number actually removed,
not the remaining inventory or the unfulfilled request. The weight-limited
subclass uses the same implementation. For a request of one item, return `1`
means success and `0` means nothing was removed. The requested slot is preferred,
not exclusive: removal can continue through other matching-item slots. Preserve
the notification-enabled call path when visual consumers subscribe to inventory
changes; do not directly mutate the serialized item map or a HUD count.

`VoyageModuleComponent.AddResource` returns the accepted resource delta, not
the new balance. Its native adjustment path can clamp the resulting resource
amount to a capacity-derived limit (unless its bypass branch applies).
Consequently, adding back a debit is not an unconditional rollback contract:
check the returned delta and the actual resource balance against the captured
pre-debit value, with an appropriate numeric tolerance.

These are static native contracts, not proof of an atomic inventory/energy
transaction or of a complete weapon firing path. A consumer must validate
prerequisites before spending, prevent reentrant double spending, handle failed
debits and compensation explicitly, and obtain gameplay validation. Do not
transplant executable addresses into runtime code.

Reproduce by locating the reflected native registration with
`python -m tools.native_access names`, then following the bounded thunk,
constructor/vtable and implementation with `python -B -m tools.native_access members`.
Raw inspection output follows the [artifact lifecycle](artifact-lifecycle-rule.md).
Exact addresses and extracted inputs retain their build provenance; recheck the
general contract when current evidence disagrees.

### Component and interaction contract

Static inspection identifies the displayed Diesel
Refinery as `/Game/Blueprints/Modules/Generators/BP_Module_DieselGenerator`;
Portable Petrol Refinery is `BP_Module_PetrolGenerator_Portable` in the same
directory. These are inventory references, not donors for fuel-conversion
behavior in an ammunition container.

Both have an SCS `VoyageInventoryWeightLimitedComponent` with these serialized
settings: `Type=Container`, `Access=ReadWrite`, `bAllowBeyondWeightLimit=false`,
`AcceptedItemCategories=[Organic]`, `bAllowFiltering=false`,
`DepositAllCategoryFilter=[DA_ItemCategory_Organic]`,
`bAllowNearbyQueries=false`, and `bAutoCloseHudWhenEmpty=false`.
The weight component derives from `VoyageBaseInventoryComponent` and exposes
float `MaxWeightLimit` separately from the base's integer `Capacity`.
Do not mistake an inventory slot limit for an item-count or mass limit.

The Diesel Refinery actor also implements the native
`/Script/Voyage.VoyageInventoryItemValidatorInterface`. Its Blueprint event is
`ValidateItem(VoyageBaseInventoryComponent* Inventory, VoyageItem* Item,
bool& bIsValid)`; the stock body returns whether `Item.Category` is Organic.
This provides a concrete candidate for item-identity filtering in another
module. `DepositAllCategoryFilter` must not be assumed to be an exact-item
acceptance rule; the inspected stock object uses both category settings and
the validator interface.

`ValidateItem` can receive the player's source `WeightInventory` with the
accepted item, so the inventory argument is not necessarily the destination.
Do not require `Inventory == module-owned inventory` for item acceptance. For
an actor-specific whitelist, compare item identity without that destination
assumption, as the stock refinery predicate also ignores the inventory
argument. This does not establish every native call site or make the predicate
the only possible cause of a transfer failure.

Diagnostic state must also be owned explicitly: creating a new overlay on every
validator call covers earlier observations with fresh default text. An apparent
unsampled open event in that topmost widget is not evidence that the event never
ran. Reuse bounded diagnostic UI, preserve independent event samples, and never
make the gameplay return path depend on successful diagnostic widget creation.

The Diesel Refinery's `InteractiveObjectComponent` uses `WidgetOverlay`,
`PartId=100`, and `/Game/Data/UI/OverlayWidgets/DA_Widget_Container`.
Its SCS node owns a child `BoxComponent` (`Box1`): the serialized collision
profile is `Interactive`, object type is `ECC_GameTraceChannel2`, and the
`Interact` response is `Block`. The scene interaction component is not itself
a ray-hit shape. Preserve both the acquisition shape and its attachment to
the interaction provider; an overlay reference and part ID alone are not a
complete stock interaction assembly.
`InteractGetInventory` returns `ModuleComponent.GetInternalInventory()` for
that part. The inventory is a component of the persistent module actor, not
of an operator pawn. In its setup path, when over-limit storage is disabled,
the actor calls `SetMaxWeightLimit` with the component's `MaxWeightLimit`.

Inventory object identity and effective capacity are separate contracts. A
serialized `MaxWeightLimit` value does not by itself recompute the effective
weight budget used by UI and admission checks.

Bounded native inspection confirms that
`SetMaxWeightLimit` stores the base field and then runs a separate recomputation:
it initializes another internal value from that field and adds entries from a
modifier collection. Direct serialized property assignment does not execute
that setter path. The stock setup call is consequently meaningful and must not
be dropped as an apparent redundant assignment. Applying the limit through the
setter does not require clearing or recreating inventory contents.
The UI/admission consumers of the derived value have not been independently
traced here. Do not write native offsets or destroy excess inventory contents
when applying a lower limit.

The stock assembly and bounded runtime results do not validate every
replacement or deposit route. A mod must still verify native inventory
discovery, validator dispatch for every supported deposit route, interaction
selection, and save/load of the actual instance. A weight budget intended to
admit a fixed item count needs boundary tests: full-batch and single-item
transfers, partial refill, and rejection beyond the intended count.
Floating-point rounding and native partial-transfer behavior have not
been established by this static inspection. Never silently accept extra items
or discard rejected ones to compensate for a failed boundary test.

Use [focused inspection](../tools/voyage_tools/docs/asset-inspection.md) on the refinery with
`--view components` and `--function ValidateItem`. Read exact exports for
component defaults and interfaces. Use `--pseudo` for pseudocode and `schema`
for `VoyageBaseInventoryComponent` and `VoyageInventoryWeightLimitedComponent`.
Raw evidence follows the artifact lifecycle.
