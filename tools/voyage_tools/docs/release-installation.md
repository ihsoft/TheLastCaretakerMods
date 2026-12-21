# Release archives and installation

Use the owning mod's public producer for a new candidate. This guide covers an
already-built IoStore triplet. The [shared release rule](../../../docs/release-and-installation-rule.md)
owns version identity, local release retention, installation, and rollback.
Use the mod's [public producer](release-build.md#python-builds) to create
the Vortex ZIP and its original release manifest together. Voyage Tools selects
the layout from the mod declaration, checks the archive against the staged
files and publishes the manifest only after validation.

## Python candidates

For a [Voyage Tools](release-build.md#python-builds) candidate, run the shared
installer from the repository root with the producer's returned manifest path.
The running-game check uses psutil from the [Python setup](release-build.md#prepare-a-checkout).
For installation alone, `python -m pip install -r tools/runtime/requirements.txt`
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
See [recovery](#interrupted-installations) for an interrupted write.

A catalogue can accompany a patch, an ordinary content plugin or a LogicMod.
The installer preserves the patch's `_P` suffix, leaves standalone plugin
names unsuffixed and places LogicMod containers in `LogicMods`. It installs
the catalogue descriptor under `Voyage/Mods/<Plugin>/` in the same transaction.
For a separately named LogicMod diagnostic, the manifest records `actorName`.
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

Use the same [installer command](#python-candidates). The layout selects
the archived INI and its exact destination. The complete INI participates in
the same backup, replacement and readback as the container and any plugin
descriptor. Keep any personal settings you need separately.

## Release installation

To install a candidate or reinstall a previous ready package after a gameplay
test, pass its original manifest to the [installer](#python-candidates). A successful installation
discards the previous files.

For a [local handoff](../../../docs/release-and-installation-rule.md#finalize-a-release-locally)
finalize the number in `version.txt` and the matching changelog first. Then run

```sh
python -B -m tools.voyage_tools retain Tmp/Example/build/output/release-manifest.json
```

`retain_release(manifest)` checks the candidate using its recorded Steam build.
It requires neither a local game nor an installation. For a selected dirty
candidate use `--allow-dirty-source` explicitly. The first handoff requires
the finalized version number. The operation stages the exact ZIP and manifest,
reads them back and publishes the pair under
`artifacts/installations/<Mod>-V<N>/`. A repeat returns `reused` only for an
identical pair. A conflicting or incomplete directory stops the operation.
Retention leaves source files, the game and Nexus untouched.

The installer and retention support release schemas 4 and 5. Keep historical
artifacts intact. Older manifest formats require separate investigation before
reuse. A completed legacy installation record remains available for
[read-only comparison](#read-only-installation-status).

## Interrupted installations

The installer backs up existing files under `Tmp/<Mod>/installations/` before
the first replacement. It checks for a closed game again before writing and
reads back the entire payload. On failure it attempts immediate rollback.
If the process died or rollback could not finish, keep the reported directory.
A pending transaction blocks another installation of this mod to the same game.

```sh
python -B -m tools.voyage_tools recover "Tmp/Example/installations/V2-<id>/pending-install.json"
```

Replace the sample path with the actual pending record. By default
`recover_installation(transaction)` previews the files to restore or remove.
Close the game and repeat with `--apply` to perform the rollback. Use the same
`--game-root` override as the installation if needed.

Recovery reconstructs destinations from the supported layout and checks the
game location, Steam build, backups and current files before writing. The
temporary [digests](../../../docs/hash-usage-rule.md) distinguish interrupted writes
from unrelated changes even if the candidate is gone. Files already restored
are skipped. If another tool or a user changed a target, resolve the conflict
before retrying. Older records named `install-transaction.json` cannot be
used as pending work. A successful operation retires the record and removes its
backups. Never use recovery for a completed installation.
