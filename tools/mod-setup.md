# Mod setup, shared execution and runtime settings

## New mod skeleton

Use [`New-ModSkeleton.ps1`](New-ModSkeleton.ps1) after choosing a mod directory
name and one-sentence goal. It creates only `AGENTS.md`, `ARCHITECTURE.md`,
`README.md`, `CHANGELOG.md`, and `version.txt` (`0`) under a new
`mods/<Mod>/` directory.
It does not inspect the game, select an implementation, build, install, or
overwrite an existing directory. The command emits a compact JSON result with
the new path and files. See the [new-mod workflow](../docs/new-mod-rule.md)
for when to add other files.

For an implemented mod's folders and command conventions, use the
[standard mod setup](../docs/unreal-project-rule.md#standard-mod-layout).
The skeleton generator does not scaffold a project or build/test/install scripts.

```powershell
python -B tools/run_powershell.py tools/New-ModSkeleton.ps1 `
  -Name BlueLargeContainers `
  -Summary 'Make all large containers blue.'
```

`Name` must be 1-64 ASCII letters or digits, starting with a letter; Windows
device names are excluded. `Summary` is one line of 3-240 characters.
The changelog starts with an empty `Next` section; fill it with player-facing
changes before publication and never include it in the Vortex ZIP.

## Shared mod pipeline

Use [Voyage Tools](release-build.md#maintained-unreal-projects) for the public
mod recipe, build and installation. The maintained project supplies the package
inventory. Declare stock imports and any required changes in the build script.

For authoring, use the mod's `copy_project` operation. The shared implementation
in [project.py](voyage_tools/project.py) copies maintained sources to a clean
working project under `Tmp/`. Keep generated plugins, build products and editor
state out of the maintained project. Run editor checks through
`python -B -m tools.voyage_tools.editor_tests --help`.

### Explicit source-update acceptance

Perform generation and validation on a working copy. Declare the exact assets
to refresh, including generated dependencies. The [project import
transaction](voyage_tools/project_import.py) accepts validated changes into the
maintained project. Check the resulting diff before committing. For manual
authoring, review the actual saved assets and transfer only the intended
sources. An ordinary cook never authorizes a bulk copy back.

### Asset source-build markers

Use the asset's `VoyageTools.SteamBuildId` for supported stock imports. A
missing asset or a stale marker triggers refresh. Keep the marker with the
saved asset through edits. The mod's `game-build.json` records a separate
compatibility baseline. See [game-derived data](../docs/game-derived-data-rule.md).

### Cook and container stages

[Project builds](voyage_tools/project_mod.py) prepare declared editor support,
cook the selected inventory and stage the resulting packages in a private
build run. Use `cook_selection` for tools that need an explicit selection
from a working project. Keep the same inventory through
[container packing and verification](voyage_tools/container.py).
The shared producer owns package format, game script metadata and cleanup.
See [release builds](release-build.md) for distribution and installation.

### Shared cook maintenance checks

Run the offline checks from the repository root.

```sh
python -B -m unittest tools.voyage_tools.tests.test_pipeline tools.voyage_tools.tests.test_build
```

Warn before launching headless Unreal. With the editor toolchain and the
CUE4Parse reader available, run the following fresh-copy test.

```sh
python -B -m tools.voyage_tools.prepare cue4parse
python -B tools/voyage_tools/tests/cook_acceptance.py
```

The test saves a Blueprint caller and callee, cooks from a clean copy and
reads the compiled call and default. It also checks that missing support
stops preparation before cook or staging. Use `--engine` for another editor
root and `--output` for a fresh evidence directory under `Tmp/BlueprintText/`.

## Runtime INI preparation

When changing a settings schema or its canonical INI, run
[`Validate-VoyageModSettings.ps1`](Validate-VoyageModSettings.ps1). It validates
case-sensitive keys, number/boolean/quoted-string values, schema fallbacks,
optional inclusive ranges, final storage, and duplicate-free repository INI.
It returns `status: passed`, the setting count and the two input paths, and writes
no files. Invalid input fails with the offending setting; correct the input and
rerun. For Python release builds, supplying `ini_schema` also validates the
bytes selected for packaging. See the [release build guide](release-build.md).

```powershell
python -B tools/run_powershell.py tools/Validate-VoyageModSettings.ps1 `
    -SchemaPath './mods/MyMod/Settings/MyMod.settings.json' `
    -DefaultIniPath './mods/MyMod/Assets/MyMod.ini'
```

The [BPT INI library](BlueprintText/Library/IniFileParser/integration.md) supplies the
runtime parser; the consuming graphs own getters, fallbacks and application of
values. This preparation path generates no header or graph and needs no separate
mod adapter. It writes no game files and requires no installed game or
tool-version precheck.

Tools that consume normalized setting records can import
[VoyageModSettings.psm1](BlueprintText/Library/IniFileParser/VoyageModSettings.psm1) and use
`Read-VoyageModSettingsSchema`, the same implementation as the public validator.

A minimal numeric schema entry is:

```json
{
  "schemaVersion": 2,
  "settings": [
    { "id": "Speed", "type": "number", "default": 1.0,
      "minimum": 0.0, "maximum": 10.0 }
  ]
}
```

For maintained Blueprint consumers, the schema fields mean:

| Field | Meaning |
| --- | --- |
| `id` | Setting identity; also supplies omitted `key` and `runtimeName`. If omitted, the validator derives it from `key`, then `runtimeName`. |
| `key` | Case-sensitive INI key. |
| `runtimeName` | Consumer member/value-pin name; the maintained graph must use the same binding. |
| `type` | `number`, `boolean` or `string`. |
| `default` | Required runtime fallback, expressed as a JSON value of the selected type. |
| `minimum`, `maximum` | Optional inclusive numeric bounds; the schema fallback and distributed value must satisfy them. |
| `storage` | Numeric storage, `double` by default; use `float` only for a float consumer property. |

The distributed INI owns player comments, order, formatting and shipped values.
Its values and the schema's runtime fallbacks have distinct roles.

### Existing user INI

Installation replaces the complete INI with the selected archive's file under
the [release contract](../docs/release-and-installation-rule.md#installation-and-rollback).
Keep a temporary backup for failed-install recovery; do not merge old values or
migrate keys. The [shared installer](release-installation.md#install-a-candidate-with-settings)
owns these mechanics; mod installers supply the exact INI archive entry.
Runtime read policy and schema authoring belong to the
[INI recipe](../docs/runtime-configuration-patterns-knowledge.md).
