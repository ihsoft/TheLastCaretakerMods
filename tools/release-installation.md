# Release archives and installation

Use the owning mod's public producer for a new candidate. This guide covers an
already-built IoStore triplet. The [shared release rule](../docs/release-and-installation-rule.md)
owns version identity, candidate retention, installation, and rollback.
For Voyage Tools Python releases, follow the manifest procedure below.
For legacy candidates whose payload needs no mod-specific coupled file writes,
use the producer's release manifest directly with the shared installer. When
installation also copies a packaged INI or another coupled payload file,
use the installation entry point documented by that mod's index. It supplies the
INI archive path to the shared operation below; a container-only install does
not replace it. Exact commands and additional contracts belong to that mod.
The read-only status snapshot below is for a specific installation question or
unexpected result.

## Python candidates

For a [Voyage Tools](release-build.md#python-builds) candidate, run the shared
installer from the repository root with the producer's returned manifest path.
The running-game check uses psutil from the [Python setup](release-build.md#prepare-a-checkout).
For installation alone, `python -m pip install -r tools/requirements-processes.txt`
provides the process dependency.

```text
python -B -m tools.voyage_tools.install --release-manifest Tmp/ScopeFix/example/output/release-manifest.json
```

The manifest records each installable file's ZIP entry and game-relative destination. The
installer validates these against the supported layout and installs the complete
payload together, including any archived INI. For earlier schema 4 and 5 manifests
it identifies the layout from the ZIP inventory. The command uses
`voyage.local.toml` and accepts `--game-root`, `--validate-only` and
`--allow-dirty-source`. Validation checks the selected ZIP, manifest, Steam
build and destinations without writing to the game. Close Voyage before
installation. A failed recovery reports the transaction directory under
`Tmp/<Mod>/installations/`. Keep its backups until the failure is resolved.
Use the existing release workflow below for publication retention and legacy formats.

A catalogue can accompany a patch, an ordinary content plugin or a DML
actor. The installer preserves the patch's `_P` suffix, leaves standalone
plugin names unsuffixed and places DML containers in `LogicMods`. It installs
the catalogue descriptor under `Voyage/Mods/<Plugin>/` in the same transaction.
For a separately named DML diagnostic, the manifest records `actorName`.
When a producer offers multiple INIs, choose one variant's manifest. Installing
another variant replaces the same runtime INI.

## Read-only installation status

```sh
python -B -m tools.voyage_tools status --summary
python -B -m tools.voyage_tools status --release-manifest Tmp/ScopeFix/example/output/release-manifest.json
```

The inventory covers the installed Steam build, observed processes and top-level
Paks files. Stock classification uses filenames. Subdirectories are listed
without scanning their contents. Omit `--summary` for individual file states.
Use `--game-root` to select another installation.

- `--release-manifest` compares all validated candidate files at their actual
  destinations, including LogicMods, INIs and plugin descriptors. The installer's
  validation rules apply, including `--allow-dirty-source` for dirty candidates.
- `--install-manifest` accepts an older completed schema-1 installation record.
  Only this format uses its recorded file digests. A Steam build mismatch is
  reported separately from changes to installed files.

In Python, use `installation_status(Game.open(), summary=True)` or call
`ValidatedRelease.from_manifest(options).installation_status()` with the same
`InstallOptions` used for installation. Neither operation installs files or
requires the game to close. A successful command means the snapshot was
obtained. Check `installation.filesMatch` for the comparison result.
This inventory cannot establish runtime mount order or gameplay compatibility.

## Install a candidate with settings

For [Python candidates](#python-candidates), the DML declaration selects
the INI automatically. The following switch applies to PowerShell producers.

`Install-VoyageRelease.ps1 -SettingsArchivePath <entry>` includes one complete
INI from the selected ZIP in the same installation and recovery operation as
the container and optional content-plugin descriptor. Mod wrappers supply only
the archive entry, `-ExpectedMod <name>` and any actual mod-specific blockers.
They do not extract, merge, copy, back up or restore settings themselves.

```powershell
python -B tools/run_powershell.py tools/Install-VoyageRelease.ps1 `
  -ReleaseManifest './Tmp/Example/candidate/release-manifest.json' `
  -ExpectedMod Example -SettingsArchivePath 'Voyage/Content/Paks/Example.ini'
```

The exact entry must be unique and match the container's Paks or LogicMods
destination. Flat Paks archives use `Example.ini`; game-root archives use
`Voyage/Content/Paks/Example.ini` or
`Voyage/Content/Paks/LogicMods/Example.ini`. Legacy `LogicMods/Example.ini`
entries are also supported. The installed filename comes from that entry.
Existing settings are replaced byte for byte, including comments; installation
does not parse settings, merge values or migrate keys. Validate schema/INI edits
through the [settings preparation guide](mod-setup.md#runtime-ini-preparation).

`-ValidateOnly` checks the archive entry and destination without writing files.
`-AllowDirtySource` retains the release's existing dirty-source policy.
Success returns `status: installed`, `settingsPath`, `paksDirectory`, `fileCount`
and `installManifestPath` (null after normal temporary-recovery cleanup).
Failure uses the existing common rollback for all files and reports retained
recovery evidence when needed. `-KeepRecoveryEvidence` also retains the INI's
predecessor for the shared restore tool; no separate settings journal is needed.

## Release installation

For a triplet built without a Vortex ZIP, call the shared archive producer:

```powershell
.\tools\New-VoyageVortexArchive.ps1 `
  -Container '.\Tmp\Example\build\Example_P.utoc' `
  -Archive '.\Tmp\Example\build\Example-V1.zip'
```

Add `-AdditionalFile` for an INI or another payload file. Use
`-ContentPluginDescriptor` for a content plugin, or `-LogicMods` for a DML
actor. The producer chooses and verifies the matching ZIP layout; consult
[Vortex layouts](../docs/vortex-release-archive-knowledge.md) when choosing a
nonstandard destination or diagnosing an unexpected archive result. For a
game-root layout, every entry starts with `Voyage/`; Vortex 1.1.0 and newer
deploy those paths directly. The archive path must be new. No ZIP goes in Paks.

Create the release manifest for an already-built triplet and ZIP:

```powershell
.\tools\New-VoyageReleaseManifest.ps1 `
  -ReleaseRoot '.\Tmp\Example\V1-candidate' `
  -Mod 'Example' -Version 'V1' `
  -Container '.\Tmp\Example\V1-candidate\package\Example_P.utoc' `
  -Archive '.\Tmp\Example\V1-candidate\Example-V1.zip' `
  -SourcePath '.\mods\Example'
```

The producer writes `release-manifest.json` only after validating the archive
and payload through the shared installer's `-ValidateOnly`, and refuses to
replace an existing manifest. A calling build does not need to repeat that same
check; a separate call is useful when requesting a new read-only plan for an
existing candidate. Use
`-ContentPluginDescriptor` when that exact file is part of the release; the
producer and installer support one content-only plugin descriptor. A dirty
development candidate needs explicit `-AllowDirtySource`. For a LogicMods ZIP,
pass `-LogicMods` so manifest validation checks the correct destination.

Install the candidate produced by the public builder:

```powershell
.\tools\Install-VoyageRelease.ps1 `
  -ReleaseManifest '.\Tmp\Example\V1-candidate\release-manifest.json'
```

The installer validates the archive and destinations, checks that the game is
closed immediately before mutation, uses temporary recovery data, and reads
back installed files. Its operation-local digests exist only to protect copy,
rollback, and ownership decisions under the shared
[hash rule](../docs/hash-usage-rule.md). It selects Paks or LogicMods from the ZIP layout.
Add `-ValidateOnly` when a read-only plan is specifically
needed. If it reports `recovery-failed`, stop and preserve the reported files
under `Tmp/` for diagnosis.

For a requested release candidate, update the release number and changelog
as part of the [local handoff](../docs/release-and-installation-rule.md#finalize-a-release-locally).
Retain the validated ZIP and original manifest without writing to the game:

```powershell
.\tools\Install-VoyageRelease.ps1 `
  -ReleaseManifest '.\Tmp\Example\V1-candidate\release-manifest.json' `
  -RetainPublishedRelease
```

This requires the manifest version to equal the integer in `version.txt` and
writes `artifacts/installations/<Mod>-V<N>/`. An existing version directory is
a conflict on a new retention attempt. Despite its historical name,
`-RetainPublishedRelease` validates and copies the archive locally. Its
success message does not verify Nexus publication. Use the returned
`archivePath` for the handoff. The candidate switches remain obsolete.

For a failed gameplay test, reinstall the previous ready package. Use
`Restore-VoyageReleaseInstallation.ps1` only for an interrupted or coupled
installation whose temporary recovery files are still available:

```powershell
.\tools\Restore-VoyageReleaseInstallation.ps1 `
  -InstallManifest '<completed install-manifest.json>' `
  -ValidateOnly
```

Inspect the restore plan; remove `-ValidateOnly` only when restoration is
authorized. An unfinished transaction needs diagnosis before another mutation.
