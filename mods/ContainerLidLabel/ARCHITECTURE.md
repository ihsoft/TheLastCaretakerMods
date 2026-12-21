# ContainerLidLabel architecture

## Supported containers and package ownership

ContainerLidLabel is an additive LogicMod. Its entry class is
`/Game/Mods/ContainerLidLabel/ModActor.ModActor_C`. The loader creates the manager.
The mod leaves the stock container Blueprints unchanged.

`BFL_ContainerTypes` compares `GetClass(Actor)` with exactly these stock classes
under `/Game/Blueprints/Interactives/Containers/`:

| Predicate | Blueprint class |
| --- | --- |
| IsLarge | BP_Inventory_PlayerBox_Large_C |
| IsMedium | BP_Inventory_PlayerBox_C |
| IsSmall | BP_Inventory_PlayerBox_Small_C |

Unknown descendants are intentionally excluded: inheritance alone does not
establish a compatible lid layout or capacity policy. The initial class query
may find them, but the shared handler leaves them unchanged.

The release contains four authored packages under `/Game/Mods/ContainerLidLabel/`:
`ModActor`, `BP_ContainerLidDisplay`, `BFL_ContainerTypes`, and
`Settings/BP_IniFileParser`. Stock text widgets, fonts, icon palettes, materials,
and container classes resolve from the game. The builder discovers release
assets in project Content and excludes stand-ins marked `BlueprintText.Role=stub`.
Native DLLs serve the editor only.

## Discovery and lifetime

`ModActor.Start`, called by BeginPlay, reads settings, obtains
`VoyagePersistentSubsystem`, binds `OnActorRestored`, then synchronously processes
one `GetAllActorsOfClass(BP_Inventory_PlayerBox_C)` snapshot. In the game that base
query includes Large and Small. The same `HandleContainer` processes subsequent
Restored events immediately. There is no manager Tick, work queue, tracked set,
periodic scan, or per-container INI read.

On the supported game build, the inspected SpawnRuntimeActorFromClass and
SpawnRuntimeActorFromData paths emit Restored in their common creation core,
then Spawned in their wrappers for the same actor. Persistence restoration also
uses that core without the Spawned wrapper. Subscribing only to Restored covers those
paths without a second handler for the public spawn pair. This is a bounded
lifecycle contract, not a generic deduplication service for arbitrary repeated
notifications or repeated manual Start calls.

`ConfigureContainer(Actor)` applies capacity and creates a display. Capacity
belongs to the manager: `GetConfiguredWeight(Actor)` selects its snapshot,
`SetMaxWeightLimit` updates the existing inventory, and the existing
`ResourceMeter` is refreshed from `GetPercentWeightUsed()`. Inventory stacks are
not recreated or trimmed.

The display initializes from only its target actor, attaches to `PlayerBox_Lid`,
and owns inventory-name/icon subscriptions and target EndPlay cleanup. It has
no manager reference or manager owner. Target EndPlay destroys the display;
display cleanup unbinds its inventory and target callbacks. Manager Stop only
unsubscribes its Restored handler. Recreating a saved container recreates its
display; the mod introduces no persistent container state.

## Settings ownership

ModActor constructs one parser and reads
`Voyage/Content/Paks/LogicMods/ContainerLidLabel.ini` at initialization, storing
effective capacities in its own fields for all containers. Editing the INI
requires a game restart; there is no per-container read or CDO cache.
The [schema](Settings/ContainerLidLabel.settings.json) owns keys, bindings,
fallbacks and bounds. It is a build-time contract, not a runtime-loaded file:
keep the authored Blueprint getters aligned with it. The unused Max argument
remains omitted, using the parser's declaration default.

## Lid presentation

The added engine WidgetComponent instantiates the stock `BP_PlayerBox_Text`.
It uses Voyage Roboto Bold, size 12, draw size 200x110, scale 0.12, no wrapping.
The stock count, capacity bar and original side label remain game-owned.

Positions below are centimetres in lid-local space. Icon planes use scale 0.05.

| Container | Name centre (X,Y,Z) | Icon centres (X,Y,Z) |
| --- | --- | --- |
| Large | (0,66.4,13.73) | (+/-17,62.27709,13.73) |
| Medium | (0,47.9,13.55) | (+/-17,40.88827,13.55) |
| Small | (0,39,13.1) | (+/-8,33.743553,13.4) |

Small icons sit 3 mm ahead of the label widget plane; preserve that separation
when adjusting the layout. Icons remain vertically aligned with the count and
follow lid motion. This placement is game-validated; geometry-only or null-RHI
checks do not establish absence of flicker.

Left icon planes share the corresponding stock dynamic material. Large/Medium
right icons do the same. Small destroys its stock RightIconPlane after parent
BeginPlay, and the stock updater guards that component before updating its
secondary material. Therefore Small's added right plane owns a separate MID,
created once from the static parent of the left material. Passing the left MID
itself to CreateDynamicMaterialInstance would reuse that MID.

On an icon event, Small reads the secondary palette soft reference, hides the
old right icon and loads the texture asynchronously. Completion compares the
loaded texture path with the current selection before assigning IconTexture
and showing the plane. Cleared, invalid or superseded selections stay hidden.
This loader does not poll or add a container-processing queue.

## Editor dependencies and provenance

The [local selection](Project/EditorSupport/Declarations.json) supplies
[generated declarations](../../tools/voyage_tools/docs/release-build.md#editor-declarations-for-blueprint-graphs)
for the inventory, icon palette and persistent subsystem. The Voyage module
registers the reflected identities for editor compilation. The game supplies
the implementations. BPT owns the Blueprint stand-ins.

| Editor input | Reconstruction and limitation |
| --- | --- |
| The three container classes listed above | Compilation/test stand-ins from stock summaries and component contracts. Stock Large and Small inherit PlayerBox; the editor Small preserves that relation, while Base/Large use Actor and omit the full game hierarchy. |
| `/Game/UI/Game/Inventory/BP_PlayerBox_Text` | UserWidget stand-in supplying the text, font and size methods used by the display. Voyage supplies the live widget. |
| `/Game/UI/VoyageRoboto` | Authored font placeholder for the stock identity, excluded from release. |

Revalidate affected stand-ins when game updates or observations change class
hierarchy, component names, native signatures, icon palettes or lifecycle
contracts. Check the typed icon palette before reading the secondary icon.

## Validation

For container matching or capacity changes, run the [editor checks](../../tools/voyage_tools/docs/release-build.md#editor-tests)
with [the project](Project/Voyage.uproject). The fixtures isolate Small
from the other classes and exercise distinct capacities per size.

In game, rename both fresh and restored containers and change both icons.
Verify Small's right icon updates independently. Cycle the lid, check
capacity and the meter, then remove the container and check for leftover displays.
