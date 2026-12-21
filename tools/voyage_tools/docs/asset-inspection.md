# Game asset inspection and extraction

Run `python -m tools.voyage_tools` from the repository root with the
[prepared dependencies](release-build.md#prepare-a-checkout). The commands
identify the installed Steam build through the shared game configuration.
They read files without launching the game.

Use [AssetNav](../../asset_nav/AGENTS.md) for relationships across packages,
inherited values, candidate overrides and comparisons. Its saved projects and
mod snapshots are explicit selections. For a fresh check, an unindexed mod,
or a missing catalog, open the package directly as shown here.

## Read PAK files

Use `paks` for individual files such as INIs, localization resources and
asset registries. This reads PAK indexes through CUE4Parse without USMAP
or an IoStore mount. For cooked Unreal packages use [asset queries](#find-an-asset-or-query-mappings).
The separate [pak command](../../AssetPackaging/docs/pak-files.md) creates an archive.

```text
python -B -m tools.voyage_tools paks find Game.locres --limit 5 --save
python -B -m tools.voyage_tools paks read Voyage/Config/DefaultGame.ini
python -B -m tools.voyage_tools paks extract Voyage/Content/Localization/Game/ru/Game.locres --output Tmp/inspection/ru-Game.locres
python -B -m tools.voyage_tools paks find AssetRegistry.bin --container Tmp/example/Example.pak
```

By default the reader selects installed stock chunks, including optional
chunks. Pass `--container` to select exactly one PAK, including a mod.
`find` searches a case-insensitive path fragment, or lists everything
when omitted. The default display limit is 25. `--save` writes the complete
selection under `Tmp/inspection` and returns `inventoryPath`.

```python
from tools.voyage_tools import Game

with Game.open().open_paks() as pak:
    for entry in pak.find("Game.locres"):
        print(entry.container, entry.path, entry.size)
    config = pak.read_text("Voyage/Config/DefaultGame.ini")
    resource = pak.read_bytes("Voyage/Content/Localization/Game/ru/Game.locres")
```

For a standalone PAK, use the same reader without a game installation.
`open_pak` never loads stock keys. For protected stock archives use
`Game.open().open_paks()` with the installation configured.

```python
from pathlib import Path
from tools.voyage_tools import open_pak

with open_pak(Path("Tmp/example/Example.pak")) as pak:
    print(pak.mount_point)
    for entry in pak.inventory():
        print(entry.path, entry.size)
```

- `mount_point` requires a single archive. It gives the directory prefix
  already included in each index path, such as `Voyage/Mods/Example/`.
  A root mount has an empty prefix. The [packaging report](../../AssetPackaging/docs/pak-files.md)
  includes Unreal's leading `../../../`.
- `inventory()` and `find(text="")` return sorted lists of immutable
  `PakEntry` records with the archive path, full mounted path and uncompressed
  byte size. An empty archive or search result is valid.
- Pass the exact case-sensitive path from the index to `stat(path)`,
  `read_bytes(path)`, `read_text(path)` or `extract(path, destination)`.
  `stat` returns one entry. A missing file raises `FileNotFoundError`.
  If several archives contain the same path, the reader raises `ValueError`
  listing the candidates. Reopen with `open_paks(container=entry.container)`
  to choose one. The reader assigns no load priority.
- Text decoding honors UTF-8, UTF-16 and UTF-32 BOMs and otherwise requires
  strict UTF-8. Use `read_bytes` or `extract` for binary formats. Extraction
  creates a new file at the supplied destination and refuses to overwrite.
- Each selected archive is mounted once per session. Entries and returned
  data remain usable after exit. Further reader operations raise `RuntimeError`.

For protected stock files the reader uses the local `Latest` folder by
default. Choose one folder by name with `key_folder="Beta"` or
`--key-folder Beta`. The reader distinguishes missing, malformed and
rejected keys from other archive failures. It never tries another folder
or supplies a stock key to a mod. Let the tool access the directory directly.
Never pass key material in commands or include it in reports or artifacts.

## Find an asset or query mappings

```text
python -m tools.voyage_tools find BP_ModuleCable_Mooring
python -m tools.voyage_tools find --container Tmp/example/Example_P.utoc
python -m tools.voyage_tools schema --field MaxLengthBase
python -m tools.voyage_tools schema ModulesConnectCable
python -m tools.voyage_tools schema EVoyageInventoryType
```

`find` matches a case-insensitive path fragment in the selected inventory.
An empty fragment selects everything. It reads no exports. A count of zero
is a valid result. Use an exact returned path for `inspect` or `extract`.
Both also accept extensionless Unreal names such as `/Game/Folder/Name`.
For a nonstandard plugin mount, use the exact inventory path including
the extension. Ambiguous asset and map names require the extension.

By default only stock packages can match. Add `--container <exact.utoc>`
to select one mod. Its inventory determines ownership even when the same
path occurs in stock. Stock packages can supply dependencies during
inspection and extraction. Unrelated installed mods remain excluded.
This selection does not establish runtime priority.

For cooked geometry, use [`mesh`](static-mesh-assets.md#inspect-or-validate-a-cooked-staticmesh)
with the same container selection. It reads bulk data and checks the selected
ray-tracing buffers for Nanite meshes with ray tracing enabled.

`schema` reads the reviewed USMAP directly, without mounting the game.
It returns local declarations for an exact short name, including duplicate
definitions and ordered enum aliases. Use `--field NAME` to find owners
or to narrow one type. For an inherited field use AssetNav `fields` or
`Game.open().reflection.find_property(type_name, field_name)` in Python.

## Compact Blueprint structure

```text
python -m tools.voyage_tools inspect /Game/Blueprints/Cables/BP_ModuleCable_Mooring --field MaxLengthBase
python -m tools.voyage_tools inspect /Game/Blueprints/Equipment/ToolAbilities/BP_ToolAbility_Maintenance_Dismantle --function CanInteractWith
```

The default view lists exports by original ordinal. Use `--view functions`,
`--view components`, `--view references` or `--view logic`. The latter two
use AssetNav's cross-package reference and Kismet decoders directly.
`--function NAME` narrows calls, field accesses and bindings to one readable
function. Missing bytecode is reported as unavailable. Use the catalog for
[call paths and event entries](../../asset_nav/AGENTS.md#blueprint-behavior).
Use `--field NAME` for a single serialized property across readable exports.
`result.overrides(name)` provides the same operation in Python, preserving
explicit null and zero values. For an individual object's serialized values
pass `--export ORDINAL`.
A missing override alone says nothing about the inherited value.

## Complete asset JSON or package inventory

`find` and `inspect` show up to 25 rows by default. Change the display
limit with `--limit N`. Use `--save` for a complete inventory selection
(`inventoryPath`) or all readable exports and diagnostics (`jsonPath`).
The `exports` object uses original zero-based indices as JSON keys.
`--pseudo` saves the inspection too and returns a path per generated class.
A formatter error is reported separately as `pseudoError`. Keep the valid
JSON and inspect its bytecode. The CLI prints diagnostics and exits with
status 1 on a partial or failed read.

Saved files live under fresh `Tmp/inspection/` directories and include source
identity. Keep the enclosing inspection with its pseudocode. Check the Steam
build before reusing output. Mod results remain diagnostic. The retired
stock JSON and summary cache is left untouched. Neither command reads it.

## Strict Python inspection

For a known Blueprint, [reader.load()](release-build.md#read-game-and-candidate-assets)
provides the existing convenience API with the parser's normal error policy.
It can return JSON for a partially read object. Use `reader.inspect(path)`
when you need explicit gaps, original export indices, maps or plugin content.
Pass an exact inventory path or an Unreal package name.

```python
from tools.voyage_tools import Game

with Game.open().open_assets() as reader:
    result = reader.inspect("/Game/Blueprints/Cables/BP_ModuleCable_Mooring")
    print(result.name, result.status, result.declared_exports)
    for ordinal, obj in result.exports.items():
        print(ordinal, obj.get("Type"))
    for issue in result.issues:
        print(issue.ordinal, issue.error, issue.detail)
```

The Python result remains usable after the session closes. `name` is the
virtual package name from the header. `exports` maps original zero-based
indices to JSON objects. Keep those keys when following references. A null
issue ordinal means a package-level failure. Header failure can leave both
`name` and `declared_exports` unknown. `json_bytes` counts the successful
UTF-8 JSON arrays, including individual arrays during recovery.

| Status | Meaning |
| --- | --- |
| `ok` | All declared objects serialized without a reported error. |
| `empty` | The header declares zero exports and the empty array was read. |
| `partial` | Some objects are available and at least one issue was recorded. |
| `failed` | No usable objects were recovered after an error. |

The reader enables strict object errors while loading and serializing,
retries failed enumeration by original slot and restores the prior policy.
It serializes access to that process-wide setting across Voyage readers.
Missing or ambiguous inventory paths and closed sessions raise exceptions.
Keep diagnostics with results. A missing property or reference may reflect
incomplete parsing even when serialization succeeded.

### Read a cooked font face

Once you have the exact `FontFace` package and zero-based export index,
call `reader.font_bytes(package, export=ordinal)` inside the same asset
session. It returns detached TTF or OTF bytes. The caller selects the face
from a composite font and checks its subface index.

The reader uses inline data or the face's cooked `.ufont` beside the package.
It checks the owning container, loose stock files under `Voyage/Content`
for game sessions, and the matching PAK. It ignores import paths such as
`SourceFilename`. A missing or inaccessible source, a wrong export or an
unsupported font format raises `ValueError`.

The [PAK reader](#read-pak-files) opens only the PAK beside the owning
container. Calls in one asset session reuse that mount for the same archive
and key folder. Pass `key_folder="Beta"` to `font_bytes` to select another
folder for this call. The installed Steam build still determines containers
and mappings. The returned bytes exclude the cooked length and any geometry.

## Read a loose cooked package

Use `read_cooked()` to check a UE 5.8 Blueprint or DataAsset before packaging.
It uses the [prepared CUE4Parse library](release-build.md#prepare-a-checkout)
in the Python process. Pass a cooked `.uasset` or `.umap` header with its
same-stem `.uexp` beside it. The reader takes the virtual package name from
the header. It opens neither the installed game nor neighbouring packages.

```python
from pathlib import Path
from tools.voyage_tools import read_cooked

package = read_cooked(Path("cooked/Example/Content/BP_Example.uasset"))
probe = package.export("Probe")
print(package.name, package.reference(probe.outer))
print(probe.data["ScriptBytecode"])
```

Tagged properties need no mappings, including in packages with an unversioned
header. For unversioned **properties**, pass `mapping=path_to_matching_usmap`.
The caller selects the USMAP for the source build.

The detached result keeps `names`, `imports` and `exports` in package order.
`export(name)` requires a unique name. Each export has the CUE4Parse object
in `data`, including serialized overrides in `Properties` when present.
`reference(index)` follows an `outer` or `template` through the package tables.
Unreal uses positive one-based export indices, negative one-based import
indices and zero for null. The returned tuple runs from the outermost name to
the selected object. A local CUE4Parse JSON `ObjectPath` suffix instead refers
to a zero-based export ordinal.

Missing pairs, editor packages, out-of-range export data, reported object
errors and unterminated Kismet scripts fail the read. This check covers the
split pair. Use the mounted reader for game dependencies, external bulk data
and final IoStore verification.

## AssetNav

If a nested widget differs from its class default, check
[overrides on the owner](../../asset_nav/examples/widgets.md#check-nested-widget-overrides).
If a summary or export shows a
helper call, trace [its result and indirect writes](../../asset_nav/examples/values.md#blueprint-values-and-effects-across-calls).
For a callback with no Blueprint matches, check [native evidence](../../asset_nav/examples/native.md#when-a-blueprint-search-returns-no-bindings).
Verify the relevant export with [strict inspection](#strict-python-inspection).

## Extract an exact cooked package

```text
python -m tools.voyage_tools extract /Game/Blueprints/Cables/BP_ModuleCable_Mooring
python -m tools.voyage_tools extract /Game/Blueprints/Cables/BP_ModuleCable_Mooring --container Tmp/example/MooringCable60m_P.utoc
```

Use this when another tool needs the loose header and export stream.
Run `python -m tools.voyage_tools.prepare retoc` to install or update
the in-process Rust reader. It uses Oodle from the configured engine.
The result includes the header and extraction manifest paths. Use the
manifest to check the Steam build, source and ordered dependency mounts.
Files are temporary.

The selected inventory must own the exact mounted path. For a mod, the
reader places the mod after global ScriptObjects and before stock dependencies.
Keep optional containers mounted even if imports resolve without them.
The reader checks the header, export stream, ScriptObjects and any ordinary,
optional or memory-mapped bulk. Conversion messages at Info or above fail
the batch before files are written because unresolved imports can otherwise
produce a different header. Investigate the reported package and mounts.

From Python use `reader.extract(package, fresh_directory)` to get the header
path. A `Game.open().open_assets(catalog_only=True)` session supports
`find`, `resolve`, `inventory` and `extract` without a mapping or deserializing
exports. Use a normal session for `inspect`, `load` and `pseudocode`.
For a stock Blueprint with unversioned properties, the matching USMAP
alone may be insufficient for a [loose read](#read-a-loose-cooked-package).
The mooring cable is one example. Keep a loose-read failure visible and
verify using the [mounted reader](#strict-python-inspection) with its stock
dependencies. To test a conversion, read back the actual repacked container
and compare its numbered exports to the selected source. Successful extraction
alone does not establish readability or gameplay.
