# Mapping resolution and generation

## `Get-VoyageMappings.ps1`

Voyage Tools builds resolve reviewed mappings directly in Python. To resolve
the mapping from the command line, run

```powershell
python -B tools/run_powershell.py tools/Get-VoyageMappings.ps1
```

It reads the installed Steam build ID, searches only the reviewed tracked
registry under `mappings/Voyage/`, runs `Test-VoyageMappings.ps1`, and returns
the exact mapping and manifest paths plus their structural validation result. Consumers such as
`Get-VoyageAssetJson.ps1` and non-list `Inspect-VoyageAsset.ps1` call it
automatically when no explicit mapping is supplied. A new agent should neither
walk mapping directories nor inspect generation scripts on this successful
path.

If no reviewed entry matches, the resolver exits non-zero and explicitly says
not to regenerate automatically. Confirm the Steam build ID, check the
installation for active mods, then arrange a clean launch with the user.

## `New-VoyageMappings.ps1`

Use this workflow after a confirmed game update or when repairing a demonstrated
mapping defect on the same build. If only the profile is missing, use the
[profile-only command](#primary-asset-profile) instead.

```powershell
python -B tools/run_powershell.py tools/New-VoyageMappings.ps1
```

Run this command outside the restricted sandbox from its first invocation.
The sandbox does not expose the running Voyage process to this tool: an
in-sandbox attempt reports that Voyage is not running even when it is open.
Check the process from the same outside-sandbox context used for generation.

Follow the [stock-session check](../docs/game-derived-data-rule.md) before
starting Voyage. Inspect files at their deployed locations, including manually
installed packages, and reach the main menu with mods inactive. An already
running session of unknown provenance requires a clean restart. At capture time
the generator checks the Paks tree, mod descriptors under `Voyage/Mods` and
known native loader filenames in `Voyage/Binaries/Win64`. It reports detected
paths and stops before attaching to Voyage. The operator still verifies how
the current process was launched and checks any other installed loader.
Exactly one running shipping process is a precondition.
The script never starts or stops the game. For a new build it captures both
`Mappings.usmap` and the [primary asset profile](#primary-asset-profile) in
the same session. Review the candidate under `Tmp/mappings/` before registration.
If either reader is missing, use the [jmap publisher](toolchain-maintenance.md#mapping-dumper-fallback)
and retry.

Use `-InstallForUAssetGUI` to copy the validated result to
`%LOCALAPPDATA%\UAssetGUI\Mappings\Voyage-<build>.usmap`. Partial runs and logs
stay in `Tmp/` while needed for diagnosis.

If the dumper fails after loading a save, return to the main menu and retry
once before investigating its implementation. Retain the failure log while
diagnosing it.

If the standalone mapping producer itself fails, use the
[toolchain-maintenance guide](toolchain-maintenance.md#mapping-dumper-fallback)
for dumper repair and the exceptional UE4SS fallback.

For a standalone check of an old saved input, use
`Get-VoyageBuildFingerprint.ps1` and compare its Steam build ID to the input's
recorded build. Do not add this call before a producer or resolver that already
identifies the game during its run.

## Primary asset profile

The reviewed manifest's `primaryAssets` section supplies the
[Voyage editor class](release-build.md#voyage-primary-assets). The USMAP
describes reflected fields and inheritance. The profile adds Asset Manager
scan rules, exclusions, redirects and native class default values for
`Type` and `PrimaryAssetNameOverride`. A scan label can differ from the
class default. Redirects describe existing references and do not assign new IDs.

Capture uses the Windows mapping tools with Voyage running at the stock main
menu. For a missing profile, first obtain the reviewed manifest for the exact
Steam build if available. If the registry already has a valid USMAP for that
build but needs a profile, follow the same [stock-session procedure](#new-voyagemappingsps1)
and run

```powershell
python -B tools/run_powershell.py tools/New-VoyageMappings.ps1 -PrimaryAssetsOnly
```

This mode requires an existing reviewed mapping and cannot install a USMAP
for UAssetGUI. Review the returned `candidateDirectory` and use the registration
command below. Keep the raw `primary-assets.json`, fingerprint and logs in
`Tmp/`. After the game exits, restore any temporarily isolated files.

## Read the installed game's display version

`python -B tools/get_voyage_game_version.py` prints JSON with `gameVersion`,
`steamBuildId` and `gameVersionBasis`. Pass `--game-root` for an alternate
installation. The game can be closed. The reader needs the Python packages
`pefile` and `capstone` (also supported from `.tools/energy-inspection-python/`).

In Steam build `27024100`, the main-menu Blueprint's `BuildNumberText`
contains the designer placeholder `Release 1.0`. The shipping executable
contains the UTF-16 format string `Early Access - {0}.{1}.{2}.{3}`. The
reader follows references to this string and reads the four numeric arguments
in display order. An unrecognized formatter requires fresh evidence.

## `register_voyage_mappings.py`

Pass the generation directory. Registration checks the capture's Steam build
and engine version against the candidate, verifies the native class set and
shared base fields against the USMAP, and stores the normalized profile.
If those checks fail, review the capture and the editor contract before
publishing. Do not fill missing defaults from another build.

```powershell
python -B tools/register_voyage_mappings.py --candidate-directory $candidateDirectory
```

For `-PrimaryAssetsOnly`, registration updates only `primaryAssets` in the
matching manifest. It leaves an identical profile untouched and preserves the
USMAP and its version metadata. Omit both game version arguments.

For a new mapping, the tool reads the installed executable at the recorded
game root and checks the Steam build ID before using the detected version.
It derives the directory from the candidate's Steam build ID and engine
version, names the file `Voyage-<gameVersion>.usmap`, and writes the same name
to `mappingFile`. It validates the copy before publishing the directory and
refuses to replace an existing entry.

For a full candidate with a matching profile from a historical build or an
unsupported executable layout, supply both
`--game-version` and `--game-version-basis` with independent evidence for
that exact build, such as its main-menu display or its crash context's `Build` field.
