# Release producers and container verification

## Release producers

Build/cook/package contracts remain with their owning mods. Start with the
selected mod's index and public producer instead of assembling Unreal
commands manually. A producer that launches Unreal build, generation or cook
must start outside the restricted sandbox from the first invocation.
Follow the selected producer's documented
engine requirements and the [execution rule](../../../docs/game-derived-data-rule.md).

For a requested candidate, run the owning producer first. Python builds warn
when the installed Steam build differs from the accepted pin and proceed with
the installed build. The producer still checks current inputs and records
the actual build. Resolve a
reported mapping gap through the [mapping guide](../../mappings/docs/mappings.md), then retry.
Complete the [local handoff](../../../docs/release-and-installation-rule.md#finalize-a-release-locally)
after a successful build only when release preparation was requested. A test
candidate stays in `Tmp/`; building, installing or accepting it in game does
not change `version.txt` or move `Next` into a numbered changelog section.
Use the owning installation entry point for deployment.
Mods with a coupled INI must install its complete archived copy
through the [shared settings installation](release-installation.md#install-a-candidate-with-settings);
a container-only installation is insufficient for them.
Each producer derives a prospective next number from its mod's `version.txt`
and writes exactly `<Mod>-V<N>.zip`. Several test builds can share that ZIP
name in separate `Tmp/<Mod>/build-<identity>/` directories. Use the run path
and original manifest to identify the tested package; do not change
`version.txt` merely to label an attempt or pass a descriptive release version.
Publication-time changes to the target number follow the release rule.

The table lists the active mods tracked in this repository. See the
[repository hygiene rule](../../../docs/repository-hygiene-rule.md) for historical exclusions.

| Mod | Candidate producer | Mod index |
| --- | --- | --- |
| BoatHUDTotalResources | [build_boat_hud_total_resources.py](../../../mods/BoatHUDTotalResources/build_boat_hud_total_resources.py) | [Index](../../../mods/BoatHUDTotalResources/AGENTS.md) |
| BuildableLazarusRack | [build_lazarus_rack.py](../../../mods/BuildableLazarusRack/build_lazarus_rack.py) | [Index](../../../mods/BuildableLazarusRack/AGENTS.md) |
| ContainerLidLabel | [build_container_lid_label.py](../../../mods/ContainerLidLabel/build_container_lid_label.py) | [Index](../../../mods/ContainerLidLabel/AGENTS.md) |
| DonkLiftKeyboardControl | [build_donk_lift_keyboard_control.py](../../../mods/DonkLiftKeyboardControl/build_donk_lift_keyboard_control.py) | [Index](../../../mods/DonkLiftKeyboardControl/AGENTS.md) |
| ElectrifiedBoat | [build_electrified_boat.py](../../../mods/ElectrifiedBoat/build_electrified_boat.py) | [Index](../../../mods/ElectrifiedBoat/AGENTS.md) |
| ElectrifiedBuildings | [build_electrified_buildings.py](../../../mods/ElectrifiedBuildings/build_electrified_buildings.py) | [Index](../../../mods/ElectrifiedBuildings/AGENTS.md) |
| HelloMacro (example) | [build_hello_macro.py](../../../mods/HelloMacro/build_hello_macro.py) | [Index](../../../mods/HelloMacro/AGENTS.md) |
| MooringCable60m | [build_mooring_cable_60m.py](../../../mods/MooringCable60m/build_mooring_cable_60m.py) | [Index](../../../mods/MooringCable60m/AGENTS.md) |
| MoreMacros | [build_more_macros.py](../../../mods/MoreMacros/build_more_macros.py) | [Index](../../../mods/MoreMacros/AGENTS.md) |
| Railgun | [build_railgun.py](../../../mods/Railgun/build_railgun.py) | [Index](../../../mods/Railgun/AGENTS.md) |
| ScopeFix | [build_scope_fix.py](../../../mods/ScopeFix/build_scope_fix.py) | [Index](../../../mods/ScopeFix/AGENTS.md) |
| SmartOutlet | [build_smart_outlet.py](../../../mods/SmartOutlet/build_smart_outlet.py) | [Index](../../../mods/SmartOutlet/AGENTS.md) |
| StableGyro | [build_stable_gyro.py](../../../mods/StableGyro/build_stable_gyro.py) | [Index](../../../mods/StableGyro/AGENTS.md) |
| TheNorthPack | [build_the_north_pack.py](../../../mods/TheNorthPack/build_the_north_pack.py) | [Index](../../../mods/TheNorthPack/AGENTS.md) |

The selected producer owns its fingerprint and provenance gates; a development
probe or another mod's builder is not a substitute.

The selected producer checks its own preconditions. If a required stage
needs a closed game, follow the reported instructions and retry the producer.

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
| [ScopeFix](../../../mods/ScopeFix/README.md) | Two vector edits on installed assets | `game_root`, `engine_root` |
| [MooringCable60m](../../../mods/MooringCable60m/BUILD.md) | Maintained project with editable stock imports | `game_root`, `engine_root` |
| [BuildableLazarusRack](../../../mods/BuildableLazarusRack/BUILD.md) | Project patch with a [derived StaticMesh](#derived-staticmeshes) | `game_root`, `engine_root` |
| [StableGyro](../../../mods/StableGyro/BUILD.md) | Project patch with a [stock DataAsset](#importing-editable-stock-dataassets), derived mesh and INI | `game_root`, `engine_root` |
| [ContainerLidLabel](../../../mods/ContainerLidLabel/BUILD.md) | Maintained LogicMod project with an INI and schema | `game_root`, `engine_root` |
| [MoreMacros](../../../mods/MoreMacros/BUILD.md) | Macro input patch and content catalogue | `game_root`, `engine_root` |
| [HelloMacro](../../../mods/HelloMacro/BUILD.md) | Standalone catalogue example | `game_root`, `engine_root` |
| [Railgun](../../../mods/Railgun/BUILD.md) | Content plugin with embedded material shaders and an INI | `game_root`, `engine_root` |

### Prepare a checkout

From the repository root, run the following command once per environment.
First setup needs pip, Git, the .NET 10 SDK and network access to fetch
sources and dependencies. Put the command-line
tools on `PATH`. Install UE 5.8 first and configure `paths.engine_root`
in the root `voyage.local.toml` as shown below. Native setup checks for
UnrealPak. Voyage itself can be installed later.

```text
python -m tools.voyage_tools.prepare
```

This prepares the [inspection dependencies](toolchain-maintenance.md#python-dependencies)
and CUE4Parse. Repeat the command
to check or repair them. See
[toolchain maintenance](toolchain-maintenance.md#voyage-tools-setup) for
selective rebuilds. Producers never download tools. They check the default
dependencies before joining the Unreal queue.

For stock extraction and standalone `verify-container`, also run
`python -m tools.voyage_tools.prepare retoc`. This builds just the Rust
library and requires Cargo and a native linker. Repeat it once when upgrading
from the combined CLI and library manifest. ScopeFix extracts stock assets
on every build. Project imports and cooked parents need extraction when their
sources must be created or refreshed, including after a game update.
Packing and checking a staged project requires no retoc installation.

Create the ignored file `voyage.local.toml` at the repository root. Replace
the example paths with local directories. Relative paths start at that root.

```toml
[paths]
game_root = 'D:/SteamLibrary/steamapps/common/Voyage'
engine_root = 'D:/UnrealEngine/UE_5.8'
```

Use the Steam game directory containing `Voyage/Content/Paks`. Keep Steam's
`appmanifest_1783560.acf` in the corresponding `steamapps` directory.
For every producer, point `engine_root` at the UE 5.8 directory containing
`Engine/Binaries`. Packaging uses UnrealPak and the EpicGames.Core and
EpicGames.Serialization assemblies in `Engine/Binaries/DotNET/UnrealBuildTool`.
Project builds also require the C++ toolchain for the editor host.
ScopeFix runs without an editor project, compilation or Cook.
If settings are missing, the producer prints the file path and required keys.

### Build a candidate

Run the module shown in the mod README from the repository root. Build
arguments are reserved for choices specific to the mod. The Python producers
above run through [Voyage Tools](../__init__.py) without PowerShell,
the Inspector executable or either [optional UAsset fork](../../uasset/docs/uasset.md).
Git and UnrealPak run as external tools. Stock extraction runs in process.
Project builds also run the engine's own build tools and editor.

The game files and cook target are **Windows**. Python selects the editor,
UnrealPak, build scripts and [editor support modules](../../UnrealEditorSupport/docs/unreal-editor-support.md#shared-provider-cache)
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

Use one reader across related queries. [Game.open()](../game.py)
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
[The reader](../inspection.py) loads CUE4Parse in the Python
process through pythonnet and .NET 10. It has no separate process limits.
UnrealPak writes and checks IoStore containers. For [additional PAK files](../../AssetPackaging/docs/pak-files.md),
UnrealPak creates the archive and the shared PAK reader verifies it in process.
Stock extraction and standalone container diagnostics use the Rust library
from `prepare retoc`. Stock batches share one mount and conversion context
while retaining separate output directories and manifests per package.
See [exact extraction](asset-inspection.md#extract-an-exact-cooked-package)
for selection and diagnostics. The CLI remains available for fork checks.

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

`replace(property, value)` accepts an XYZ vector already serialized on the
selected object. Its original three doubles must occur exactly once in the
export stream for a change. The writer only changes differing coordinates.
For numeric or inherited Blueprint edits use
[editable imports](#importing-editable-stock-blueprints).

`precondition(path, comparison, value)` optionally checks the effective stock
value before editing. Use `==` for an exact reference, calibrated vector or
scalar, and `<`, `>`, `<=` or `>=` for numeric bounds. Dotted paths can check
nested values such as `IntegratedCable.ObjectPath`. The two-argument form
`precondition(path, value)` checks equality. A failed check stops the build.

To keep a stock Blueprint as a parent of a project child, use
`mod.inherit(package, parent=destination)` in the maintained project.

Use `mod.copy_package(package, to=destination)` when only the package path
changes and the exported object, class and CDO names must stay intact. The
two `/Game` paths must have equal byte lengths. The copier expects two
references in the header, none in the export stream and no references to the
destination. It checks all decoded exports against the relocated result.
For a temporary input to a custom assembler, `StockAsset.copy_package(to, path)`
writes a pair of loose files without adding them to the release.

### Maintained Unreal projects

Declare `PROJECT` after the imports in every builder that uses a maintained
Unreal project, even for a single use. Resolve the path relative to the
builder file. Builders using `PatchMod.from_stock()` omit this constant.
Choose `PatchMod` for a patch, `LogicMod` for a `ModActor` entry point, or `UPluginMod`
for a standalone content plugin. Both `PatchMod` and `LogicMod` accept a
`ContentPlugin` for a catalogue. A patch with a catalogue keeps the
`_P` container suffix in `Content/Paks` for stock overrides. A standalone
`UPluginMod` keeps its unsuffixed container name.

```python
PROJECT = Path(__file__).parent / "Project/Voyage.uproject"

mod = LogicMod(PROJECT,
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

`LogicMod` reopens `/Game/Mods/<Mod>/ModActor` and verifies a concrete
`ModActor_C` with its own class default object. The parent chain must lead
to `Actor` directly or through Blueprints in the container. The installer
places the container in `Voyage/Content/Paks/LogicMods`. A
[compatible loader](../../../docs/voyage-cooked-asset-toolchain-knowledge.md#logicmod-entry-and-installation)
must create the actor in game. DML is one option. The pipeline neither
requires nor installs it. Keep gameplay in the project and leave only
mod-specific build decisions in the producer.

For a separate diagnostic LogicMod project belonging to the same mod, pass
`actor_name="ExampleProbe"` to `LogicMod` in the `Example` mod directory.
The name must start with the owning mod name and add a suffix. The virtual
folder, entry and container use the alternate name. The ZIP, version and
changelog keep the owning mod's identity. This option is for LogicMods
without an INI or catalogue.

Voyage Tools cooks the selected project packages together using
[unversioned headers and tagged properties](../../../docs/voyage-cooked-asset-toolchain-knowledge.md#package-serialization-is-a-separate-compatibility-contract).
The builder has no serialization switch or package allowlist. A stock-only
patch edits the existing cooked stream and skips this step. A single cook
can still involve separate editor runs for preparation and registry checks.

Use `cook_settings=CookSettings(embed_material_shaders=True, target_d3d_shaders=True)`
when owned materials need embedded shader code for the Windows D3D target.
For a content plugin, Unreal writes the project's [primary asset IDs](#voyage-primary-assets)
and registry tags during cook. The API checks the registry's package set,
packages the cooked registry in the PAK and installs the descriptor
under `Voyage/Mods/<Plugin>/`. The default catalogue name for `UPluginMod`
is `<Mod>Catalogue`. Actor discovery and catalogue registration are independent.

A project-backed `PatchMod` can combine these authored assets with cooked
stock inputs prepared by `override()` or `copy_package()`. The API keys the
prepared inputs by Steam build and edit recipe. A clean checkout rebuilds the
cache under `Project/Intermediate/`. A warm build reuses matching inputs and
verifies the packaged result. The editable assets remain under `Project/Content/`.

Pass the mod-relative source path with `ini="Assets/<Mod>.ini"`. The layout
packages those bytes as `<Mod>.ini` at the runtime destination. An optional
`ini_schema="<file>.json"` in `Settings/` validates the distributed bytes
for both [flat and sectioned files](../../docs/mod-setup.md#runtime-ini-preparation).
The runtime parser is a Blueprint in the project. Its caller
selects the flat or section-aware class. See the [INI parser integration guide](../../BlueprintText/Library/IniFileParser/integration.md).

When only the INI differs between editions, declare the default INI on the
project and call `mod.build_variants("Standard", {"Expanded": "Assets/Expanded/Example.ini"})`.
The return value maps both names to candidates. The variants share one cook
and container. Each has its own INI validation, ZIP, manifest and evidence
under `<run>/<variant>/output/`. Install exactly one variant.

### Content plugin localization

Run the usual producer. It gathers and checks declared targets automatically.
Only follow the [translation fix](localization.md#fix-translations) if the
build reports incomplete localization. To add languages to a new or existing
mod, [set up a target](localization.md#set-up-a-target).

### Inheriting a cooked game Blueprint

Use `PatchMod.inherit` when the game must find your child at the original
package and class path. Author the child in the project with the relocated
class as its parent. The declaration maintains that parent and checks the
relationship. It does not create or reparent the child.

```python
PROJECT = Path(__file__).parent / "Project/Voyage.uproject"

mod = PatchMod(PROJECT)
mod.inherit("/Game/UI/Game/HUD/BP_VoyageIngameBoatHud",
            parent="/Game/Mods/Boat/BP_VoyageIngameBoatHud_O")
mod.build()
```

Keep the relocated `.uasset` and `.uexp` in `Project/Content/` with the
recipe and Steam build in `Project/StockAssets.json`. A checkout with both
files and a matching recipe and build needs no extraction. A missing file
or stale input triggers refresh. The [retoc header library](../package_header.py)
runs in the Python process during refresh. Install it with the CLI using
`python -B -m tools.voyage_tools.prepare retoc`.
The producer refuses to overwrite an existing asset
without a matching ownership record.

Both paths must be under `/Game` and use distinct Blueprint names. The
writer requires a lossless header round trip and a split package without
bulk sidecars. It renames the package, generated class, default object and
any generated event function in the name table. Each export must retain its
offset relative to the start of the export stream and its size. The stream
stays byte-for-byte intact, including Blueprint bytecode.

The editor copy loads the cooked parent read-only. Supply the native
declarations needed to load it, as in [Boat HUD](../../../mods/BoatHUDTotalResources/GAME_DERIVED_SOURCES.md).
Unreal cooks the authored child. The producer stages the parent unchanged
and checks the child's superclass and default object template in the final
container before accepting a refresh into the project.

For actors already placed in cooked maps, the map can import component
templates and native subobjects directly from the original package.
Use the [DonkLift](../../../mods/DonkLiftKeyboardControl/ARCHITECTURE.md#streamed-map-compatibility)
option when the child must provide these paths.

```python
mod.inherit("/Game/Blueprints/Vehicles/BP_Forklift_Possesable",
            parent="/Game/Mods/DonkLiftKeyboard/BP_Forklift_Original",
            preserve_instances=True)
```

The child must have no reflected fields of its own, including an
`UberGraphFrame`. Existing unversioned instances depend on inherited field
indices. Supply the native subobject names and attachments in editor support.
After compilation, Unreal creates inherited component overrides in the
working copy during the same cook. The producer checks the public paths,
classes and archetypes under the class and default object in the final
container. This option affects only the child and does not invalidate
the stored parent. Verify streaming and behavior in the game separately.

#### Editor declarations for cooked parents

An inherited project can opt into automatic native declarations with
`Project/EditorSupport/InheritedStubs.json`. The existing `mod.inherit()`
calls supply the stock packages. Projects without this profile keep their
own editor modules. See the [DonkLift profile](../../../mods/DonkLiftKeyboardControl/Project/EditorSupport/InheritedStubs.json)
and its [source contracts](../../../mods/DonkLiftKeyboardControl/GAME_DERIVED_SOURCES.md#editor-declarations).

The generator reads the native Voyage base, export classes, component
references and attachments from the game. The profile selects the reflected
`blueprintFields` and `methods` as `DeclaringClass.Member`. The game supplies
the field types, method signatures and access flags. Use `aliases` for C++
name collisions. Missing or ambiguous registrations require review.

`childActors` maps stock Blueprint names to editor bases for existing empty
Actor stubs. Their first slot must be unused in the inherited templates
because the stub supplies a scene root. The generator follows the stock
Blueprint chain for the remaining slots. For events returning an array of
structs, the editor exposes the value fields preceding trailing delegates.
Set required fields such as enable flags explicitly in the Blueprint.
Keep that projection out of native data serialization.

Keep the generated pair `EditorSupport/Source/Voyage/VoyageInherited.h`
and `VoyageInherited.cpp` with `StockAssets.json`. The generated source owns
the Voyage module registration. A parent refresh, changed profile or missing
generated file triggers generation before the regular cook. The producer
accepts the files together with the verified parent after checking the
container. Handwritten files at those paths block replacement.

### Editor declarations for Blueprint graphs

Use `declare` for native Voyage types needed by authored graphs and tagged
DataAssets. Each project keeps its own selection and generated header. For
[imported Blueprints](#importing-editable-stock-blueprints), [imported items](#generated-voyageitem-declarations)
and [cooked parents](#editor-declarations-for-cooked-parents), start with
the corresponding producer. It already owns those declarations.

Find the reflected owner and member in [AssetNav](../../asset_nav/AGENTS.md#reflection-and-native-code).
Add them before making an [editing copy](#project-copies-and-editor-checks).

```sh
python -B -m tools.voyage_tools declare MyMod VoyageHUD.GameStateTopWidgets VoyageGameStateWidget.BatteryWidget
```

The project needs a local [Voyage editor module](../../UnrealEditorSupport/docs/unreal-editor-support.md#prepare-declared-project-dependencies),
matching game mappings, `pefile` and `capstone`. Supply a type name for an
identity or `Owner.Member` for a field, method or delegate. The command updates
`EditorSupport/Declarations.json` and generates `EditorSupport/Source/Voyage/RuntimeContracts.h`.
Keep both with the project. Make changes through the selection and generator.
The game supplies signatures, Blueprint access and execution pins. If a
signature fails to resolve, check the owner and current registration before
changing the graph.

For structs derived from another native Voyage struct, the generator declares
the base first and preserves inheritance. Do not copy inherited fields into
the derived selection. Engine value types such as `FRotator` use the engine's
declaration rather than a generated mirror.

| Need | Selection |
| --- | --- |
| Editable tagged data without a graph pin | `--store Owner.Field` |
| Complete mapped slot order for a class loading unversioned data | `--serialize Class` |
| Selected struct members for a named graph operation only | `--named Struct` with the required members. Avoid using this partial view for native defaults. |
| Add a component from a graph | `--spawnable Class` |
| Create a default component bound to a property | `--subobject Actor.Field` |
| Set a scene root | `--root Actor.Field` or `--root Actor.Instance=Type` for an unbound instance |

Prefer the game's public methods. `--write Owner.Field` allows a deliberate
editor write to a read-only property. `--expose-callback Owner.Method`
allows a private reflected void handler with no arguments. These exceptions
change only editor access. Check the live receiver, side effects and gameplay
before relying on either. Record the reason with the mod.

Builds refresh declarations on game changes. Selected stored properties
also depend on [native defaults](../../mappings/docs/mappings.md#native-constructor-defaults).
An ordinary build can reuse a current header. After generator changes or
during final review, compare the full output explicitly.

```sh
python -B -m tools.voyage_tools declare MyMod --check
```

Use `--check` alone. It regenerates the graph header in memory and reports
`outdated` with exit code 1 on drift. Inspect the proposed files under
`Tmp/` with `--preview`, then run `declare MyMod` without options to apply.
If imported headers are missing, run the project producer first so the
importer can identify the stock types it owns.

#### Clean up unused declarations

As graphs change, unused stubs can accumulate. During final optimization,
save the finished graphs back to the maintained project first. Check that no
pending work still needs the proposed removals.

```sh
python -B -m tools.voyage_tools declare MyMod --prune --preview
python -B -m tools.voyage_tools declare MyMod --prune
```

Review `removed` in the preview. Cleanup runs only on request and verifies
changes by compiling the saved Blueprints on a disposable copy. Ambiguous
names can leave extra declarations in place. If coverage is incomplete
(including maps, cooked parents or marked stub assets), keep the declarations.
Resolve any reported compilation errors before retrying.

Python callers use `tools.voyage_tools.declare(PROJECT, *members)` or
`declare(PROJECT, prune=True)`. Both accept `preview=True`.
`declare(PROJECT, check=True)` returns the comparison status without writing.

### Project copies and editor checks

For interactive editing, create a fresh working copy. Use the project's
own mod type and a new destination under
`Tmp/<Mod>/`. For example, to edit SmartOutlet, run this code from the repository root.

```python
from pathlib import Path
from tools.voyage_tools import LogicMod

mod = LogicMod(Path("mods/SmartOutlet/Project/Voyage.uproject"))
print(mod.copy_project(Path("Tmp/SmartOutlet/authoring/Project")))
```

Open the returned project through the [BlueprintText workflow](../../BlueprintText/docs/blueprint-workspace.md).
Review the changed assets and transfer intended edits back to the
[maintained project](../../../docs/unreal-project-rule.md).

### Editor tests

Run the project's tests in one editor session on a disposable copy.

```sh
python -B -m tools.voyage_tools.editor_tests mods/<Mod>/Project/Voyage.uproject
```

Write ordinary `unittest.TestCase` cases in `Project/Tests/test_*.py`. Follow
the [test scope rule](../../../docs/testing-rule.md#make-important-decisions-directly-testable).
Call the production Blueprint directly and label varying inputs with
`subTest`. Keep checks that need only Python, such as INI template validation,
outside the editor.

The optional [editor fixtures](../testing.py) resolve a package with
`blueprint_class(package)`. Use `EditorTestCase.spawn` for actors that need
cleanup. For Blueprint fields that aren't editable on instances, use
`set_inputs(controller, Mode=mode, Enabled=True)`. It reads back each
assignment. For floating-point fields it also accepts the exact value
rounded to single precision. Losing a nonzero input to zero still fails.
Keep configuration and expected behavior in the
[mod's tests](../../../mods/SmartOutlet/Project/Tests/test_outlet.py).

The runner writes `editor-validation.json` at the returned `reportPath`.
Success requires a zero editor exit code, `status` set to `passed` and a
nonempty `checks` list of completed test names. Skipped tests are reported
separately. An empty or entirely skipped suite fails. A failed run keeps
the project copy for inspection. Check the report for the failing case and
traceback, or `editor.log` if the editor exited before writing the report.

#### Testing INI consumers

When the project's declarations include
`VoyageEditorBlueprintFunctionLibrary.LoadFileToArray`, the test runner
uses the configured game and mappings to regenerate the other declarations
in the disposable copy. It supplies the [BPT test file reader](../../BlueprintText/tests/fixtures/IniParser/EditorSupport/Source/Voyage/VoyageEditorBlueprintFunctionLibrary.h)
there. Ordinary project copies and builds retain their generated declarations.

Use `self.write_ini("Paks/LogicMods/Example.ini", text)` in an
`EditorTestCase`. Give the path relative to the copied project's Content
directory. The helper creates a new file and removes it after the test.
Call the mod's settings loader and check the result where the mod uses it.
Choose distinct values that differ from the defaults so a missing file
or crossed bindings fail the test. See the
[container capacity test](../../../mods/ContainerLidLabel/Project/Tests/test_containers.py).

### Custom cooked edits and checks

Keep domain-specific changes and checks in the owning mod. Declare them
in the producer so reviewers can see what happens outside the project.

- For a projectless patch, `mod.transform(source, recipe=edit, to=destination)`
  reads one stock package. Omit `to` to patch it in place. The recipe takes
  a `StockAsset`, destination header path and private working directory.
  Write the header and export stream and return the complete list of expected
  export objects. Voyage Tools compares it with the packed result.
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

Select the native DataAsset class and its required fields through
[editor declarations](#editor-declarations-for-blueprint-graphs).
The generator preserves the native inheritance chain and includes
`VoyagePrimaryAsset.h` when needed. The shared base supplies `Type`,
`PrimaryAssetNameOverride`, `Name`, `Description`, `DescriptionFooter` and
`GetPrimaryAssetId()`. Edit per-instance text, including footer templates,
in the saved DataAsset. The shared mirror provides storage for the game's
fields; it does not implement the game's runtime text formatting.

Use `mod.copy_project(destination)` for interactive and BlueprintText work.
The copy operation adds the shared class and generated defaults to editor
support before compilation. The public build and editor tests use this same
path. Leave the generated files in the working copy. The mod's build script
needs no list of primary assets, scan directories or tags.

Voyage Tools reads the [primary asset profile](../../mappings/docs/mappings.md#primary-asset-profile)
for the installed Steam build. This adds no game or editor launch. Editor
support reuses the compiled module when the generated source and other build
inputs are unchanged. Projects without the include do not require this profile.

- The most specific matching native class supplies defaults. An asset may
  override them in the project. The ID uses the effective `Type` and the
  asset's object name unless `PrimaryAssetNameOverride` supplies another name.
- A valid ID also requires the matching scan base and a package under a
  configured directory or a specifically listed object. Excluded directories
  take precedence. Overlapping directories alone cannot select a type.
- If a definition is missing in game, [inspect its registry entry](../../asset_nav/examples/mods.md#asset-registrations)
  for the cooked `PrimaryAssetType`
  and `PrimaryAssetName`, then check the [plugin layout and game discovery](../../../docs/voyage-cooked-asset-toolchain-knowledge.md#additive-content-plugin-registries).
  A package can be present in the registry without a primary ID.

### Importing editable stock DataAssets

Use `mod.import_data_asset(package)` to keep an editable copy at the stock
package path. Declare changes that must survive a game update in the builder.
For example, the [StableGyro producer](../../../mods/StableGyro/build_stable_gyro.py)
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
an empty subpath. Owned objects keep their stock data.

Use `redirect_map_entry` when several consumers share an asset but only
one needs a private copy. For example, the
[forklift](../../../mods/DonkLiftKeyboardControl/build_donk_lift_keyboard_control.py)
changes its keyboard layout while retaining its stock gamepad entry.

```python
controls = mod.import_data_asset("/Game/Game/Input/Vehicle/DA_Input_Context_Forklift")
controls.redirect_map_entry("InputMappingContext", "EInputDeviceType::MouseKeyboard",
                            source="/Game/Game/Input/Vehicle/IMC_Forklift_Keyboard",
                            destination="/Game/Mods/DonkLiftKeyboardControl/IMC_Forklift_Keyboard")
```

Declare one edit per root field. The enum key must select exactly one
reference to the expected source package. The destination package must
keep the same asset name and class. Author it in the project separately.
Arbitrary nested edits and localized text replacements are unsupported.

The project must provide the referenced types and editor dependencies.
Loading unversioned stock requires native declarations compatible with the
serialized field layout. A partial mirror sufficient for authoring a new
asset may be insufficient for import. If loading or comparison fails, check
the native layout, class identities, referenced stubs and stock values.

#### Generated VoyageItem declarations

For a project with an editor `Voyage` module, the importer identifies
`VoyageItem` subclasses from the stock DataAssets. It generates
`Project/EditorSupport/Source/Voyage/VoyageItemMirrors.h` using the installed
build's reviewed mappings and the same field generator as Blueprint imports.
The item generator also supplies instanced crafting objects and constructor
defaults that the mapping cannot express. Keep the generated header with
the project. The builder declares only the imported assets and their edits.

The header records the Steam build, imports and relevant native defaults.
The producer plans item and graph declarations together before loading
the editor. A missing required header can be restored without replacing a
current, possibly edited item. Inspection, asset generation and final cook
use the planned declarations. The build verifies the cooked result before
accepting updates. Handwritten headers at managed paths block replacement.

For supported owned crafting objects the importer resolves the registered
class and the defaults on its direct Blueprint template. Keep that template
as a marked editor stub. A Blueprint can override the native default and the
item can override it again. Recheck the saved template and cooked item when
these inputs change. Unsupported ownership or template layouts require review.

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
The [chamber producer](../../../mods/BuildableLazarusRack/build_lazarus_rack.py)
uses both operations.

```python
mod.derive_static_mesh(MESH, recipe=make_chamber)
mod.require_static_mesh(MESH, min_nanite_triangles=1)
candidate = mod.build()
```

`MESH` is the target `/Game/...` package. The [recipe](../../../mods/BuildableLazarusRack/chamber_mesh.py)
receives a `MeshRecipeContext` with the installed `game`, target `package` and
temporary `work` directory. Return a `MeshSource` with a single-mesh GLB and
a mapping from material slot names to `/Game` material packages. Optional
inputs include box collisions, named sockets, a placement floor in
centimeters and Nanite position and normal precision. Set
`fallback_percent_triangles=0.25` to request a fallback with a 25% triangle
budget. The fraction must be greater than zero and at most one. This leaves
the full-detail Nanite input untrimmed.

The [geometry helpers](../mesh_geometry.py) read single-material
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

Voyage Tools checks the [ray-tracing contract](../../../docs/voyage-cooked-asset-toolchain-rule.md#shipping-nanite-staticmeshes)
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
as `override()`. Here `replace()` accepts numeric values and XYZ vectors.
The importer follows the parent chain for inherited class defaults and writes
a local change only when the effective value differs from the target.
Use `build(refresh_blueprints=True)` to allow the producer
to update missing or outdated project inputs before cooking.

```python
PROJECT = Path(__file__).parent / "Project/Voyage.uproject"

mod = PatchMod(PROJECT)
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
  [BlueprintText](../../BlueprintText/docs/blueprint-workspace.md) to edit current values.
- The API reapplies the recipe to inputs from a different Steam build.
  Review the changes and reapply any manual edits you still need.
  Replaced files are backed up under `Tmp/<Mod>/refresh-*/previous/`.

The importer marks every saved input with `VoyageTools.SteamBuildId`.
Each imported Blueprint records the direct dependencies created for it in
`VoyageTools.SourceDependencies`, including its imported parent and string
tables. This lets refresh detect missing stubs without extracting stock
packages on a warm build. Editor-only inputs also carry `BlueprintText.Role=stub`.
Keep [asset metadata](../../BlueprintText/docs/blueprint-text.md#editor-asset-tags) intact when editing.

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

The [IoStore writer](../iostore.py) passes the loose Cook manifest
to UnrealPak. For additional stock packages, the [package store adapter](../package_store.py)
uses Epic's Compact Binary API to append rows, starting with an empty list
for stock-only builds. These builds use ScriptObjects from the installed game.
Only the mod container ships. The generated global container stays in scratch.

Each staged IoStore entry requests Oodle Kraken level 7, matching the UE 5.8
distribution profile. UnrealPak keeps blocks raw when compression saves
less than 1024 bytes or 5 percent. The companion PAK, localization files
and ZIP follow their existing packaging rules. To compare two encodings,
read the decompressed bytes by chunk ID, including bulk and container headers.

Every producer compares UnrealPak's `-ListContainer` paths and chunk IDs
with the selected manifest entries and staged files, including BulkData.
UnrealPak then reads all chunks with `IoStore -ProfileReadSpeed -ReadType=Read -Validate`.
Warnings, incomplete reads and mismatched byte counts fail the build even on
exit code zero. See `unrealPak` in `container-validation.json` for the counts.
The producer also mounts the result with CUE4Parse and compares its package
paths directly with the selected packages. This comparison excludes stock
dependency mounts.
For a standalone diagnostic of a mod container run

```sh
python -B -m tools.voyage_tools verify-container Tmp/Example/build/output/Example_P.utoc
python -B -m tools.voyage_tools verify-container Tmp/Example/build/output/Example_P.utoc --expect Tmp/Example/expected.txt
python -B -m tools.voyage_tools verify-container Tmp/Example/build/output/Example_P.utoc --compare Tmp/Example/baseline/Example_P.utoc
```

The standalone command requires `prepare retoc` and the engine Oodle
decoder from UnrealBuildTool (Windows x64). It reads and verifies all
chunks and lists packages in one mount without opening the game. It has
no staged files or Cook manifest against which to check bulk membership.
Use `--compare` with a reference built from the same inputs. It requires
the same chunk IDs and decoded bytes for every chunk. Compression, block
layout, the companion PAK and loose files are outside this comparison.
Supply an independent list of mounted paths, one per line, for exact comparison.
Use `Voyage/Content/A.uasset` or `Voyage/Content/Map.umap`. A leading
`../../../` is optional. `/Game/A` denotes a .uasset. Duplicates fail.
Without a list, `packageSetMatches` is null. The JSON at `reportPath` includes
the package names. Python callers get the full result from
`verify_container(container, expected=None)` and can pass `game=Game.open()`
for the additional CUE4Parse comparison.

The check does not establish mount precedence or gameplay compatibility.
See [release installation](release-installation.md) for deployment.
