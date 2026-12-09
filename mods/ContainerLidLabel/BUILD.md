# ContainerLidLabel build entry points

Run commands from the repository root with the
[Python build setup](../../tools/release-build.md#python-builds). Build and test
commands enter the Unreal queue automatically. Follow the shared
[project layout rule](../../docs/unreal-project-rule.md#project-layout-and-temporary-data),
[Unreal queue guide](../../tools/unreal-coordination.md) and
[release workflow](../../tools/release-build.md).

## Build

```powershell
python -B -m mods.ContainerLidLabel.build_container_lid_label
```

[The builder](build_container_lid_label.py) prepares and cooks a copy
of [Project](Project/Voyage.uproject). It declares the DML project, the source
`Assets/ContainerLidLabel.ini` and the settings schema. The API selects release assets from the project, verifies the cooked
ModActor and validates the distributed INI against the schema.
It returns `status: built`, `archivePath`, `releaseManifestPath` and
`validationSummaryPath`.
Use the returned manifest path for installation. The
[package boundary](ARCHITECTURE.md#supported-containers-and-package-ownership)
is defined in architecture. Building does not install the candidate.

## Editor checks

```powershell
python -B -m tools.voyage_tools.editor_tests mods/ContainerLidLabel/Project/Voyage.uproject
```

[The shared test runner](../../tools/voyage_tools/editor_tests.py) runs the mod's
checks on a disposable project copy and returns `reportPath` with
`status: passed`. Use `--engine-root` to override the editor. An explicit `--output-root` must be fresh below
`Tmp/ContainerLidLabel`. Use this runner rather than launching ValidateEditor.py directly.
The suite checks discovery/filtering, capacity snapshots, presentation events,
attachment and cleanup on synthetic actors. It does not validate stock event
ordering, save serialization, visual appearance or performance in the game.
Run it when changing those behaviors. Small fixtures cover the supported types
and independent instances; increasing their population is useful only for an
explicit scale-dependent claim. Authored placement and typography belong to
visual acceptance, while attachment, live updates and cleanup are behavioral
contracts covered by the suite.

## Authoring copy

```python
from pathlib import Path
from tools.voyage_tools import DmlMod

mod = DmlMod(Path("mods/ContainerLidLabel/Project/Voyage.uproject"))
project = mod.copy_project(Path("Tmp/ContainerLidLabel/edit-label/Project"))
```

Destination must be fresh and below `Tmp/ContainerLidLabel`. Use the returned
.uproject with the shared [BPT workflow](../../tools/blueprint-workspace.md).
The copy helper is also used automatically by the build and test entry points.

## Install and upgrade

DML must already be installed. Use the shared installer for both the LogicMods
payload and user settings:

```powershell
python -B -m tools.voyage_tools.install `
  --release-manifest $releaseManifestPath `
  --allow-dirty-source
```

Set `$releaseManifestPath` to the path returned by the build.
Omit `--allow-dirty-source` for a candidate built from clean source.
The installer replaces the complete INI from the selected ZIP, together with
its containers, through the [shared installer](../../tools/release-installation.md#python-candidates).
`--validate-only` checks the candidate and destinations without installing.

## Changing settings

The normal build validates the packaged INI against the declared schema.
Runtime loader changes also need their
editor and game checks under the [settings contract](ARCHITECTURE.md#settings-ownership).
