# StableGyro build and authoring

## Source layout

`Project/Voyage.uproject` and `Project/Content/` own the maintained Unreal assets.
BPT exports and previews stay in temporary workspaces under `Tmp/BlueprintText/`;
there is no maintained JSON mirror in the project. Native declarations and their
dependency declaration live under `Project/EditorSupport/` and `Project/EditorSupport.json`.
`Project/Config/` contains deliberately maintained configuration. Only
`Project/Intermediate/` is ignored temporary project storage.

`Assets/StableGyro.ini` owns the distributed configuration and comments;
`Settings/StableGyro.settings.json` owns bindings, fallbacks and ranges.
[The producer](build_stable_gyro.py) declares the stock item override and
the [mooring plate recipe](mooring_plate.py). See [editor-input provenance](ARCHITECTURE.md#editor-input-provenance)
for the other dependencies and the contracts to review after game updates.

## Candidate build

Run from the repository root after [preparing Voyage Tools](../../tools/voyage_tools/docs/release-build.md#prepare-a-checkout).
Set `game_root` and `engine_root` once in `voyage.local.toml`.
The [host and cook target requirements](../../tools/voyage_tools/docs/release-build.md#build-a-candidate)
apply to this Unreal 5.8 project.

```text
python -B -m mods.StableGyro.build_stable_gyro
```

The producer builds a loader-free patch. It can [update the maintained inputs](#source-updates)
before packaging. The [project pipeline](../../tools/voyage_tools/docs/release-build.md#maintained-unreal-projects)
discovers the payload from the saved project and skips marked editor stubs.
Keep the [serialization and compass contracts](ARCHITECTURE.md#release-serialization)
when changing the project.

The minimap composite material needs inline shaders. Keep
`bShareMaterialShaderCode=False` and `bSharedMaterialNativeLibraries=False` in
`Project/Config/DefaultGame.ini` under `UnrealEd.ProjectPackagingSettings`.
The release carries no separate shader library. Check appearance in game
when changing the [material packaging](../../docs/voyage-cooked-asset-toolchain-knowledge.md#self-contained-materials-in-additive-mods).

Use `archivePath` for the ZIP, `releaseManifestPath` for [installation](#installation)
and `validationSummaryPath` for `build-evidence.json`. Inspect
`containerValidation` for the package inventory, mesh checks, settings count
and any refreshed assets. Failed builds keep diagnostics under `Tmp/StableGyro/`.

## Source updates

The builder checks `VoyageTools.SteamBuildId` on each generated asset.
A missing asset or a different installed Steam build runs the corresponding
recipe. Current assets keep their saved edits. When both need updating, the
pipeline prepares and validates them together. Review accepted changes in
`Project/Content/` before committing. Use `gyro_mod().verify()` to check an
already current project without accepting any changes.

- The [DataAsset import](../../tools/voyage_tools/docs/release-build.md#importing-editable-stock-dataassets)
  preserves the stock item and its owned objects. The precondition checks the
  stock Gyro class. Only `DroppedActor` changes to the mod child. A changed
  original target or a mismatch in any cooked export blocks acceptance.
  The importer [generates the item declarations](../../tools/voyage_tools/docs/release-build.md#generated-voyageitem-declarations)
  automatically. If either generated header is missing, run the producer
  before editing the graph selection. Keep both headers with the project.
  For placement changes, compare the native defaults, the marked
  `BP_CraftingLocationGenerator_Default` template and the item's own
  instance. `bSupportsPlacementWithoutAim` is true on the template and
  false on the item. The instance must preserve that difference.
- The [plate recipe](mooring_plate.py) takes the positive-Y half and the material
  from the stock Gyro component. Review the [plate geometry contract](ARCHITECTURE.md#port-and-base-layout)
  if the stock layout changes. The [mesh importer](../../tools/voyage_tools/docs/release-build.md#derived-staticmeshes)
  manages generated material stubs. Every build checks the packed Nanite
  geometry and ray-tracing buffers.

Changing a recipe alone leaves a current asset intact. To regenerate it on
the same game version, preserve local edits and set aside only the target
asset before building. Keep the corresponding recipe in sync with permanent
changes. Regeneration replaces hand edits.

## Working copies and Blueprint authoring

Create a fresh working copy below `Tmp/StableGyro/` from the repository root.

```python
from pathlib import Path
from mods.StableGyro.build_stable_gyro import gyro_mod

project = gyro_mod().copy_project(Path("Tmp/StableGyro/authoring/Project"))
```

Use the returned project path with the [BPT workflow](../../tools/BlueprintText/docs/blueprint-workspace.md).
Keep Unreal and BPT work in disposable copies. Check for concurrent edits
and transfer only the intended assets and configuration to the maintained project.

### Item authoring

Export `/Game/Data/Assets/Modules/DA_Item_Module_GyroCopter` through the
[BPT DataAsset workflow](../../tools/BlueprintText/docs/blueprint-workspace.md#edit-an-existing-dataasset).
Inspect the root object's `DroppedActor` and the owned crafting generator and
placement validator. `DroppedMesh` remains null. Use a separate exported
baseline for a property comparison. BPT edits the saved asset, while
[the producer](build_stable_gyro.py) defines what the next stock import reapplies.
Keep the precondition pointed at the stock class when editing the replacement.

## Installation

Close Voyage and pass the returned manifest to the [Python installer](../../tools/voyage_tools/docs/release-installation.md#python-candidates).

```text
python -B -m tools.voyage_tools.install --release-manifest "<releaseManifestPath>"
```

Add `--allow-dirty-source` for an intentional development build.
Add `--validate-only` to check the installation plan. Installation replaces the
complete packaged INI along with the container. For publication, retention
and rollback follow the [release workflow](../../docs/release-and-installation-rule.md).

## Changing settings

Update `Assets/StableGyro.ini`, `Settings/StableGyro.settings.json` and the
owning Blueprint together. Follow the [shared settings procedure](../../docs/runtime-configuration-patterns-knowledge.md#adding-a-setting)
and preserve the [consumer lifetimes](ARCHITECTURE.md#settings-parser).
The build validates the distributed INI against the schema. Check the
Blueprint members, getters, fallback values, bounds and consumers separately.
When removing an option, remove all three uses. Test changed loaders in game.

## Gameplay validation

Choose the affected scenarios when changing behavior or consumed game contracts.
This matrix states required checks; it does not claim they have all passed on
every game build. Established applicability remains in
[architecture](ARCHITECTURE.md#validation-boundary) and
[native altitude compatibility](ALTITUDE-CONTROL.md#compatibility-boundary).

| Changed contract | Required scenarios |
| --- | --- |
| Pitch and actions | W/S in both directions, release hold, both limits, reset once while held, exit/re-entry and disabled pitch on lifecycle paths; remapped controls, preserved stock actions and conditional cargo hint. Cook must retain all three action-value bindings plus cargo event bindings. |
| Altitude braking/hold | Partial/full throttle, threshold crossing, positive and negative Vz acquisition, Ctrl release and delayed reacquisition; positive and zero ascent/descent deceleration, later exact hold and re-entry with climb inertia. |
| Ctrl cap and contact | Preserve existing upward inertia/natural decay while rejecting renewed upward acceleration; allow unrestricted descent, including below the Collective threshold. Exercise release, controller change, EndPlay, invalid references, contact cooldown, swept blocking hits and initial penetration. |
| Independent flight flags | Both flags independently and together; entry reload, native assistance restoration, no saved HoverPitchScale reset with altitude disabled, no XY physics-velocity access with horizontal control disabled, and continued operation of the other control paths. |
| Horizontal damping | Climb, descent, neutral, directional and reversing input; contact release, no Z modification, and no horizontal-state reset from the vertical Collective gate. |
| Four-port/cargo lifecycle | Four simultaneous connections, short/held cargo input and once-per-press behavior, shared live hold threshold in input/hint, saved extra connections loaded with four-port mode disabled, late restoration and native two-port behavior in disabled mode. |
| Mesh/HUD/fuel/settings | Plate placement, detail/material appearance; compass heading from camera and visibility with the vehicle HUD; fuel capacity/consumption without refilling or losing stored resources; missing/invalid settings and next-entry reload. Installation must copy the complete candidate INI. |
| Minimap controls and hints | Inspect press hides/shows only the minimap once per press; both Open Map and Toggle minimap cards remain beside health/charge without obstructing notifications. Check that the shared horizontal row packs cards by their content width without overlap or a fixed inter-card gap; remapped keys, held Inspect, exit/re-entry, fullscreen map open/close from both minimap states, and HUD/UI scaling. |
| Map rendering and settings | Player marker stays centered during flight; POIs and explored regions remain visible; no ship paths/course drawing escapes the map. Coverage 6 means about 3 km to each edge. Opacity affects background and icons together, including after re-entry; compare positive opacity, zero and one, plus missing/invalid INI values. Zero must prevent minimap creation and hide Toggle while Open Map still works; recreate the HUD/restart after settings edits. |
| Interactive map | Third action opens the complete stock map chrome; test pan/zoom, markers, cursor coordinates/distance, Escape close and restored gyro controls/HUD. The full-screen view must not follow the pawn while being panned or inherit passive-map opacity. |
