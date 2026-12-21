# Mapping resolution and generation

In a script, use one game instance and import the operations directly.

```python
from tools import mappings
from tools.voyage_tools import Game

game = Game.open()
entry = mappings.resolve(game)
```

`mappings.fingerprint(game)` identifies the installation.
`mappings.installed_version()` reads its version.
`mappings.capture(game, output)` creates a candidate in a fresh work area.
After review, [registration](#registration) uses `mappings.register(candidate_dir)`.

## Resolve reviewed mappings

Voyage Tools builds resolve reviewed mappings directly in Python. To resolve
the mapping from the command line, run

```text
python -B -m tools.mappings --resolve
```

It reads the installed Steam build ID, searches only the reviewed tracked
registry under `mappings/Voyage/`, checks the header, length and required names, and returns
the exact mapping and manifest paths, file size and engine versions.
Use the returned path directly. Asset inspection resolves the reviewed
mapping automatically when needed.

If no reviewed entry matches, the resolver exits non-zero without generating a
replacement. Confirm the Steam build ID before producing a new candidate.

## Capture mappings

Run once after a confirmed update or to repair a demonstrated defect.

```text
python -B -m tools.mappings
```

This command uses the installed Steam build on disk. It requires neither a
running game nor an older USMAP. Installed mod folders can stay in place.
Select the installation through `voyage.local.toml` or `--game-root`. Use
`--output-root` for another candidate parent. Python callers use
`mapping_capture.capture(game, output)` directly. Full capture and
`--primary-assets-only` need access to the [packaged Game.ini layers](#primary-asset-profile).

Prerequisites are the [inspection packages](../../voyage_tools/docs/toolchain-maintenance.md#python-dependencies),
.NET 10 and
the [published CUE4Parse reader](../../voyage_tools/docs/toolchain-maintenance.md). Use
`python -m tools.voyage_tools.prepare` for the managed inspection environment.
The generator reads the shipping EXE, stock Windows chunk containers and
matching Steam installation metadata. It never attaches to a process.
When a stock package imports `/Script/FunctionalTesting.EComparisonMethod`
and the EXE omits its declaration, full generation also requires `engine_root`
in `voyage.local.toml` pointing to UE 5.8 with engine sources. This applies to
Steam build 27464364. The generator verifies `Engine/Build/Build.version`,
reads the plain uint8 declaration in `FunctionalTest.h` and derives the MAX
entry. A changed declaration format stops generation for review.

1. Parse UE 5.8 registration tables, class dependencies, enum entries and
   struct capabilities. Emit a private native USMAP in temporary storage.
2. Mount the selected stock IoStore containers with that seed. Inspect
   every package export table, loading generated classes (including RigVM
   and Optimus generator classes), script structs and user-defined enums
   through CUE4Parse in the same Python process. Preserve sorted inventory
   paths and export table order within each package.
3. Emit an uncompressed v4 USMAP with PPTH and EATR. Reopen it and compare
   the ordered declarations, types, slots, attributes and enum aliases.
   Check the reopened definitions against the stock headers by package,
   name and kind. Validate the [primary asset profile](#primary-asset-profile)
   and [native constructor defaults](#native-constructor-defaults), then
   recheck the build before writing the candidate manifest.

Review `coverage` and `attributeLimitations` in the manifest under
`Tmp/mappings/`. The check does not run constructors to test zero initialization.
An unset `STRUCT_ZeroConstructor` or `CPF_ZeroConstructor` can be inconclusive.
These bits do not determine serialization slots or asset dependencies.
Runtime-only transient types have no stock declaration. Short-name lookups
can conflate duplicate declarations. Use `Mappings.schemas` and
`Mappings.enum_definitions` with package and name to distinguish them.
Keep same-named definitions in their original order. For duplicate enum
errors or missing PPTH and EATR in UAssetAPI or UAssetGUI, check
[reader compatibility](../../uasset/docs/uasset.md#voyage-release-compatibility) before
regenerating the mapping.

`coverage.headers` counts object exports, their distinct classes, cooked
declarations, Blueprint DataAsset classes and native type imports. The audit
identifies declarations through native metaclass ancestry independently of
the extraction filter. Missing declarations or object classes block generation.
Imports alone can refer to editor modules absent from the shipping game.
Compare `coverage.headers.mappedNativeImports` with `nativeImports` and review
`missingNativeImports` for these gaps. Check `coverage.unresolvedEnumReferences`
for enum fields lacking a definition. `coverage.nativeEnums` counts EXE
definitions. `coverage.engineEnums` records any supplementary header, engine
version and changelist.

The producer leaves the registry and GUI profile untouched. For optional
[UAssetGUI diagnostics](../../uasset/docs/uasset.md#diagnostics), install a validated mapping
separately. On a changed layout, investigate the
reported stage before registration. Check missing cooked definitions against
the package headers and the coverage report.

The [jmap fork](../../voyage_tools/docs/toolchain-maintenance.md#jmap-fork) is maintained separately.
Use its CLI only for an explicitly requested live comparison when offline
inspection leaves a specific mapping question unresolved. Follow the
[live comparison rules](../../../docs/game-derived-data-rule.md). A class absent
from a main-menu snapshot may load with a save. Compare the relevant
declaration by package and name. Total counts alone cannot establish accuracy.

For a saved candidate, `python -B -m tools.mappings --validate <usmap>`
checks the header, length and required names against the adjacent manifest.
Use `--manifest <path>` and `--expected-build <id>` for explicit inputs.
Registration additionally parses the schema and validates the profile.
`Mappings.schemas` and `Mappings.enum_definitions` retain package paths, flags,
duplicate short names and ordered enum aliases. The legacy dictionaries
remain available for short-name and single-value lookups.

For a standalone check of an old saved input, use
`python -B -m tools.mappings --fingerprint` and compare its Steam build ID to the input's
recorded build. Do not add this call before a producer or resolver that already
identifies the game during its run.

## Primary asset profile

The reviewed manifest's `primaryAssets` section supplies the
[Voyage editor class](../../voyage_tools/docs/release-build.md#voyage-primary-assets). The USMAP
describes reflected fields and inheritance. The profile adds Asset Manager
scan rules, exclusions, redirects and native class default values for
`Type` and `PrimaryAssetNameOverride`. A scan label can differ from the
class default. Redirects describe existing references and do not assign new IDs.

The generator reads Game.ini through one stock [PAK reader](../../voyage_tools/docs/asset-inspection.md#read-pak-files)
session. Protected files require a local key in the selected folder. The
default is `Latest`. To select another folder, pass `--key-folder Beta` or
`mapping_capture.capture(game, output, key_folder="Beta")`. The reader
never tries a second folder. Mapping resolution, validation, fingerprinting
and `--native-defaults-only` do not need PAK access.

The generator merges the layers in Unreal order, including Windows and
Steam overrides. It requires `Engine/Config/BaseGame.ini` and
`Voyage/Config/DefaultGame.ini`. Missing optional layers are skipped.
An ambiguous path or unreadable layer stops capture. Native class initializers
in the shipping EXE supply `Type` and `PrimaryAssetNameOverride`, including
inherited values. Unrecognized rules or initializer layouts require review.
To refresh just the profile for an existing reviewed mapping, run

```text
python -B -m tools.mappings --primary-assets-only
```

This mode requires an existing reviewed mapping. Review the returned
`candidateDirectory` and use the registration
command below. Keep the raw `primary-assets.json` and fingerprint in
`Tmp/`.

## Native constructor defaults

A full offline capture supplies `nativeDefaults` for selected fields used by
[editor declarations](../../voyage_tools/docs/release-build.md#editor-declarations-for-blueprint-graphs)
and [imported items](../../voyage_tools/docs/release-build.md#generated-voyageitem-declarations).
Unreal can omit a saved value equal to its editor default. An incorrect
default can therefore change the value the game loads. Review the effective
native, Blueprint template and instance values when checking a cooked override.

To refresh these values alone for an existing reviewed USMAP, run

```sh
python -B -m tools.mappings --native-defaults-only
```

Review the returned candidate and register it as described below. The
offline reader handles selected constant assignments in the Win64 game.
It cannot infer arbitrary runtime initialization. If an assignment, owner
or inherited value is ambiguous, inspect the new registration and constructor
before updating the reader. Keep the current entry until the result is verified.

## Read the installed game's display version

`python -B -m tools.mappings version` prints JSON with `gameVersion`,
`steamBuildId` and `gameVersionBasis`. Pass `--game-root` for an alternate
installation. The game can be closed. The reader needs the Python packages
`pefile` and `capstone` from the [inspection group](../../voyage_tools/docs/toolchain-maintenance.md#python-dependencies).

In Steam build `27024100`, the main-menu Blueprint's `BuildNumberText`
contains the designer placeholder `Release 1.0`. The shipping executable
contains the UTF-16 format string `Early Access - {0}.{1}.{2}.{3}`. The
reader follows references to this string and reads the four numeric arguments
in display order. An unrecognized formatter requires fresh evidence.

## Registration

Replace `<directory>` with the generator's `candidateDirectory` path.
Registration checks the capture's Steam build
and engine version against the candidate, verifies the native class set and
shared base fields against the USMAP, and stores the normalized profile.
If those checks fail, review the capture and the editor contract before
publishing. Do not fill missing defaults from another build.

```text
python -B -m tools.mappings register --candidate-directory "<directory>"
```

A profile-only registration updates `primaryAssets` for `--primary-assets-only`
or `nativeDefaults` for `--native-defaults-only` in the matching manifest.
It preserves the USMAP, version metadata and other profile. Omit both game
version arguments.

Follow the [Update label convention](../../../docs/game-update-versions-knowledge.md) when publishing.
For a new mapping, the tool reads the installed executable at the recorded
game root and checks the Steam build ID before using the detected version.
It derives the directory from the candidate's Steam build ID and engine
version, names the file `Voyage-<gameVersion>.usmap`, and writes the same name
to `mappingFile`. It validates the copy before publishing the directory and
refuses to replace an existing entry by default.

For a reviewed correction to the same build, first check that the tracked
entry is clean. Review the coverage, attribute limitations and primary asset
profile against the existing entry. Then run

```text
python -B -m tools.mappings register --candidate-directory "<directory>" --replace-existing
python -B -m tools.mappings --resolve
```

Replacement requires a full candidate with matching Steam build, engine
version, game version and USMAP filename. It updates the USMAP and manifest
together with the normalized profile. Commit the pair in one registry change.

For a full candidate with a matching profile from a historical build or an
unsupported executable layout, supply both
`--game-version` and `--game-version-basis` with independent evidence for
that exact build, such as its main-menu display or its crash context's `Build` field.
