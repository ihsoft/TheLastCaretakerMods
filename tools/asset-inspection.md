# Game asset inspection and extraction

Select the narrowest public query that answers the question. Run it before
opening implementation files or full asset JSON. `-Source Game` is the default
and uses only stock containers even when mods are installed. Pass `-GameRoot`
only when the installation is outside the configured default location.

For questions that cross packages or functions, start with the
[AssetNav query index](asset_nav/AGENTS.md). Select [saved projects](asset_nav/AGENTS.md#saved-projects)
or [cooked mod snapshots](asset_nav/AGENTS.md#cooked-mods)
explicitly to include them alongside the game. Use the focused
queries below to verify a particular export or continue without a catalog.

## Find an asset or query mappings

In package export mode, `VoyageAssetInspector` returns zero when it finds
packages and writes every requested JSON. A package load or output error
returns a nonzero status after the remaining matches have been processed.
If only Blueprint pseudocode formatting fails, the JSON remains usable and
the inspector records the formatter diagnostic in `errors.txt`.

`Inspect-VoyageAsset.ps1` supports these query shapes:

| Need | Example `-Query` |
| --- | --- |
| Find package names without parsing exports | `list:BP_Forklift` |
| Inspect one Blueprint and request pseudocode | `BP_Forklift_Possesable` |
| Find classes by direct parent in a narrow subtree | `parent:VoyageModuleResourceWidget\|Voyage/Content/UI/` |
| Find serialized references in a narrow subtree | `references:AddModuleWidget\|Voyage/Content/UI/` |
| Inspect a reflected class, property, or enum | `mappings:VoyageVehicleForkliftPawn`, `mappings-property:ThrottleInput`, `mappings-enum:EModuleResourceType` |

```powershell
.\tools\Inspect-VoyageAsset.ps1 -Query 'list:BP_Forklift'
```

Parent and reference searches load matching packages; keep their path filters
narrow. A zero-result reference search returns `no-match`, not a tool failure;
use `-RequireMatch` when absence should fail. The tool returns result and
diagnostic paths below `Tmp/inspection/` by default. Open those files only as
needed for the specific question.

For exceptional inspection of one mod's content, add `-Source Mod
-ModContainer <exact.utoc>`. This excludes unrelated installed mods and does
not populate the reusable stock cache. It does not by itself prove which
duplicate provider wins at runtime.

## Compact Blueprint structure

Use `Get-VoyageAssetSummary.ps1` for a Blueprint's class, functions, calls,
members, soft objects, or components:

```powershell
.\tools\Get-VoyageAssetSummary.ps1 `
  -Query '/Game/Blueprints/Modules/Utility/Boat/BP_Steering' `
  -Focus Calls -FunctionName GetInteractText -AsJson
```

`Overview` is the default focus. Other focuses are `Functions`, `Calls`,
`Members`, `SoftObjects`, `Components`, and explicit `All`. The compact result
and `summaryPath` are the interface; use the full summary only when the focused
result is insufficient. A cooked Blueprint summary is not proof of native
runtime dispatch or ownership.

## Complete asset JSON or package inventory

Use `Get-VoyageAssetJson.ps1` only when the complete serialized export is
needed. Consume its returned `jsonPath` instead of locating or copying files
inside the tool's cache:

```powershell
.\tools\Get-VoyageAssetJson.ps1 `
  'Voyage/Content/Blueprints/BP_VoyageCableUpdater.uasset' -AsJson
```

`-ListPackages` returns `packageListPath` without parsing every export. For
one exact mod container, add `-Source Mod -ModContainer <exact.utoc>`; mod
queries are diagnostic and uncached. The tool checks package ownership, but
the JSON result alone does not establish runtime override priority. If asset
loading or validation fails, inspect the reported failure before touching the
cache or trying a manual extraction.

## Strict Python inspection

For a known Blueprint, [reader.load()](release-build.md#read-game-and-candidate-assets)
provides the existing convenience API with the parser's normal error policy.
It can return JSON for a partially read object. Use `reader.inspect(path)`
when you need explicit gaps, original export indices, maps or plugin content.
Pass an exact path from `reader.inventory()` in the same session.

```python
from tools.voyage_tools import Game

with Game.open().open_assets() as reader:
    for path in sorted(reader.inventory()):
        if path.endswith("/BP_ModuleCable_Mooring.uasset"):
            result = reader.inspect(path)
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
[overrides on the owner](asset_nav/examples/widgets.md#check-nested-widget-overrides).
If a summary or export shows a
helper call, trace [its result and indirect writes](asset_nav/examples/values.md#blueprint-values-and-effects-across-calls).
For a callback with no Blueprint matches, check [native evidence](asset_nav/examples/native.md#when-a-blueprint-search-returns-no-bindings).
Verify the relevant export with [strict inspection](#strict-python-inspection).

## Extract an exact cooked package

Use `Extract-VoyagePackage.ps1` when another tool requires actual legacy
`.uasset/.uexp` files rather than a structural report:

```powershell
.\tools\Extract-VoyagePackage.ps1 `
  -Filter 'Vehicles/BP_Forklift_Possesable' `
  -RetocEngineVersion UE5_8 `
  -OutputRoot '.\Tmp\Example\forklift-extraction'
```

The result supplies `outputPath`, `manifestPath`, source mode, and asset count.
`-Source Game` is stock-only; `-Source Mod -ModContainer <exact.utoc>` selects
one mod plus stock dependencies for diagnosis. A successful extraction must
contain at least one asset. Use the returned manifest to check game and source
identity before reusing saved output. Do not relabel an older extraction as
current or treat parsing as a gameplay test.
