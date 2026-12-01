# Build and author Railgun

[Project/Voyage.uproject](Project/Voyage.uproject) owns the saved release assets.
The sole public [producer](Build-Railgun.ps1) cooks a temporary copy and packages its
explicit inventory. It does not regenerate graphs, models or primary DataAssets.
The shared [Unreal project rule](../../docs/unreal-project-rule.md) owns working-copy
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
| `Build/` | Cooked serialization contracts and catalogue descriptor. |
| `slideshow/` | Publication images. |

[EditorSupport.json](Project/EditorSupport.json) declares the native
`RailgunSupport` plugin. Its `Voyage` module preserves `/Script/Voyage` identities;
`RailgunEditor` supplies the settings test commandlet. Public BPT
preparation supplies this support and `BlueprintTextWorkspace`, using the shared
[native support provider](../../tools/unreal-editor-support.md) for build/reuse
and loading checks. Neither plugin's DLLs belong in the game payload.

[New-RailgunProjectCopy.ps1](New-RailgunProjectCopy.ps1) uses the
[shared pipeline](../../tools/mod-setup.md#shared-mod-pipeline) to copy current maintained
inputs, including uncommitted edits, into a fresh directory below `Tmp/Railgun/`.
It returns the copied `.uproject` path. Build and test entry points create their
own copies and remove them on success, retaining reports and candidate packages.
On failure, use the retained copy and diagnostics to investigate.

### Model authoring and preview

The saved meshes, materials and component hierarchy in `Project/Content/` own
the gun model. `Assets/Model/Railgun.glb` is its review/editing copy under the
[shared project ownership rule](../../docs/unreal-project-rule.md).
Component roles, transforms, interaction boxes and collision are saved in the
project; [model bindings](ARCHITECTURE.md#model-bindings) explain their purpose.
The producer selects saved packages from `Content/Mods/Railgun/Visual/` plus its
explicit owned inventory; it does not load a separate model recipe.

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
They are excluded from the explicit release inventory; the game supplies the
real objects. Railgun's own assets, including its three primary DataAssets,
remain authored project content. On a game update, use the candidate workflow
below to revalidate these dependencies; a failed reference or serialization
check requires correcting the affected input before release.

## Build and test

From the repository root, use the shared PowerShell launcher. The producer
reserves the Unreal queue for its entire operation:

```powershell
python -B tools/run_powershell.py mods/Railgun/Build-Railgun.ps1 -Install
```

Omit `-Install` to prepare only. `-OutputRoot` selects a fresh directory below
`Tmp/Railgun/`; `-ArtifactVersion` labels that run, not the release version.
The archive name remains `Railgun-V<N>.zip`.
`-AllowDirtySource` explicitly permits uncommitted inputs, including when
building with `-Install`. `-EngineRoot` and `-GameRoot` override local installation
paths. The default editor is the reviewed UE 5.8.2 installation at `P:/UnrealEngine/UE_5.8`.
`-CacheRoot` selects external engine cache storage.
The parser profile is `UE5_8`; the accepted source-build pin lives in
[game-build.json](game-build.json). On a pin mismatch, follow the shared
[candidate workflow](../../docs/release-and-installation-rule.md#game-update-and-candidate-builds)
for `-IgnorePinnedGameVersion`.

Cook and IoStore packaging use the [shared pipeline](../../tools/mod-setup.md#cook-and-container-stages).
Railgun supplies its owned inventory and selects tagged cook for all packages,
plus its shader policy. The common cooker transports the large inventory by file;
there is no mod-specific cook commandlet. The DataAsset conversions below run on
the returned stage before shared packaging. The producer maps its generated
registry to `../../../Voyage/Mods/RailgunCatalogue/AssetRegistry.bin` and uses
the [shared additional-file packager](../../tools/pak-files.md) to create and verify
the PAK. It supplies that result as `CompanionPak`; the common container stage obtains game
`scriptobjects.bin` and verifies the final package set.

The producer reads the primary DataAssets, cooks the owned inventory,
converts the required cooked serialization and verifies the final container, registry, ZIP
and release manifest. The registry is derived from fresh owned DataAsset
readbacks. A build-only result has `status: built` and returns `archivePath`, `releaseManifestPath` and
`validationSummaryPath`.

Build validation follows the operations that actually transform or package
data: shared DataAsset conversion compares native state, fresh cook and rewritten
packages; registry creation reopens its output; PAK packaging verifies paths and
bytes; container verification checks the selected package set. The validation
summary reports these operations and leaves runtime acceptance pending.

The model is already authored in the project and undergoes ordinary Unreal cook,
so the producer does not separately re-prove its hierarchy, transforms or collision
after each build. Model checks belong to [change acceptance](#model-authoring-and-preview).
Settings-loader regressions likewise run for affected behavior changes, not
as a packaging step. This keeps checks tied to a concrete transformation or
integration risk rather than maintaining a parallel description of the project.

The release ZIP contains the `Railgun.pak/.utoc/.ucas` triplet and `Railgun.ini`
under `Voyage/Content/Paks/`, plus the loose content-only descriptor at
`Voyage/Mods/RailgunCatalogue/RailgunCatalogue.uplugin`. The PAK's registry
contract belongs to [primary assets and research](ARCHITECTURE.md#primary-assets-and-research).

When changing settings bindings, schema bounds/fallbacks or reload behavior,
run the saved Blueprint loader integration test in its own disposable project:

```powershell
python -B tools/run_powershell.py mods/Railgun/Test-Railgun.ps1
```

[Test-Railgun.ps1](Test-Railgun.ps1) accepts `-EngineRoot` and a fresh
`-OutputRoot` below `Tmp/Railgun/`. On success, its `reportPath` points to
`settings-validation.json` with status `passed`. It covers saved
Blueprint execution with schema-derived field bindings, inclusive bounds,
out-of-range fallbacks and reload/reset behavior. The schema determines the
setting set; the test does not pin its count or order. These checks catch
incorrect getter arguments and stale assigned values in the consumer. Grammar,
duplicate keys and case handling belong to the shared parser suite. Game
lifecycle remains a separate acceptance boundary.

## Install an existing candidate

[Install-Railgun.ps1](Install-Railgun.ps1) installs the supplied release manifest
without rebuilding. The [shared installation operation](../../tools/release-installation.md#install-a-candidate-with-settings)
replaces the complete INI from that candidate's ZIP together with the container
and plugin descriptor. `-ValidateOnly` returns the read-only plan.

```powershell
python -B tools/run_powershell.py mods/Railgun/Install-Railgun.ps1 -ReleaseManifest '<returned releaseManifestPath>'
```

Pass `-AllowDirtySource` when the candidate contains uncommitted source;
`-GameRoot` overrides the game installation. The game must be closed.
`Build-Railgun.ps1 -Install` delegates to this same installer after a successful
build and returns `status: installed`.

## Changing settings

After changing the schema or canonical INI, validate those inputs once:

```powershell
python -B tools/run_powershell.py tools/Validate-VoyageModSettings.ps1 `
  -SchemaPath mods/Railgun/Settings/Railgun.settings.json `
  -DefaultIniPath mods/Railgun/Assets/Railgun.ini
```

Ordinary builds copy the INI unchanged. Saved Blueprint loader checks cover
runtime behavior separately from this file/schema check.

## Primary DataAsset serialization

The producer reads the maintained ammo, gun and skill natively and cooks them
with tagged properties. The [shared converter](../../tools/data-asset-conversion.md)
processes that fresh cook using the selected mappings and the mod's explicit
package, class and serialization contract. It owns native/cooked comparison,
rewriting and post-write semantic/format validation. Uncooked UAssetGUI parsing
is not this authoring/validation boundary. The producer obtains native state
through the [shared reader](../../tools/data-asset-conversion.md#native-readback),
using the package and class identities in the mod's contract. DataAsset authoring
and serialization conversion are separate operations; BPT JSON is not the
converter's native readback format.

[data-assets-contract.json](Build/data-assets-contract.json) maps the source
assets to metadata-only `Build/*-serialization.json` contracts. These fix
package/version serialization, not gameplay values or complete payloads. Ammo
and gun use unversioned properties; the skill remains tagged. Do not extend
this conversion to unrelated native-child assets by analogy. Import encoding
and comparison constraints belong to the shared
[cooked JSON boundary](../../docs/voyage-item-fabrication-and-pickup-knowledge.md#cooked-json-validation-boundary).

The gun's authored `properties` map is explicitly empty and has no owned property
subobjects. The editor `VoyageItem` mirror uses a map sentinel to retain that
override; its [serializer](Project/EditorSupport/Source/Voyage/VoyageItem.cpp)
preserves complete map values without shipping the sentinel. General
format constraints belong to the shared [serialization contract](../../docs/voyage-cooked-asset-toolchain-knowledge.md#package-serialization-is-a-separate-compatibility-contract).

## Interactive and BPT authoring

Create a working copy before launching Unreal or exporting through BPT:

```powershell
$project = python -B tools/run_powershell.py mods/Railgun/New-RailgunProjectCopy.ps1 `
  -Destination 'R:/Codex/TheLastCaretakerMods/Tmp/Railgun/edit/Project'
python -B tools/run_powershell.py tools/BlueprintText/Invoke-BlueprintWorkspace.ps1 -Action Export `
  -ProjectFile $project -WorkspaceRoot './Tmp/BlueprintText/Railgun-edit' `
  -Asset '/Game/Mods/Railgun/Station/BP_RailgunOperator'
```

Follow the shared [BPT workflow](../../tools/blueprint-workspace.md) for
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
Select the package from [data-assets-contract.json](Build/data-assets-contract.json)
and export it with `ExportDataAsset` into a temporary DataAsset workspace.
Review the full state and changes there, then accept the saved asset. JSON stays
with the workspace. Unreal's Details editor is also available; export the current
saved state when beginning a subsequent BPT editing cycle.

Preserve native class/property identities, serialization defaults and
`VoyageItem::Serialize` behavior when extending the partial mirrors. Save,
review and transfer the intended asset change back, then use the public producer
for native-read/cook/converted-package comparison. The mirrors cover maintained
fields, not the complete game API or arbitrary owned-object creation.
