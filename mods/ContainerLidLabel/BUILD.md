# ContainerLidLabel build entry points

Follow the [Python build setup](../../tools/voyage_tools/docs/release-build.md#python-builds)
and set `game_root` and `engine_root`. Run from the repository root. Build and test
commands enter the Unreal queue automatically. Follow the shared
[project layout rule](../../docs/unreal-project-rule.md#project-layout-and-temporary-data),
[Unreal queue guide](../../tools/coordination/docs/unreal-coordination.md) and
[release workflow](../../tools/voyage_tools/docs/release-build.md).

## Build

```text
python -B -m mods.ContainerLidLabel.build_container_lid_label
```

[The builder](build_container_lid_label.py) prepares and cooks a copy
of [Project](Project/Voyage.uproject). It declares the LogicMod project, the source
`Assets/ContainerLidLabel.ini` and the settings schema. The API selects release assets from the project, verifies the cooked
ModActor and validates the distributed INI against the schema.
It returns `status: built`, `archivePath`, `releaseManifestPath` and
`validationSummaryPath`.
Use the returned manifest path for installation. The
[package boundary](ARCHITECTURE.md#supported-containers-and-package-ownership)
is defined in architecture. Building does not install the candidate.

## Editor checks

```text
python -B -m tools.voyage_tools.editor_tests mods/ContainerLidLabel/Project/Voyage.uproject
```

The [editor tests](Project/Tests/test_containers.py) check that Small matches
only its own class. They call `InitializeSettings` with distinct capacities
in a temporary INI and check the selected weight for each box size. Use the
[shared runner](../../tools/voyage_tools/docs/release-build.md#editor-tests) for a disposable
copy and the test report.

For gameplay acceptance, check a fresh and a restored container. Rename
each and change both icons. On Small, verify that the right icon updates
independently. Open and close the lid, check the capacity and meter, then
remove the container and check for leftover displays.

## Authoring copy

```python
from pathlib import Path
from tools.voyage_tools import LogicMod

mod = LogicMod(Path("mods/ContainerLidLabel/Project/Voyage.uproject"))
project = mod.copy_project(Path("Tmp/ContainerLidLabel/edit-label/Project"))
```

Destination must be fresh and below `Tmp/ContainerLidLabel`. Use the returned
.uproject with the shared [BPT workflow](../../tools/BlueprintText/docs/blueprint-workspace.md).
The copy helper is also used automatically by the build and test entry points.

## Install and upgrade

A compatible LogicMods loader is required at runtime. Replace the example
path with the `releaseManifestPath` returned by the build.

```text
python -B -m tools.voyage_tools.install --release-manifest Tmp/ContainerLidLabel/example/output/release-manifest.json --allow-dirty-source
```

Omit `--allow-dirty-source` for a candidate built from clean source.
The installer replaces the complete INI from the selected ZIP, together with
its containers, through the [shared installer](../../tools/voyage_tools/docs/release-installation.md#python-candidates).
`--validate-only` checks the candidate and destinations without installing.

## Changing settings

The normal build validates the packaged INI against the declared schema.
Check runtime loading and the resulting capacities in game under the
[settings contract](ARCHITECTURE.md#settings-ownership).
