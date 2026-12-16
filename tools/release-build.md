# Release producers and container verification

## Release producers

Build/cook/package contracts remain with their owning mods. Start with the
selected mod's index and public producer instead of assembling Unreal/retoc
commands manually. A producer that launches Unreal build, generation or cook
must start outside the restricted sandbox from the first invocation, including
a retry with the game version override. Follow the selected producer's documented
engine requirements and the [execution rule](../docs/game-derived-data-rule.md).

For a requested candidate, run the owning producer first. Python builds warn
when the installed Steam build differs from the accepted pin and proceed with
the installed build. For PowerShell, retry a pin mismatch with
`-IgnorePinnedGameVersion`. The
producer still checks current inputs and records the actual build. Resolve a
reported mapping gap through the [mapping guide](mappings.md), then retry.
For a requested release candidate, complete the
[local handoff](../docs/release-and-installation-rule.md#finalize-a-release-locally)
after a successful build. Use the owning installation entry point for deployment.
Mods with a coupled INI must install its complete archived copy
through the [shared settings installation](release-installation.md#install-a-candidate-with-settings);
a container-only installation is insufficient for them.
Each producer derives the next numbered version from its mod's `version.txt`
and writes exactly `<Mod>-V<N>.zip`. Use the `Tmp/<Mod>/` output directory to
label an experiment or attempt; do not pass a descriptive release version.
Publication-time changes to the target number follow the release rule.

The following links are a lookup for work on the named mod, not implementation
examples or shared build/installation contracts:

| Mod | Candidate producer | Mod index |
| --- | --- | --- |
| BoatHUDTotalResources | [Build-BoatHUDTotalResources.ps1](../mods/BoatHUDTotalResources/Build-BoatHUDTotalResources.ps1) | [Index](../mods/BoatHUDTotalResources/AGENTS.md) |
| BuildableLazarusRack | [build_lazarus_rack.py](../mods/BuildableLazarusRack/build_lazarus_rack.py) | [Index](../mods/BuildableLazarusRack/AGENTS.md) |
| ContainerLidLabel | [build_container_lid_label.py](../mods/ContainerLidLabel/build_container_lid_label.py) | [Index](../mods/ContainerLidLabel/AGENTS.md) |
| DonkLiftKeyboardControl | [Build-DonkLiftRelease.ps1](../mods/DonkLiftKeyboardControl/Build-DonkLiftRelease.ps1) | [Index](../mods/DonkLiftKeyboardControl/AGENTS.md) |
| ElectrifiedBoat | [Build-ElectrifiedBoat.ps1](../mods/ElectrifiedBoat/Build-ElectrifiedBoat.ps1) | [Index](../mods/ElectrifiedBoat/AGENTS.md) |
| HelloMacro (example) | [build_hello_macro.py](../mods/HelloMacro/build_hello_macro.py) | [Index](../mods/HelloMacro/AGENTS.md) |
| MooringCable60m | [build_mooring_cable_60m.py](../mods/MooringCable60m/build_mooring_cable_60m.py) | [Index](../mods/MooringCable60m/AGENTS.md) |
| MoreMacros | [build_more_macros.py](../mods/MoreMacros/build_more_macros.py) | [Index](../mods/MoreMacros/AGENTS.md) |
| Railgun | [build_railgun.py](../mods/Railgun/build_railgun.py) | [Index](../mods/Railgun/AGENTS.md) |
| ScopeFix | [build_scope_fix.py](../mods/ScopeFix/build_scope_fix.py) | [Index](../mods/ScopeFix/AGENTS.md) |
| StableGyro | [build_stable_gyro.py](../mods/StableGyro/build_stable_gyro.py) | [Index](../mods/StableGyro/AGENTS.md) |
| VoyageAutoLoader | [Build-VoyageAutoLoader.ps1](../mods/VoyageAutoLoader/Build-VoyageAutoLoader.ps1) | [Index](../mods/VoyageAutoLoader/AGENTS.md) |

The selected producer owns its fingerprint and provenance gates; a development
probe or another mod's builder is not a substitute.

Some preparation phases require a closed game even without `-Install`. The
selected producer checks its own preconditions and reports a running game;
there is no separate game-status or version preflight on the normal path. Do
not manually bypass its source or manifest gates.

For an already-built release, skip build/cook and use the producer's release
manifest through the [installation guide](release-installation.md). A build
manifest is not an installer input. Keep exact commands and stage-specific
details with the owning producer or its mod documentation.

## Python builds

Use the same Python interpreter for setup and builds. Choose CPython 3.12
or 3.13 for the workflows below. Project tools use Python 3.12's
`Path.is_junction()`. Stock-only patches can also use Python 3.11.

| Producer | Source | Required local paths |
| --- | --- | --- |
| [ScopeFix](../mods/ScopeFix/README.md) | Two vector edits on installed assets | `game_root` |
| [MooringCable60m](../mods/MooringCable60m/BUILD.md) | Maintained project with editable stock imports | `game_root`, `engine_root` |
| [BuildableLazarusRack](../mods/BuildableLazarusRack/BUILD.md) | Project patch with a [derived StaticMesh](#derived-staticmeshes) | `game_root`, `engine_root` |
| [StableGyro](../mods/StableGyro/BUILD.md) | Project patch with a [stock DataAsset](#importing-editable-stock-dataassets), derived mesh and INI | `game_root`, `engine_root` |
| [ContainerLidLabel](../mods/ContainerLidLabel/BUILD.md) | Maintained DML project with an INI and schema | `game_root`, `engine_root` |
| [MoreMacros](../mods/MoreMacros/BUILD.md) | Macro input patch and content catalogue | `game_root`, `engine_root` |
| [HelloMacro](../mods/HelloMacro/BUILD.md) | Standalone catalogue example | `game_root`, `engine_root` |
| [Railgun](../mods/Railgun/BUILD.md) | Content plugin with embedded material shaders and an INI | `game_root`, `engine_root` |

### Prepare a checkout

From the repository root, run the following command once per environment.
First setup needs pip, Git, Rust with Cargo and a native linker, the .NET 10
SDK and network access to fetch sources and dependencies. Put the command-line
tools on `PATH`. Setup can run before installing Voyage or Unreal.

```text
python -m tools.voyage_tools.prepare
```

This prepares the Python dependencies, retoc and CUE4Parse. Repeat the command
to check or repair them. For a custom cooked edit that requires the managed
writer, also run `python -m tools.voyage_tools.prepare uassetapi`. See
[toolchain maintenance](toolchain-maintenance.md#voyage-tools-setup) for
selective rebuilds. Producers never download tools. They check the default
dependencies before joining the Unreal queue.

Create the ignored file `voyage.local.toml` at the repository root. Replace
the example paths with local directories. Relative paths start at that root.

```toml
[paths]
game_root = 'D:/SteamLibrary/steamapps/common/Voyage'
engine_root = 'D:/UnrealEngine/UE_5.8'
```

Use the Steam game directory containing `Voyage/Content/Paks`. Keep Steam's
`appmanifest_1783560.acf` in the corresponding `steamapps` directory.
For project builds, point `engine_root` at the directory containing
`Engine/Binaries` and install the UE 5.8 C++ toolchain for the editor host.
If settings are missing, the producer prints the file path and required keys.

### Build a candidate

Run the module shown in the mod README from the repository root. Build
arguments are reserved for choices specific to the mod. The Python producers
above run through [Voyage Tools](voyage_tools/__init__.py) without PowerShell,
the Inspector executable or UAssetGUI. Git and retoc run as external tools.
Project builds also run the engine's own build tools and editor. A custom
recipe can require additional tools such as the .NET SDK for a package assembler.

The game files and cook target are **Windows**. Python selects the editor,
UnrealPak, build scripts and [editor support modules](unreal-editor-support.md#shared-provider-cache)
for the host. Win64 has been verified end to end. Linux host selection has
test coverage only. A project build checks the editor's `UnrealEditor.modules`
and libraries for `WindowsTargetPlatform`, `WindowsTargetPlatformControls`
and `WindowsTargetPlatformSettings` before cooking. Passing this check alone
does not establish that a Linux editor can cook the game.

The API allocates a fresh directory below `Tmp/<Mod>/` and records local
source changes in the manifest. Installation has its own dirty-source policy.
Use the returned `releaseManifestPath` under the run's `output/` directory
for the [Python installer](release-installation.md#python-candidates). Building never installs.

### Read game and candidate assets

Use one reader across related queries. [Game.open()](voyage_tools/game.py)
reads the installed Steam build. `game.reflection` exposes the reviewed
mapping's classes and enums. For a known build without a game installation,
use `Mappings.for_build(steam_build_id)`.

```python
from tools.voyage_tools import Game

game = Game.open()
with game.open_assets() as reader:
    cable = reader.load("/Game/Blueprints/Cables/BP_ModuleCable_Mooring")
    exports = cable.objects
```

For candidate checks pass the path to one `.utoc` to `game.open_assets(path)`.
`reader.inventory()` lists that container's package files. `reader.load()`
requires the requested package in that container, even if the game contains
the same path. Stock assets remain available to resolve dependencies.
For a plugin directly under `Voyage/Plugins/<Mount>/Content`, use
`reader.load("/<Mount>/Folder/Asset")`. Outputs of cooked stock edits still
use `/Game` paths. For explicit per-export diagnostics, maps and plugins, use
[reader.inspect(path)](asset-inspection.md#strict-python-inspection).
[The reader](voyage_tools/inspection.py) loads CUE4Parse in the Python
process through pythonnet and .NET 10. It has no separate process limits.
Voyage Tools uses the retoc CLI for extraction, packing and verification.
Each retoc call has a timeout and records `result.json`, `stdout.log` and
`stderr.log` in its working directory.

### Stock patches

Use `PatchMod.from_stock(name)` for a patch built entirely from installed game
assets. The builder declares its edits and calls `mod.build()`. Voyage Tools
extracts the selected packages into a temporary workspace and reopens the
packed result to verify the changes. This path needs no repository Unreal project.

```python
mod = PatchMod.from_stock("ExamplePatch")
asset = mod.override("/Game/Data/Example")
asset.replace("Offset", (0, 0, 25))
candidate = mod.build()
```

`override(package)` selects the stock asset. For a Blueprint component, call
`asset.component("VoyageModuleSocketView")` with its Blueprint variable name.
The API follows the component node's template reference. Apply checks and edits
to the returned component.

`replace(property, value)` takes a numeric target for a float property or an XYZ
tuple for a vector. For a Blueprint class default, the API follows the Blueprint
parent chain when the field is inherited and writes the override on the selected
class. An already matching value needs no local override. An unresolved field
fails the build.

`precondition(path, comparison, value)` optionally checks the effective stock
value before editing. Use `==` for an exact reference, calibrated vector or
scalar, and `<`, `>`, `<=` or `>=` for numeric bounds. Dotted paths can check
nested values such as `IntegratedCable.ObjectPath`. The two-argument form
`precondition(path, value)` checks equality. A failed check stops the build.

When a recipe needs the stock Blueprint at a second identity, use
`mod.relocate(package, as_name="NewName")`. It stages the Blueprint under
the new name. Supply any replacement class in a maintained project.
Ordinary property overrides keep the original package path.

Use `mod.copy_package(package, to=destination)` when only the package path
changes and the exported object, class and CDO names must stay intact. The
two `/Game` paths must have equal byte lengths. The copier expects two
references in the header, none in the export stream and no references to the
destination. It checks all decoded exports against the relocated result.
For a temporary input to a custom assembler, `StockAsset.copy_package(to, path)`
writes a pair of loose files without adding them to the release.

Direct edits of unique, locally serialized vectors use Python. Direct cooked
scalar edits, inherited overrides and relocation use the separately published
[UAssetGUI](toolchain-maintenance.md#repair-a-published-binary) on Windows.
Editable Blueprint imports below use the editor for those property changes.

### Maintained Unreal projects

Pass the mod-owned `.uproject` explicitly, relative to the builder file.
Choose `PatchMod` for a patch, `DmlMod` for a DML entry actor, or `UPluginMod`
for a standalone content plugin. Both `PatchMod` and `DmlMod` accept a
`ContentPlugin` for a catalogue. A patch with a catalogue keeps the
`_P` container suffix in `Content/Paks` for stock overrides. A standalone
`UPluginMod` keeps its unsuffixed container name.

```python
mod = DmlMod(Path(__file__).parent / "Project/Voyage.uproject",
             ini="Assets/ContainerLidLabel.ini",
             ini_schema="ContainerLidLabel.settings.json")
candidate = mod.build()
```

The API copies the project and discovers `.uasset` and `.umap` packages under
`Content/`. With current inputs, the same editor process reads metadata,
selects packages and cooks them at their existing virtual paths. A map must
contain a World. An asset and a map cannot share a package name. Mark editor
stand-ins with `BlueprintText.Role=stub` so they stay out of the package.
For a parent Blueprint supplied at runtime by another mod, keep a marked
editor stand-in at the same virtual path.
For DML, the API reopens `/Game/Mods/<Mod>/ModActor` and checks that its cooked
class is a concrete Actor descendant. Keep gameplay in the project and leave
only mod-specific build decisions in the producer.

For a separate diagnostic DML project belonging to the same mod, pass
`actor_name="ExampleProbe"` to `DmlMod` in the `Example` mod directory.
The name must start with the owning mod name and add a suffix. The DML
folder, entry and container use the alternate name. The ZIP, version and
changelog keep the owning mod's identity. This option is for plain DML
actors without an INI or catalogue.

Voyage Tools cooks the selected project packages together using
[unversioned headers and tagged properties](../docs/voyage-cooked-asset-toolchain-knowledge.md#package-serialization-is-a-separate-compatibility-contract).
The builder has no serialization switch or package allowlist. A stock-only
patch edits the existing cooked stream and skips this step. A single cook
can still involve separate editor runs for preparation and registry checks.

Use `cook_settings=CookSettings(embed_material_shaders=True, target_d3d_shaders=True)`
when owned materials need embedded shader code for the Windows D3D target.
For a content plugin, Unreal writes the project's [primary asset IDs](#voyage-primary-assets)
and registry tags during cook. The API checks the registry's package set,
packages the cooked registry in the PAK and installs the descriptor
under `Voyage/Mods/<Plugin>/`. The default catalogue name for `UPluginMod`
is `<Mod>Catalogue`. DML and catalogue registration are independent.

A project-backed `PatchMod` can combine these authored assets with cooked
stock inputs prepared by `override()`, `relocate()` or `copy_package()`. The API keys the
prepared inputs by Steam build and edit recipe. A clean checkout rebuilds the
cache under `Project/Intermediate/`. A warm build reuses matching inputs and
verifies the packaged result. The editable assets remain under `Project/Content/`.

Pass the mod-relative source path with `ini="Assets/<Mod>.ini"`. The layout
packages those bytes as `<Mod>.ini` at the runtime destination. For a flat
file, an optional `ini_schema="<file>.json"` in `Settings/` validates the
distributed bytes. For a sectioned file, supply the same source path and omit
the flat schema. The runtime parser is a Blueprint in the project. Its caller
selects the flat or section-aware class. See the [INI parser integration guide](BlueprintText/Library/IniFileParser/integration.md).

When only the INI differs between editions, declare the default INI on the
project and call `mod.build_variants("Standard", {"Expanded": "Assets/Expanded/Example.ini"})`.
The return value maps both names to candidates. The variants share one cook
and container. Each has its own INI validation, ZIP, manifest and evidence
under `<run>/<variant>/output/`. Install exactly one variant.

Keep project-specific editor checks in `Project/Tests/ValidateEditor.py`. Run
them independently on a disposable copy with
`python -B -m tools.voyage_tools.editor_tests mods/<Mod>/Project/Voyage.uproject`.
The script can read source inputs from `VOYAGE_EDITOR_TEST_MOD`. Write its
`editor-validation.json` with `status` set to `passed` on success under
`VOYAGE_EDITOR_TEST_RUN`. Modify only the disposable project.

### Custom cooked edits and checks

Keep domain-specific changes and checks in the owning mod. Declare them
in the producer so reviewers can see what happens outside the project.

- For a projectless patch, `mod.transform(source, recipe=edit, to=destination)`
  reads one stock package. Omit `to` to patch it in place. The recipe takes
  a `StockAsset`, destination header path and private working directory.
  Write the header and export stream and return the complete list of expected
  export objects. Voyage Tools compares it with the packed result. The
  [managed writer loader](voyage_tools/assets.py) exposes UAssetAPI in the
  Python process through `load_uasset_api()`.
- For a project, `prepare_cooked=prepare` calls `prepare(cook)` before packing.
  Use `cook.header(package)` for a staged file, `cook.registry` for the
  cooked registry and `cook.extract_stock(*packages)` for original inputs.
  `cook.replace_asset(package, header)` replaces a donor with a complete
  `.uasset` and `.uexp` pair. It rejects maps and bulk sidecars. Evidence
  records replacements separately from packages retaining the editor format.
- For additional checks on the actual IoStore, `validate_packed=check` calls
  `check(cook, container)` before release packaging. Open the candidate
  through `cook.game.open_assets(container)` and raise on any discrepancy.
  The release requires the shared checks and the mod's checks to pass.

### Voyage primary assets

For a native Voyage data asset, add `#include "VoyagePrimaryAsset.h"` to an
editor support header under `Source/Voyage/`. Derive the project's mirror from
`UVoyageBaseDataAsset`, preserving the native class names and the scan base
in its inheritance chain. Keep the mod's own fields and any extra registry
tags in that module. The shared base supplies `Type`, `PrimaryAssetNameOverride`,
`Name`, `Description` and `GetPrimaryAssetId()`.

Use `mod.copy_project(destination)` for interactive and BlueprintText work.
The copy operation adds the shared class and generated defaults to editor
support before compilation. The public build and editor tests use this same
path. Leave the generated files in the working copy. The mod's build script
needs no list of primary assets, scan directories or tags.

Voyage Tools reads the [primary asset profile](mappings.md#primary-asset-profile)
for the installed Steam build. This adds no game or editor launch. Editor
support reuses the compiled module when the generated source and other build
inputs are unchanged. Projects without the include do not require this profile.

- The most specific matching native class supplies defaults. An asset may
  override them in the project. The ID uses the effective `Type` and the
  asset's object name unless `PrimaryAssetNameOverride` supplies another name.
- A valid ID also requires the matching scan base and a package under a
  configured directory or a specifically listed object. Excluded directories
  take precedence. Overlapping directories alone cannot select a type.
- If a definition is missing in game, inspect its cooked `PrimaryAssetType`
  and `PrimaryAssetName`, then check the [plugin layout and game discovery](../docs/voyage-cooked-asset-toolchain-knowledge.md#additive-content-plugin-registries).
  A package can be present in the registry without a primary ID.

### Importing editable stock DataAssets

Use `mod.import_data_asset(package)` to keep an editable copy at the stock
package path. Declare changes that must survive a game update in the builder.
For example, the [StableGyro producer](../mods/StableGyro/build_stable_gyro.py)
changes which class the game spawns when the item is placed.

```python
item = mod.import_data_asset(ITEM)
item.precondition("DroppedActor", STOCK_CLASS)
item.replace("DroppedActor", MOD_CLASS)
candidate = mod.build()
```

`ITEM` is a package path such as `/Game/Data/Example`. Use full object paths
such as `/Game/Mods/Example/BP_Pilot.BP_Pilot_C` for class references.
The optional precondition checks the original value during import.
`replace` supports existing direct soft references on the root object with
an empty subpath. Nested edits, collection edits and localized text
replacements are outside this API. Owned objects keep their stock data.

The project must provide the referenced types and editor dependencies.
Loading unversioned stock requires native declarations compatible with the
serialized field layout. A partial mirror sufficient for authoring a new
asset may be insufficient for import. If loading or comparison fails, check
the native layout, class identities, referenced stubs and stock values.

### Refreshing project DataAssets and meshes

The editor reads `VoyageTools.Generator` (`DataAsset` or `StaticMesh`) and
`VoyageTools.SteamBuildId` from each saved asset. A current project reads
metadata and cooks in one editor process.

| Project input | Action during `build()` |
| --- | --- |
| Missing asset or expected generator with a different Steam build | Regenerate from the installed game. |
| Current owned asset | Cook saved edits without stock extraction. |
| Unmarked existing asset | Stop. After reviewing the destination, use `mod.adopt_data_assets(ITEM)` or `mod.adopt_static_meshes(MESH)` once to regenerate and replace it. |
| Wrong class, stub, conflicting owner or incomplete tags | Stop and inspect the project input. |

The pipeline prepares pending imports together in a disposable project,
reopens them for cook and checks the final container before updating the
maintained project. For each refreshed DataAsset, all decoded exports must
match stock with only the declared replacements. The asset records actual
changes in `BlueprintText.ImportEdits`. See [packed mesh checks](#packed-staticmesh-checks)
for the independent checks on every build.

Review `refreshedDataAssets` and `refreshedMeshes` in the build evidence
under `containerValidation`. Backups of replaced or removed files live in
`Tmp/<Mod>/refresh-*/previous/`. A failed refresh blocks the build.
`verify()` requires current inputs and never regenerates them.

Editing a recipe does not invalidate an asset. To regenerate on the same
Steam build, preserve local changes and set aside the target before building.
Regeneration replaces local edits. For lasting changes, update the recipe
or remove the declaration and maintain the asset directly in Unreal.

### Derived StaticMeshes

Project producers can declare how to regenerate an editable Nanite mesh
and independently require a minimum triangle count in the packed asset.
The [chamber producer](../mods/BuildableLazarusRack/build_lazarus_rack.py)
uses both operations.

```python
mod.derive_static_mesh(MESH, recipe=make_chamber)
mod.require_static_mesh(MESH, min_nanite_triangles=1)
candidate = mod.build()
```

`MESH` is the target `/Game/...` package. The [recipe](../mods/BuildableLazarusRack/chamber_mesh.py)
receives a `MeshRecipeContext` with the installed `game`, target `package` and
temporary `work` directory. Return a `MeshSource` with a single-mesh GLB and
a mapping from material slot names to `/Game` material packages. Optional
inputs include box collisions, named sockets, a placement floor in
centimeters and Nanite position and normal precision. Set
`fallback_percent_triangles=0.25` to request a fallback with a 25% triangle
budget. The fraction must be greater than zero and at most one. This leaves
the full-detail Nanite input untrimmed.

The [geometry helpers](voyage_tools/mesh_geometry.py) read single-material
Nanite parts with implicit tangents. `read_geometry(reader, package)` expects
two UV channels. Pass `uv_channels=4` for a four-channel source. The writer
preserves all UV pairs, normals and colors. Keep a consistent vertex layout
within each material. The recipe owns part selection and geometry changes.
See [project refresh](#refreshing-project-dataassets-and-meshes) for when
the recipe runs and how to adopt an existing asset.

On import the mesh records its unique material packages in
`VoyageTools.SourceDependencies`. Existing project materials keep their
ownership. For missing materials the API reads the stock class and creates
editor-only `Material` or `MaterialInstanceConstant` assets with
`BlueprintText.Role=stub` and `VoyageTools.Generator=StaticMeshMaterial`.
A missing or unsupported stock asset stops the refresh.

The API retires a previous dependency only when both stub tags match, no
new binding needs it and Unreal reports references exclusively from the
meshes being regenerated. An empty reference result preserves the stub.
Manual stubs and meshes without a previous dependency list require no
migration. The next regeneration records the list without claiming any
existing stubs. Meshes and stub changes are accepted or rolled back together.

### Packed StaticMesh checks

Voyage Tools checks the [ray-tracing contract](../docs/voyage-cooked-asset-toolchain-rule.md#shipping-nanite-staticmeshes)
for shipped Nanite project meshes with RT enabled. This applies even without
a recipe. Both `build()` and `verify()` read the final UTOC. Missing or
inconclusive evidence for the selected LOD's vertex buffers blocks the
candidate. A declared `require_static_mesh` also checks that the mesh ships,
decodes all Nanite pages and counts triangles in the leaf clusters.

Inspect `containerValidation.staticMeshes` in the build evidence or
`staticMeshes` in the verification report. Installation of the same ZIP
uses the [release manifest](release-installation.md#python-candidates)
without repeating the cook or mesh inspection.

### Importing editable stock Blueprints

Use `PatchMod.import_blueprint()` for a data-only Actor Blueprint that will
be edited in the project. It returns the same property and component selectors
as `override()`. Use `build(refresh_blueprints=True)` to allow the producer
to update missing or outdated project inputs before cooking.

```python
mod = PatchMod(Path(__file__).parent / "Project/Voyage.uproject")
socket = mod.import_blueprint("/Game/Blueprints/Cables/BP_MooringCable_Socket_Male")
view = socket.component("VoyageModuleSocketView")
view.precondition("IntegratedCable.ObjectPath", "/Game/Data/Assets/Cable/DA_Cable_Mooring.0")
view.precondition("IntegratedCableLength", "<=", 6000)
view.replace("IntegratedCableLength", 6000)
cable = mod.import_blueprint("/Game/Blueprints/Cables/BP_ModuleCable_Mooring")
cable.precondition("MaxLengthBase", "<=", 6000)
cable.replace("MaxLengthBase", 6000)
candidate = mod.build(refresh_blueprints=True)
```

Declare all imported packages before refreshing. The project supplies its
`EditorSupport.json`, module rules and engine configuration. The importer
supports data-only Actors with a default scene root, direct component children
and native subobjects. It cannot recover executable Blueprint graphs.

For an empty `EditorSupport/Source/Voyage/` module with `Voyage.Build.cs`,
the importer generates `VoyageStubs.h` and `Voyage.cpp` from the reviewed
mapping and stock exports before compiling editor support. Keep both files
in the project. Their markers record the generator schema, Steam build and
import list. A missing file or changed marker inputs trigger regeneration
of the pair. Review the generated sources alongside refreshed assets.
Handwritten modules remain owner-maintained. Mixing a marked file with a
handwritten counterpart stops refresh. To inspect generated declarations
without writing project files, call `reader.native_stubs(*packages)` in a
[stock reader](#read-game-and-candidate-assets). The result contains
`header` and `source` strings. Mod producers need only declare the imports.

- On first import the API reconstructs editable assets and editor stubs in a
  disposable project. It cooks and reopens the imported overrides for comparison
  with the requested stock edits before accepting source files.
- On the same Steam build, only missing assets are restored. Existing assets
  keep their edits, even if the Python recipe changed. Use
  [BlueprintText](blueprint-workspace.md) to edit current values.
- The API reapplies the recipe to inputs from a different Steam build.
  Review the changes and reapply any manual edits you still need.
  Replaced files are backed up under `Tmp/<Mod>/refresh-*/previous/`.

The importer marks every saved input with `VoyageTools.SteamBuildId`.
Each imported Blueprint records the direct dependencies created for it in
`VoyageTools.SourceDependencies`, including its imported parent and string
tables. This lets refresh detect missing stubs without extracting stock
packages on a warm build. Editor-only inputs also carry `BlueprintText.Role=stub`.
Keep [asset metadata](blueprint-text.md#editor-asset-tags) intact when editing.

For each Blueprint with actual replacements, the importer writes
`BlueprintText.ImportEdits` on the Blueprint asset. It records the owner,
property, effective stock value and imported value. An inherited value also
identifies its source package. The tag describes the last import. Manual
edits can change the current value without changing this history. A normal
build leaves existing history intact, including its absence on older assets.

For a current project with imported Blueprints, one Unreal process loads the native modules,
reads the tags, selects the release packages and cooks that same copy.
If refresh is needed, the editor stops before cooking. Python verifies and
accepts the updated assets into the maintained project, then takes a fresh
copy for the build. Initial import and repair can
require additional editor processes.

Use `mod.refresh_blueprints()` on its own to update sources without a release.
It returns the project-relative paths it changed, or an empty list when all
inputs are current. Calling it separately before `build()` adds an editor
pass. Plain `build()` and `verify()` reject missing or outdated Blueprint imports.

If an existing import destination has no source build tag, refresh stops to
protect authored content. Review the asset and restore its tagged version
from source control if appropriate. On an import failure, inspect the
reported refresh directory and check the project declarations against the
game's mappings.

## Release container verification

```powershell
$check = & .\tools\Test-VoyageContainer.ps1 -Container '<exact .utoc>'
$check = & .\tools\Test-VoyageContainer.ps1 -Container '<exact .utoc>' `
    -ExpectedPackageList '<release-owned expected-paths.txt>'
```

The tool verifies one exact container and returns `status`, `packageCount`,
`packageSetMatches`, `reportPath`, and `packageListPath`. Supply an independently
maintained expected package list when exact scope matters; comparing the
container against its own returned list is circular. Without an expectation,
`packageSetMatches` is null. Read the detailed report only for a failed or
unexpected result.

The check does not establish mount precedence, game compatibility, or gameplay
behavior. For an already-built release, continue with the
[installation guide](release-installation.md). Tool-development regressions
belong in [toolchain validation](toolchain-validation.md).
