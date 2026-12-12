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
After a successful build, use the owning installation entry point and request
an in-game test. Mods with a coupled INI must install its complete archived copy
through the [shared settings installation](release-installation.md#install-a-candidate-with-settings);
a container-only installation is insufficient for them.
Keep the same ZIP and manifest for release selection; no post-test rebuild is
needed for compatibility metadata. The [release rule](../docs/release-and-installation-rule.md)
owns candidate and publication status.
Each producer derives the next numbered version from its mod's `version.txt`
and writes exactly `<Mod>-V<N>.zip`. Use the `Tmp/<Mod>/` output directory to
label an experiment or attempt; do not pass a descriptive release version.
Publication-time changes to the target number follow the release rule.

The following links are a lookup for work on the named mod, not implementation
examples or shared build/installation contracts:

| Mod | Candidate producer | Mod index |
| --- | --- | --- |
| BoatHUDTotalResources | [Build-BoatHUDTotalResources.ps1](../mods/BoatHUDTotalResources/Build-BoatHUDTotalResources.ps1) | [Index](../mods/BoatHUDTotalResources/AGENTS.md) |
| ContainerLidLabel | [build_container_lid_label.py](../mods/ContainerLidLabel/build_container_lid_label.py) | [Index](../mods/ContainerLidLabel/AGENTS.md) |
| DonkLiftKeyboardControl | [Build-DonkLiftRelease.ps1](../mods/DonkLiftKeyboardControl/Build-DonkLiftRelease.ps1) | [Index](../mods/DonkLiftKeyboardControl/AGENTS.md) |
| ElectrifiedBoat | [Build-ElectrifiedBoat.ps1](../mods/ElectrifiedBoat/Build-ElectrifiedBoat.ps1) | [Index](../mods/ElectrifiedBoat/AGENTS.md) |
| MooringCable60m | [build_mooring_cable_60m.py](../mods/MooringCable60m/build_mooring_cable_60m.py) | [Index](../mods/MooringCable60m/AGENTS.md) |
| MoreMacros | [build_more_macros.py](../mods/MoreMacros/build_more_macros.py) | [Index](../mods/MoreMacros/AGENTS.md) |
| Railgun | [Build-Railgun.ps1](../mods/Railgun/Build-Railgun.ps1) | [Index](../mods/Railgun/AGENTS.md) |
| ScopeFix | [build_scope_fix.py](../mods/ScopeFix/build_scope_fix.py) | [Index](../mods/ScopeFix/AGENTS.md) |
| StableGyro | [Build-StableGyro.ps1](../mods/StableGyro/Build-StableGyro.ps1) | [Index](../mods/StableGyro/AGENTS.md) |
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

Run the module shown in the mod README from the repository root with
Python 3.11 or later. [Voyage Tools](voyage_tools/__init__.py) reads one
ignored file, `voyage.local.toml`, at the repository root. Set local paths
once per checkout. Relative paths start at that root.

```toml
[paths]
game_root = 'D:/SteamLibrary/steamapps/common/Voyage'
engine_root = 'D:/UnrealEngine/UE_5.8'
```

Only engine operations need `engine_root`. Build arguments are reserved for
choices specific to the mod.
The API allocates a fresh directory below `Tmp/<Mod>/` and records local
source changes in the manifest. Installation has its own dirty-source policy.
Use the returned `releaseManifestPath` under the run's `output/` directory
for the [Python installer](release-installation.md#python-candidates). Building never installs.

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
the new name and frees the original path for a replacement class. Ordinary
property overrides keep the original package path.

### Maintained Unreal projects

Pass the mod-owned `.uproject` explicitly, relative to the builder file.
Choose `PatchMod` for a patch, `DmlMod` for a DML entry actor, or `UPluginMod`
for a standalone content plugin. A DML mod can also declare a `ContentPlugin`
when it needs its own catalogue.

```python
mod = DmlMod(Path(__file__).parent / "Project/Voyage.uproject",
             ini="Assets/ContainerLidLabel.ini",
             ini_schema="ContainerLidLabel.settings.json")
candidate = mod.build()
```

The API copies the project, discovers the release assets under `Content/`
and cooks the selected packages at their existing virtual paths. Mark editor
stand-ins with `BlueprintText.Role=stub` so they stay out of the package.
Use `editor_assets=(path,)` for a parent Blueprint supplied by another
maintained project. Its project-relative Content path is preserved in the
working copy and excluded from the release inventory.
For DML, the API reopens `/Game/Mods/<Mod>/ModActor` and checks that its cooked
class is a concrete Actor descendant. Keep gameplay in the project and leave
only mod-specific build decisions in the producer.

A project-backed `PatchMod` can combine these authored assets with cooked
stock inputs prepared by `override()` or `relocate()`. The API keys the
prepared inputs by Steam build and edit recipe. A clean checkout rebuilds the
cache under `Project/Intermediate/`. A warm build reuses matching inputs and
verifies the packaged result. The editable assets remain under `Project/Content/`.

Pass the mod-relative source path with `ini="Assets/<Mod>.ini"`. The layout
packages those bytes as `<Mod>.ini` at the runtime destination. For a flat
file, an optional `ini_schema="<file>.json"` in `Settings/` validates the
distributed bytes. For a sectioned file, supply the same source path and omit
the flat schema. The runtime parser is a Blueprint in the project. Its caller
selects the flat or section-aware class. See the [INI parser integration guide](BlueprintText/Library/IniFileParser/integration.md).

Keep project-specific editor checks in `Project/Tests/ValidateEditor.py`. Run
them independently on a disposable copy with
`python -B -m tools.voyage_tools.editor_tests mods/<Mod>/Project/Voyage.uproject`.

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

Declare all imported packages before refreshing. The project must supply
compatible native declarations through `EditorSupport.json` and the required
engine configuration. Import currently requires Windows and UE 5.8. It supports
a default scene root with direct component children and native subobjects.
It cannot recover executable Blueprint graphs.

- On first import the API reconstructs editable assets and editor stubs in a
  disposable project. It cooks and reopens the imported overrides for comparison
  with the requested stock edits before accepting source files.
- On the same Steam build, only missing files are restored. Existing assets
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

For a current project with imported Blueprints and one serialization mode
(`tagged=False` or `True`), a single Unreal process loads the native modules,
reads the tags, selects the release packages and cooks that same copy.
If refresh is needed, the editor stops before cooking. Python verifies and
accepts the updated assets into the maintained project, then takes a fresh
copy for the build. Initial import, repair and mixed serialization can
require additional editor processes.

Use `mod.refresh_blueprints()` on its own to update sources without a release.
It returns the project-relative paths it changed, or an empty list when all
inputs are current. Calling it separately before `build()` adds an editor
pass. Plain `build()` and `verify()` reject missing or outdated imports.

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
