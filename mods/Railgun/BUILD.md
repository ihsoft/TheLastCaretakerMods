# Build and author Railgun

[Project/Voyage.uproject](Project/Voyage.uproject) owns the saved release assets.
The [Python producer](build_railgun.py) cooks the saved assets in a disposable
copy. The shared [Unreal project rule](../../docs/unreal-project-rule.md) owns working-copy
isolation and accepting source edits; the [release workflow](../../docs/release-and-installation-rule.md)
owns installation, game acceptance and candidate selection.

## Files and working copies

| Path | Responsibility |
| --- | --- |
| `Project/Content/` | Authored assets, editor reference stubs and [Russian translations](Project/Content/Localization/Railgun/ru/Railgun.archive). |
| `Project/Config/` | Renderer, collision, packaging, project settings and the [Railgun Localization Dashboard target](Project/Config/DefaultEditor.ini). |
| `Project/EditorSupport/` | Local declaration selection and generated Voyage module. |
| `Assets/` | Model review/editing copy and distributed INI template. |
| `Settings/` | Runtime settings schema and bindings. |
| `Build/` | [Catalogue descriptor](Build/RailgunCatalogue.uplugin) declaring the [Railgun localization target](../../tools/voyage_tools/docs/release-build.md#content-plugin-localization). |
| `Nexus/` | [Page texts, publication settings and Slideshow images](../../docs/nexus-publication-knowledge.md#mod-owned-page-files). |

[EditorSupport.json](Project/EditorSupport.json) declares the native
`RailgunSupport` plugin. Its `Voyage` module preserves `/Script/Voyage` identities.
Public BPT preparation supplies this support and `BlueprintTextWorkspace`
through the shared [native support provider](../../tools/UnrealEditorSupport/docs/unreal-editor-support.md).
Keep editor binaries out of the game payload.

Edit English labels in the assets. The [gather script](Project/Config/Localization/Railgun_Gather.ini)
includes `Content/Mods/Railgun` and `Content/Data/Assets`. Use culture-invariant
text for symbols such as the central reticle. If the build reports missing
or stale translations, use the [translation workflow](../../tools/voyage_tools/docs/release-build.md#content-plugin-localization)
and the generated `output/localization/Railgun/ru/Railgun.archive` to update
the [project archive](Project/Content/Localization/Railgun/ru/Railgun.archive).

Use the [working copy example](#interactive-and-bpt-authoring) for editing.
The producer creates its own copy. Inspect the reported work directory if an operation fails.

### Model authoring and preview

The saved meshes, materials and component hierarchy in `Project/Content/` own
the gun model. `Assets/Model/Railgun.glb` is its review/editing copy under the
[shared project ownership rule](../../docs/unreal-project-rule.md).
Component roles, transforms, interaction boxes and collision are saved in the
project; [model bindings](ARCHITECTURE.md#model-bindings) explain their purpose.
The project inventory includes the saved visual assets. The GLB is not a build input.

For an explicitly requested replacement, use the shared
[complete GLB importer](../../tools/project_assets/docs/unreal-glb-import.md) in a fresh content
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

Use the shared [project model preview](../../tools/BlueprintText/docs/blueprint-workspace.md#preview-a-project-model)
with `/Game/Mods/Railgun/Module/BP_Module_Railgun` in a working project to review
the saved assembly. The [GLB preview](../../tools/glb/docs/glb-tools.md) remains available
for the external review/editing copy. Preview workspaces and output remain under
`Tmp/`; accept model changes against the project and affected game behavior.

### Images and audio

Edit images and sound in the Unreal working project. For agent-assisted export
or an explicitly selected replacement file, use the shared
[resource tool](../../tools/project_assets/docs/unreal-resources.md). Accept reviewed saved assets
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

The [local selection](Project/EditorSupport/Declarations.json) supplies
[generated Voyage declarations](../../tools/voyage_tools/docs/release-build.md#editor-declarations-for-blueprint-graphs).
Keep the selected default components, root identities and stored fields with
the authored assets. After a game update compare changed class defaults
and the cooked overrides before accepting [the game pin](game-build.json).

Saved stock-reference packages in `Project/Content/` are reconstructed editor
placeholders for package/class identities, input actions and localization.
They are marked `BlueprintText.Role=stub` and excluded from the release inventory; the game supplies the
real objects. Railgun's own assets, including its three primary DataAssets,
remain authored project content. On a game update, use the candidate workflow
below to revalidate these dependencies; a failed reference or serialization
check requires correcting the affected input before release.

The charge readout uses Unreal's default Roboto Regular with a fallback for
the multiplication dot in Russian energy units. The HUD uses empty UE 5.8
`FontFactory` assets marked as stubs for `ShareTechMono-Regular_Font` and
`DSEG7Classic-Bold_Font`.
Their package paths and `Font` class match the stock assets checked with AssetNav
on Steam build 27464364. Recheck these identities and the default typefaces
after game updates. For [local HUD previews](../../tools/BlueprintText/docs/blueprint-text.md#local-hud-fonts),
keep font files and generated HTML under `Tmp/`.

## Build and test

Configure `game_root` and `engine_root` using the [Python build guide](../../tools/voyage_tools/docs/release-build.md#python-builds).
From the repository root run

```text
python -B mods/Railgun/build_railgun.py
```

The producer returns `archivePath`, `releaseManifestPath` and
`validationSummaryPath`. The archive is `Railgun-V<N>.zip`. The project
owns the research tier, costs and recipes. On a game build mismatch follow
the [candidate workflow](../../docs/release-and-installation-rule.md#game-update-and-candidate-builds).

The [project builder](../../tools/voyage_tools/docs/release-build.md#maintained-unreal-projects)
discovers the owned inventory and cooks it together. Embedded shader code
and the Windows D3D shader targets keep the saved materials usable without
a separate shader library. The build validates the INI against its schema,
the cooked inventory, registry package set and archive layout. Model or
material edits still require [visual review](#model-authoring-and-preview).

When changing the loader, check an explicit override, a boundary value and
the fallback for a missing key in game. Re-enter the station after editing
the INI and check that the new setting affects its consumer. Schema validation
alone cannot verify live reload.

For ammunition-card edits, verify the cooked fields and compiled assignment
receiver against the [ammunition contract](ARCHITECTURE.md#authored-ammunition-contract).
Include cards in fabrication and local construction menus in the live-reload
check above.

## Install an existing candidate

Use the returned manifest with the [shared installer](../../tools/voyage_tools/docs/release-installation.md#python-candidates)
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
together. Run the producer and follow the [loader checks](#build-and-test).
Installation replaces the complete INI.

## Primary DataAsset serialization

Unreal cooks the two items and skill with [tagged properties and no native
version block](../../docs/voyage-cooked-asset-toolchain-knowledge.md#unversioned-headers-with-tagged-properties).
The [working copy](#interactive-and-bpt-authoring) supplies the
[shared primary asset declaration](../../tools/voyage_tools/docs/release-build.md#voyage-primary-assets)
for both items and the skill. After an identity change, resave the asset,
check the [three expected primary records](ARCHITECTURE.md#primary-assets-and-research)
in the cooked registry, then check research and both recipes in game.

The gun's authored `Properties` map is empty. Standard serialization may omit
it. Keep the normal item serializer. For ammunition, check the
[carrier and drop behavior](ARCHITECTURE.md#primary-assets-and-research)
after serialization changes.

## Interactive and BPT authoring

Create a fresh copy from a Python session at the repository root.

```python
from pathlib import Path
from tools.voyage_tools import UPluginMod

mod = UPluginMod(Path("mods/Railgun/Project/Voyage.uproject"))
project = mod.copy_project(Path("Tmp/Railgun/edit/Project").resolve())
print(project)
```

Use the printed path for the project. Follow the shared [BPT workflow](../../tools/BlueprintText/docs/blueprint-workspace.md) for
Export/edit/Apply/Preview. For a whole-mod Blueprint preview, pass the
[Railgun Blueprint assets](ARCHITECTURE.md) together in the Export selection,
including the HUD, projectile, effects and INI parser. Run Preview on that
workspace to get a single review page. For native DataAssets, use the
[property authoring workflow](#primary-dataasset-authoring).
Launch interactive Unreal through the [queue](../../tools/coordination/docs/unreal-coordination.md).
Accept reviewed changes back into matching paths under `Project/` using the
[shared transfer rules](../../docs/unreal-project-rule.md#project-layout-and-temporary-data).

### Primary DataAsset authoring

Edit ammo, gun and skill in the working copy through the shared
[BPT DataAsset workflow](../../tools/BlueprintText/docs/blueprint-workspace.md#edit-an-existing-dataasset).
Select the package from [the project identities](ARCHITECTURE.md#primary-assets-and-research)
and export it with `ExportDataAsset` into a temporary DataAsset workspace.
Review the full state and changes there, then accept the saved asset. JSON stays
with the workspace. Unreal's Details editor is also available; export the current
saved state when beginning a subsequent BPT editing cycle.

Preserve native class and property identities and check effective defaults
when extending the declaration selection. Save,
review and transfer the intended asset change back, then use the public producer
and check discovery and the affected behavior in game. The mirrors cover maintained
fields, not the complete game API or arbitrary owned-object creation.
