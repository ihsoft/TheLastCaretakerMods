# Build and author Railgun

[Project/Voyage.uproject](Project/Voyage.uproject) owns the saved release assets.
The [Python producer](build_railgun.py) cooks the saved assets in a disposable
copy. The shared [Unreal project rule](../../docs/unreal-project-rule.md) owns working-copy
isolation and accepting source edits; the [release workflow](../../docs/release-and-installation-rule.md)
owns installation, game acceptance and candidate selection.

## Files and working copies

| Path | Responsibility |
| --- | --- |
| `Project/Content/` | Authored assets and required editor reference stubs. |
| `Project/Config/` | Required renderer, collision, packaging and project settings. |
| `Project/EditorSupport/` | Native game API mirrors and editor test support. |
| `Project/Tests/Native/` | Saved Blueprint settings-loader integration test. |
| `Assets/` | Model review/editing copy and distributed INI template. |
| `Settings/` | Runtime settings schema and bindings. |
| `Build/` | Content plugin descriptor. |
| `Nexus/` | [Page texts, publication settings and Slideshow images](../../docs/nexus-publication-knowledge.md#mod-owned-page-files). |

[EditorSupport.json](Project/EditorSupport.json) declares the native
`RailgunSupport` plugin. Its `Voyage` module preserves `/Script/Voyage` identities;
`RailgunEditor` exposes the saved settings-loader test to Unreal Python. Public BPT
preparation supplies this support and `BlueprintTextWorkspace`, using the shared
[native support provider](../../tools/unreal-editor-support.md) for build/reuse
and loading checks. Neither plugin's DLLs belong in the game payload.

Use the [working copy example](#interactive-and-bpt-authoring) for editing.
Build and test commands create their own copies. Inspect the reported work
directory if an operation fails.

### Model authoring and preview

The saved meshes, materials and component hierarchy in `Project/Content/` own
the gun model. `Assets/Model/Railgun.glb` is its review/editing copy under the
[shared project ownership rule](../../docs/unreal-project-rule.md).
Component roles, transforms, interaction boxes and collision are saved in the
project; [model bindings](ARCHITECTURE.md#model-bindings) explain their purpose.
The project inventory includes the saved visual assets. The GLB is not a build input.

For an explicitly requested replacement, use the shared
[complete GLB importer](../../tools/unreal-glb-import.md) in a fresh content
directory of the working project. Review its `BP_Model`, then integrate the
accepted hierarchy/resources with the maintained shell and
[model bindings](ARCHITECTURE.md#model-bindings). The imported
graph-free actor does not replace the gameplay shell. Check yaw and pitch around
their authored pivots: the muzzle and descendants must follow, while the base
and unrelated branches remain fixed. Retain the component role bindings and intentional
collision, socket, indicator and cassette bindings when accepting the model.
Routine builds neither import nor require the GLB. On accepting a model change,
check the affected component tags/references, cassette visibility, interaction
areas and placement/pickup collision in the working project, then verify the
affected behavior in game. Geometry and placement values belong to the saved
assets; do not maintain a second JSON copy of those settings.

Use the shared [project model preview](../../tools/blueprint-workspace.md#preview-a-project-model)
with `/Game/Mods/Railgun/Module/BP_Module_Railgun` in a working project to review
the saved assembly. The [GLB preview](../../tools/glb-tools.md) remains available
for the external review/editing copy. Preview workspaces and output remain under
`Tmp/`; accept model changes against the project and affected game behavior.

### Images and audio

Edit images and sound in the Unreal working project. For agent-assisted export
or an explicitly selected replacement file, use the shared
[resource tool](../../tools/unreal-resources.md). Accept reviewed saved assets
through the shared authoring workflow; ordinary builds cook those assets.
No external PNG/WAV copies are maintained as alternative inputs.

| Resource | Asset below `/Game/Mods/Railgun/` |
| --- | --- |
| Scope mask | `Station/T_RailgunOpticalMask` |
| Ready, charging and offline icons | `Station/T_RailgunStatusReady`, `Station/T_RailgunStatusCharging`, `Station/T_RailgunStatusOffline` |
| HUD ammunition indicator | `Station/T_RailgunAmmoIndicator` |
| Fabricator gun and ammunition icons | `Fabricator/T_RailgunIcon`, `Fabricator/T_RailgunAmmoIcon` |
| Research icon | `Research/T_RailgunSkill` |
| Shot audio | `Station/S_RailgunShotBlast` |

Preserve the image references in the HUD/primary assets and the sound's stock
`SC_SFX` binding unless changing those contracts intentionally. Export current
resources below `Tmp/Railgun/` for visual/audio review.

### Game-derived editor inputs

The `Voyage` mirror headers retain their source Steam build and reconstruction
method: reviewed UE 5.8 mappings, native metadata and the named stock consumers.
These are partial hand-reconstructed editor definitions, not a native game SDK.
The current accepted build is recorded in [game-build.json](game-build.json);
it does not replace the individual headers' source provenance.

Saved stock-reference packages in `Project/Content/` are reconstructed editor
placeholders for package/class identities, input actions and localization.
They are marked `BlueprintText.Role=stub` and excluded from the release inventory; the game supplies the
real objects. Railgun's own assets, including its three primary DataAssets,
remain authored project content. On a game update, use the candidate workflow
below to revalidate these dependencies; a failed reference or serialization
check requires correcting the affected input before release.

## Build and test

Configure `game_root` and `engine_root` using the [Python build guide](../../tools/release-build.md#python-builds).
From the repository root run

```text
python -B mods/Railgun/build_railgun.py
```

The producer returns `archivePath`, `releaseManifestPath` and
`validationSummaryPath`. The archive is `Railgun-V<N>.zip`. The project
owns the research tier, costs and recipes. On a game build mismatch follow
the [candidate workflow](../../docs/release-and-installation-rule.md#game-update-and-candidate-builds).

The [project builder](../../tools/release-build.md#maintained-unreal-projects)
discovers the owned inventory and cooks it together. Embedded shader code
and the Windows D3D shader targets keep the saved materials usable without
a separate shader library. The build validates the INI against its schema,
the cooked inventory, registry package set and archive layout. Model or
material edits still require [visual review](#model-authoring-and-preview).

When changing settings bindings, schema bounds, fallbacks or reload behavior,
run the saved Blueprint loader in a separate working copy.

```text
python -B -m tools.voyage_tools.editor_tests mods/Railgun/Project/Voyage.uproject
```

[ValidateEditor.py](Project/Tests/ValidateEditor.py) invokes the
[native test](Project/Tests/Native/RailgunSettingsTest.cpp). The returned
`reportPath` points to `editor-validation.json`. It covers schema-derived
bindings, inclusive bounds, fallback values and reload/reset behavior.
Check the in-game lifecycle separately.

## Install an existing candidate

Use the returned manifest with the [shared installer](../../tools/release-installation.md#python-candidates)
while the game is closed. Add `--allow-dirty-source` for a local candidate
from uncommitted inputs. Use `--validate-only` for a read-only check.

```text
python -B -m tools.voyage_tools.install --release-manifest "<releaseManifestPath>"
```

The triplet and complete `Railgun.ini` go to `Voyage/Content/Paks/`.
The loose descriptor goes to `Voyage/Mods/RailgunCatalogue/RailgunCatalogue.uplugin`.
The PAK carries the [catalogue](ARCHITECTURE.md#primary-assets-and-research).

## Changing settings

Edit [the schema](Settings/Railgun.settings.json) and [the distributed INI](Assets/Railgun.ini)
together. Run the producer to validate the file and the editor test to
validate the saved loader. Installation replaces the complete INI.

## Primary DataAsset serialization

Unreal cooks the two items and skill with [tagged properties and no native
version block](../../docs/voyage-cooked-asset-toolchain-knowledge.md#unversioned-headers-with-tagged-properties).
The [working copy](#interactive-and-bpt-authoring) supplies the
[shared primary asset declaration](../../tools/release-build.md#voyage-primary-assets)
for both the item and skill headers. Keep the extra
[catalogue tags](Project/EditorSupport/Source/Voyage/VoyageCatalogue.cpp)
consistent with the project fields. After an identity change, resave the
asset, check the [three expected primary records](ARCHITECTURE.md#primary-assets-and-research)
in the cooked registry, then check research and both recipes in game.

The gun's authored `properties` map is explicitly empty and has no owned property
subobjects. The editor `VoyageItem` mirror uses a map sentinel to retain that
override; its [serializer](Project/EditorSupport/Source/Voyage/VoyageItem.cpp)
preserves complete map values without shipping the sentinel. General
format constraints belong to the shared [serialization contract](../../docs/voyage-cooked-asset-toolchain-knowledge.md#package-serialization-is-a-separate-compatibility-contract).

## Interactive and BPT authoring

Create a fresh copy from a Python session at the repository root.

```python
from pathlib import Path
from tools.voyage_tools import UPluginMod

mod = UPluginMod(Path("mods/Railgun/Project/Voyage.uproject"))
project = mod.copy_project(Path("Tmp/Railgun/edit/Project").resolve())
print(project)
```

Use the printed path for the project. Follow the shared [BPT workflow](../../tools/blueprint-workspace.md) for
Export/edit/Apply/Preview. For a whole-mod Blueprint preview, pass the
[Railgun Blueprint assets](ARCHITECTURE.md) together in the Export selection,
including the HUD, projectile, effects and INI parser. Run Preview on that
workspace to get a single review page. For native DataAssets, use the
[property authoring workflow](#primary-dataasset-authoring).
Launch interactive Unreal through the [queue](../../tools/unreal-coordination.md).
Accept reviewed changes back into matching paths under `Project/` using the
[shared transfer rules](../../docs/unreal-project-rule.md#project-layout-and-temporary-data).

### Primary DataAsset authoring

Edit ammo, gun and skill in the working copy through the shared
[BPT DataAsset workflow](../../tools/blueprint-workspace.md#edit-an-existing-dataasset).
Select the package from [the project identities](ARCHITECTURE.md#primary-assets-and-research)
and export it with `ExportDataAsset` into a temporary DataAsset workspace.
Review the full state and changes there, then accept the saved asset. JSON stays
with the workspace. Unreal's Details editor is also available; export the current
saved state when beginning a subsequent BPT editing cycle.

Preserve native class/property identities, serialization defaults and
`VoyageItem::Serialize` behavior when extending the partial mirrors. Save,
review and transfer the intended asset change back, then use the public producer
and check discovery and the affected behavior in game. The mirrors cover maintained
fields, not the complete game API or arbitrary owned-object creation.
