# Mod setup, shared execution and runtime settings

## New mod skeleton

Use [the Python skeleton generator](../voyage_tools/skeleton.py) after choosing a mod directory
name and one-sentence goal. It creates only `AGENTS.md`, `ARCHITECTURE.md`,
`README.md`, `CHANGELOG.md`, and `version.txt` (`0`) under a new
`mods/<Mod>/` directory.
It does not inspect the game, select an implementation, build, install, or
overwrite an existing directory. The command emits a compact JSON result with
the new path and files. See the [new-mod workflow](../../docs/new-mod-rule.md)
for when to add other files.

For an implemented mod's folders and command conventions, use the
[standard mod setup](../../docs/unreal-project-rule.md#standard-mod-layout).
The skeleton generator does not scaffold a project or build/test/install scripts.

```powershell
python -B -m tools.voyage_tools new-mod BlueLargeContainers `
  --summary 'Make all large containers blue.'
```

The mod name must be 1-64 ASCII letters or digits, starting with a letter; Windows
device names are excluded. `--summary` is one line of 3-240 characters.
The changelog starts with an empty `Next` section; fill it with player-facing
changes before publication and never include it in the Vortex ZIP.

Use `create_mod(name, summary)` from `tools.voyage_tools` for programmatic creation.

## Shared mod pipeline

Use [Voyage Tools](../voyage_tools/docs/release-build.md#maintained-unreal-projects) for the public
mod recipe, build and installation. The maintained project supplies the package
inventory. Declare stock imports and any required changes in the build script.

For authoring, use the mod's `copy_project` operation. The shared implementation
in [project.py](../voyage_tools/project.py) copies maintained sources to a clean
working project under `Tmp/`. Keep generated plugins, build products and editor
state out of the maintained project. Run editor checks through
`python -B -m tools.voyage_tools.editor_tests --help`.

### Explicit source-update acceptance

Perform generation and validation on a working copy. Declare the exact assets
to refresh, including generated dependencies. The [project import
transaction](../voyage_tools/project_import.py) accepts validated changes into the
maintained project. Check the resulting diff before committing. For manual
authoring, review the actual saved assets and transfer only the intended
sources. An ordinary cook never authorizes a bulk copy back.

### Asset source-build markers

Use the asset's `VoyageTools.SteamBuildId` for supported stock imports. A
missing asset or a stale marker triggers refresh. Keep the marker with the
saved asset through edits. The mod's `game-build.json` records a separate
compatibility baseline. See [game-derived data](../../docs/game-derived-data-rule.md).

### Cook and container stages

[Project builds](../voyage_tools/project_mod.py) prepare declared editor support,
cook the selected inventory and stage the resulting packages in a private
build run. Use `cook_selection` for tools that need an explicit selection
from a working project. Keep the same inventory through
[container packing and verification](../voyage_tools/container.py).
The shared producer owns package format, game script metadata and cleanup.
See [release builds](../voyage_tools/docs/release-build.md) for distribution and installation.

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
[the settings validator](../voyage_tools/settings.py). It validates
case-sensitive keys, number/boolean/quoted-string values, schema fallbacks,
optional inclusive ranges, final storage, and duplicate-free repository INI.
It returns `status: passed`, the setting count and the two input paths, and writes
no files. Invalid input fails with the offending setting; correct the input and
rerun. For Python release builds, supplying `ini_schema` also validates the
bytes selected for packaging. See the [release build guide](../voyage_tools/docs/release-build.md).

```powershell
python -B -m tools.voyage_tools validate-settings `
    --schema './mods/MyMod/Settings/MyMod.settings.json' `
    --ini './mods/MyMod/Assets/MyMod.ini'
```

The [BPT INI library](../BlueprintText/Library/IniFileParser/integration.md) supplies the
runtime parser; the consuming graphs own getters, fallbacks and application of
values. This preparation path generates no header or graph and needs no separate
mod adapter. It writes no game files and requires no installed game or
tool-version precheck.

Use the same API for validation and for reading typed settings.

```python
from pathlib import Path
from tools.voyage_tools import read_settings

mod = Path("mods/ContainerLidLabel")
entries = read_settings(mod / "Settings/ContainerLidLabel.settings.json",
                        mod / "Assets/ContainerLidLabel.ini")
for entry in entries:
    print(entry.key, entry.default, entry.value)
```

Each `Setting` separates the schema fallback (`default`), decoded shipped value
(`value`) and INI token (`raw`). `validate_settings(schema, ini)` returns the
compact CLI report. Both accept `content=` for the exact bytes selected for
packaging. Groups in the schema share the flat key space. Each named section
has its own key space, identified by `Setting.section` (empty for global keys).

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
| `default` | Runtime fallback of the selected type. Required for global settings. Omit in a section when a missing field invalidates the profile. |
| `minimum`, `maximum` | Optional inclusive numeric bounds; the schema fallback and distributed value must satisfy them. |
| `storage` | Numeric storage, `double` by default. Use `float` for a float property and `int32` for an integer getter. |

The distributed INI owns player comments, order, formatting and shipped values.
Its values and the schema's runtime fallbacks have distinct roles.

### Sectioned INI

Use the same `ini_schema` and `validate-settings` command. See
[SmartOutlet](../../mods/SmartOutlet/Settings/SmartOutlet.settings.json) for
input and output profiles with opposite threshold order.

- Put global keys in the root `settings` array. Omit it for a sections-only file.
- Each entry in `sections` describes a family of profiles with a common
  `settings` array and one or more `rules`. The shipped file must contain at
  least one section per family. Each header must fully match exactly one
  rule's case-sensitive regular expression in `pattern`.
- Use `"lessThan": ["Low", "High"]` on a rule or at the root to require
  two numeric INI keys in that scope to satisfy `Low < High`. The comparison
  uses the decoded values after storage conversion.
- All declared keys must appear exactly once per applicable section.
  The repository validator rejects duplicate headers, unknown keys and
  unknown profiles. The Blueprint parser owns recovery from user edits.
  A pattern checks the name format only. It cannot verify a game class exists.

### Existing user INI

Installation replaces the complete INI with the selected archive's file under
the [release contract](../../docs/release-and-installation-rule.md#installation-and-rollback).
Keep a temporary backup for failed-install recovery; do not merge old values or
migrate keys. The [shared installer](../voyage_tools/docs/release-installation.md#install-a-candidate-with-settings)
owns these mechanics and selects the archived INI from the release layout.
Runtime read policy and schema authoring belong to the
[INI recipe](../../docs/runtime-configuration-patterns-knowledge.md).
