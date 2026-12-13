# Lazarus Rack asset provenance

`T_LazarusRackIcon` is a UI texture rendered from the empty compact chamber
based on the stock Lazarus Rack from Steam build 27024100, Unreal Engine 5.8.
The reference used the stock rack Blueprint transforms and Nanite geometry
exported with the Voyage GLB exporter. Blender rendered the compact assembly
with the retained pod seat to a transparent 512 × 512 image. The Unreal
resource importer created the saved Texture2D. Revisit the icon when the
compact rack silhouette or its source meshes change.

`SM_CompactLazarusRack` uses the rack body, vent, pump, cable shoes, cabling
and central pod seat from the same build. The source is the Nanite geometry
of the meshes assembled by `BP_Module_Lazarus_Rack` under
`/Game/Blueprints/Modules/Utility/HumanGrowing`. The chamber moves down
107.5 cm. The seat is cut from the platform with its stock UVs and vertex
colors. The editor material placeholders carry the stock object paths
used by the mesh. The installed game supplies those materials. The simple
colliders and named mesh sockets are mod-authored.

The Voyage editor declarations describe selected reflected properties and
calls used by the station. The stock rack's generated class overrides its
native ModuleComponent with VoyageCustomModuleComponent. The rack event
graph supplies physical socket and persistent attachment usage. The stock
pod supplies the seed refrigeration calls. These declarations are authoring
dependencies. Shipping Blueprints referencing this partial mirror require
tagged serialization and the game's native Voyage module.

When updating [RackContracts.h](Project/EditorSupport/Source/Voyage/RackContracts.h),
check the native multicast signatures against Voyage reflection metadata.
`VoyageModuleComponent.OnModulePowerStateChanged` passes the source module
and a power flag. `VoyagePersistentSubsystem.OnActorAttached` and
`OnActorDetached` both pass the child actor and parent scene component.
The latter events are world-wide. Preserve the [owner filters and initial
child check](ARCHITECTURE.md#update-schedule) regardless of load order.

`RackItemReference.h` declares only the editor identity of the external
`VoyageItem` class and its data-asset parents. The reference-only asset at
`/Game/Data/Assets/Modules/DA_Item_Module_LazarusRack_Location_Only` lets the
chamber serialize `VoyageModuleComponent.ItemAsset`. Steam 27024100 mappings
identify this as an ObjectProperty. The placeholder is marked
`BlueprintText.Role=stub`. The producer replaces
that package with the patched stock item and validates the resulting properties
and chamber reference. Recheck the field, external class identity and stock
item path when updating the supported game build.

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

The skill and rack item's descriptions are mod-authored FText with namespace
`BuildableLazarusRack` and key `SeedStorageDescription`. In Steam 27024100 the
skill uses `ST_Modules_Utility.Module_LazarusRack_Desc`, while the item has no
serialized description. The producer replaces/adds the field and checks both
packed values. The shared stock string table remains unchanged.
