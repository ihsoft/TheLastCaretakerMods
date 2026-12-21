# Lazarus Rack asset provenance

`T_LazarusRackIcon` is a UI texture rendered from the empty compact chamber
based on the stock Lazarus Rack from Steam build 27024100, Unreal Engine 5.8.
The reference used the stock rack Blueprint transforms and Nanite geometry
exported with the Voyage GLB exporter. Blender rendered the compact assembly
with the retained pod seat to a transparent 512 × 512 image. The Unreal
resource importer created the saved Texture2D. Revisit the icon when the
compact rack silhouette or its source meshes change.

## Compact chamber mesh

The [recipe](chamber_mesh.py) reads the Nanite meshes and component
transforms of `/Game/Blueprints/Modules/Utility/HumanGrowing/BP_Module_Lazarus_Rack`.
It lowers the body, pump and vent assemblies by 107.5 cm. It clips the root
platform at that height and keeps the connected seat under the pod axis.
If the cut no longer produces 3,864 triangles, inspect the new topology
before changing the selection. Preserve both UV channels, vertex colors
and normals at the cut.

The recipe follows each component's material override when present.
The platform currently needs its root override because the underlying mesh
uses the engine grid material. The four current material paths resolve to
editor stubs during authoring and to the real materials in Voyage. The
[mesh importer](../../tools/voyage_tools/docs/release-build.md#derived-staticmeshes) manages
missing and obsolete generated stubs when the stock bindings change.
After a game update, inspect their alignment on the chamber and seat.

The mod supplies 14 collision boxes around the open bay, the `PodCapture`
and `PodLocation` mounts, and the `Electricity` and `FreshWater` sockets.
The recipe requests a placement floor at local Z = 0 cm. Voyage Tools
measures the compiled bounds to calculate the necessary adjustment.
For changes that must survive [regeneration](../../tools/voyage_tools/docs/release-build.md#refreshing-project-dataassets-and-meshes),
edit `make_chamber` while the mesh is recipe-owned. Preserve the packed
geometry check if switching to direct mesh ownership.

## Editor declarations

The [local selection](Project/EditorSupport/Declarations.json) supplies the
[generated editor declarations](../../tools/voyage_tools/docs/release-build.md#editor-declarations-for-blueprint-graphs)
for the station. The stock rack's generated class overrides its
native ModuleComponent with VoyageCustomModuleComponent. The rack event
graph supplies physical socket and persistent attachment usage. The stock
pod supplies the seed refrigeration calls. These declarations are authoring
dependencies. Shipping Blueprints referencing this partial mirror require
tagged serialization and the game's native Voyage module.

When editing the selection, check the native multicast signatures against
Voyage reflection metadata.
`VoyageModuleComponent.OnModulePowerStateChanged` passes the source module
and a power flag. `VoyagePersistentSubsystem.OnActorAttached` and
`OnActorDetached` both pass the child actor and parent scene component.
The latter events are world-wide. Preserve the [owner filters and initial
child check](ARCHITECTURE.md#update-schedule) regardless of load order.

## Skill and item

The [skill and item](ARCHITECTURE.md#research-and-construction) are saved
Unreal DataAssets derived from the Steam 27024100 game properties and
the accepted chamber settings in UE 5.8. The editor duplicated the
definitions under independent names, including the item's instanced
placement generator. Their generated declarations
use the [shared primary asset base](../../tools/voyage_tools/docs/release-build.md#voyage-primary-assets).
The item keeps the stock explicit false for `bIsRecyclable`. Its editor
default is true so the cook writes the false value.

The stock `/Game/Blueprints/Fabrication/BP_CraftingLocationGenerator_Default`
has native parent `VoyageCraftingLocationGenerator` and declares the double
`MaxRange`. Its editor stub supplies that class and property. The item
owns a generator instance. Voyage supplies the real class at runtime.
The module category and seven part references also use editor stubs.
Keep these dependencies marked `BlueprintText.Role=stub`.

After game updates, check the declarations against current mappings and
review the generator, category, parts and display text dependencies.
Use [AssetNav](../../tools/asset_nav/AGENTS.md#pak-files-and-registrations)
to check for unique `Item:DA_Item_Module_LazarusSeedChamber` and
`Skill:DA_Skill_Engineering_LazarusSeedChamber` registrations. Both facility
packages must still come from the game. Verify the cooked skill grant,
item spawn class, owned generator and module's reverse item reference
against the saved project.

## Chamber effects

The editor-only `BP_Module_Human_Pod` declares the stock `FillTank` timeline,
`SM_LazarusPod_Human`, and `SM_LazarusPod_Human_Window`. The stock timeline's
update drives the glass material's FluidHeight parameter. Its finish event
shows both preview meshes. Returning the original seed presentation therefore
requires resetting the timeline and hiding both meshes. The release package
list excludes this stub and the stock material placeholders.

The chamber spotlight uses stock RGB (133, 198, 255), its soft source radius
and volumetric shadow setting. Four separate emissive ring components use the
stock rack's meshes, material overrides and transforms. Their meshes are
assigned when support becomes active so they do not enlarge the placement preview.
The activity system is the stock rack's `PS_LazarusRack` at the original root
offset. The three steam outlets use the stock locations and
`NS_Steam_Falling_Collision` system, with the approved floor offset applied.
The chamber attaches the `PS_LazarusPod` system to the pod root during docking
and returns it to the upper mount on release.
Its `Bubles` and `VaporFromTop` GPU emitters both use local space.
The stock asset supplies the particle density. Moving and scaling the system
about pod-local Z=27 cm ties the cloud to the moving water.
The game supplies these particle assets. The owned translucent
`M_PodSupportFluid` and an engine cylinder form a moving surface inside the
stock `SM_HumanPodCustomGlass` bounds. The cylinder is assigned after docking.
The pod stub also declares `NiagaraPS` for cleanup of the stock delayed emitter
and `SM_Human_Grow__Pod_Glass_Blur` to restore the seed glass. The empty
level restores the stock `MI_PodGlassFog.FluidHeight` override of -22.
The stock fogged window has translucency sort priority 1. The animated water
uses priority 2. Its lit body has 0.22 opacity. The upper four centimeters of
the unscaled cylinder increase to 0.64 opacity and carry a modest emissive
highlight.

The process recipe and demand are mod-authored. The editor mirror exposes
the native `SetProcessEnabled`, `GetProcessState` and `HasPower` calls.
Preserve the reflected process-state field order and numeric types when
updating the mirror. See [power and water](ARCHITECTURE.md#power-and-water)
for the distinction between base demand and optional work.

## Pod storage screen

The owned `WBP_SeedStorageScreen` replaces only the live widget instance on a
pod docked to the compact chamber. The stock Steam 27024100
`BP_Module_Human_Pod.VoyageModuleWidget` is a `VoyageModuleWidgetComponent`
using `BP_LazarusPodWorld_Widget`. Its native `WBP_LazarusPodScreen` child
owns growth-state updates. The mod leaves those labels alone.
The existing component, draw size, gamma correction and `M_PecoDisplay`
material remain in place. Transient strong references retain the original
instance until release. Presentation is reconstructed after loading a save.

The visual reference uses the stock screen's `VoyageRoboto`, dark linear
RGB (0.0015, 0.005, 0.0065), cyan (0.04, 0.56, 0.67), and orange
(0.85, 0.19, 0.06). The new English messages are mod-authored. The font at
`/Game/UI/VoyageRoboto` is the editor placeholder already used by
ContainerLidLabel, copied for compilation and excluded from the release
inventory. Runtime resolves the game's actual font. Recheck the component
identity, widget lifecycle and font path after relevant game updates.

## Localization

The skill and rack item's descriptions are mod-authored FText with namespace
`BuildableLazarusRack` and key `SeedStorageDescription`. In Steam 27024100 the
skill uses `ST_Modules_Utility.Module_LazarusRack_Desc`, while the item has no
serialized description. Both saved assets own the description. The skill
name still uses `ST_Modules_Utility.Module_LazarusRack_Name` from the game.

The [Russian archive](Project/Content/Localization/BuildableLazarusRackText/ru/BuildableLazarusRackText.archive)
belongs to the `BuildableLazarusRackText` target. Keep the initial widget
text (`Status`) and the runtime update (`CriticalText`) in sync when editing
the critical temperature message. [Check the gathered text](../../tools/voyage_tools/docs/localization.md#check-the-gathered-text)
for both keys. Russian localization was verified in Voyage.
