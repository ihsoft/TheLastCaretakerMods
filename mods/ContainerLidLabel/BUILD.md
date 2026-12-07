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
of [Project](Project/Voyage.uproject). The [definition](definition.py) declares
two owned helpers and the settings schema. The DML API includes ModActor and
the flat INI parser automatically.
It returns `status: built`, `archivePath`, `releaseManifestPath` and
`validationSummaryPath`.
Use the returned manifest path for installation. The
[package boundary](ARCHITECTURE.md#supported-containers-and-package-ownership)
is defined in architecture. Building does not install the candidate.

## Editor checks

```powershell
python -B -m mods.ContainerLidLabel.test_container_lid_label
```

[The test runner](test_container_lid_label.py) prepares its own project
copy through the shared test runner and returns `reportPath` with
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

```powershell
python -B -m mods.ContainerLidLabel.copy_container_lid_label --destination Tmp/ContainerLidLabel/edit-label/Project
```

Destination must be fresh and below `Tmp/ContainerLidLabel`. Use the returned
.uproject with the shared [BPT workflow](../../tools/blueprint-workspace.md).
The copy helper is also used automatically by the build and test entry points.

## Install and upgrade

DML must already be installed. Use the owning installer for both the LogicMods
payload and user settings:

```powershell
python -B -m mods.ContainerLidLabel.install_container_lid_label `
  --release-manifest $releaseManifestPath `
  --allow-dirty-source
```

Set `$releaseManifestPath` to the path returned by the build.
Omit `--allow-dirty-source` for a candidate built from clean source.
The installer replaces the complete INI from the selected ZIP, together with
its containers, through the [shared installation operation](../../tools/release-installation.md#install-a-candidate-with-settings).
`--validate-only` checks the candidate and destinations without installing.

## Changing settings

After changing the schema or canonical INI, run the shared validator once:

```powershell
python -B -m mods.ContainerLidLabel.validate_settings
```

Ordinary builds copy the INI unchanged. Runtime loader changes also need their
editor and game checks under the [settings contract](ARCHITECTURE.md#settings-ownership).
