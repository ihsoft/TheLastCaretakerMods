# Toolchain maintenance

## Voyage Tools setup

Use the [Python build setup](release-build.md#prepare-a-checkout) to prepare
or repair a checkout for Python producers. Run from the repository root.

```text
python -m tools.voyage_tools.prepare
python -m tools.voyage_tools.prepare retoc
python -m tools.voyage_tools.prepare cue4parse --rebuild
```

The first command selects both tools. Specify one name to limit the selection.
`--rebuild` forces compilation of the selected binaries. The equivalent Python
API is `from tools.voyage_tools import prepare_tools` followed by
`prepare_tools()` or, for example, `prepare_tools("cue4parse", rebuild=True)`.
The result reports `built` or `reused` for each tool.

- Setup reuses matching pythonnet and psutil versions or installs the
  [pinned dependencies](voyage_tools/requirements-inspection.txt) under
  `.tools/voyage-python/` for the interpreter and platform.
- [The preparer](voyage_tools/toolchain.py) checks the published retoc
  executable and managed CUE4Parse bundle under `.tools/bin/`. It runs
  retoc's version check and reads .NET assembly metadata. Reuse needs the
  .NET 10 runtime. Valid tools can be reused offline.
- A rebuild fetches pinned fork revisions into private working directories.
  It leaves development checkouts alone. Optional `cargo_home` and
  `rustup_home` entries in the root `voyage.local.toml` under `[paths]`
  override the corresponding Rust environment settings.
- If validation after publication fails, setup restores the previous binaries
  for the selection. Python packages are installed separately. On failure,
  check the reported directory under `Tmp/VoyageTools/prepare-*/`.

## Repair a published binary

The Windows PowerShell publishers below serve standalone tools and PowerShell
producers. Canonical binaries live below ignored `.tools/bin/`. If a wrapper reports
one missing or invalid, run the publisher it names. Publishers own source
identity, clean-tree, dependency, and output checks; use their compact result
and diagnostic path before inspecting a checkout under ignored `.tools/`.

| Binary or bundle | Publisher |
| --- | --- |
| `VoyageAssetInspector.exe` | `Publish-VoyageAssetInspectorBinary.ps1` |
| `VoyageExecutableInspector.exe` | `Publish-VoyageExecutableInspectorBinary.ps1` |
| `retoc.exe` | `Publish-RetocBinary.ps1` |
| `jmap_dumper.exe` | `Publish-JmapBinary.ps1` |
| `UAssetAPI/` | `Publish-UAssetApiBinary.ps1` |
| `CUE4Parse/` | `Publish-Cue4ParseBinary.ps1` |
| `UAssetGUI.exe` | `Publish-UAssetGuiBinary.ps1` |
| `VoyageStaticMeshBuilder/` | `VoyageStaticMeshBuilder/Publish-VoyageStaticMeshBuilder.ps1` |
| `VoyageStaticMeshValidator.exe` | `VoyageStaticMeshValidator/Publish.ps1` |

After validating and committing changes to VoyageAssetInspector, pass
`-Rebuild` to its publisher to replace an existing valid binary. By default
the publisher reuses that binary.

Run commands from the repository root through the
[shared PowerShell launcher](powershell-execution.md), unless the entry point
explicitly documents another host. Unreal build, generation, and cook stages
must start outside the restricted sandbox; a UBT `Trace*.uba` access denial is
a launch-permission failure. Pass `-GameRoot` when the game is installed outside
the configured default location.

## Development-only source preparation

If `.tools/CUE4Parse` is absent, restore the ignored source checkout from the
owned fork and keep the original project as `upstream`:

```powershell
git clone https://github.com/ihsoft/CUE4Parse.git .tools/CUE4Parse
git -C .tools/CUE4Parse remote add upstream https://github.com/FabianFG/CUE4Parse.git
```

Then run `Publish-Cue4ParseBinary.ps1`. If it reports a checkpoint mismatch,
fetch `origin`, check out the exact commit named by that error, and rerun the
publisher. The publisher owns the accepted commit and verifies both remotes,
the clean checkout, upstream base, and resulting bundle. Do not recreate fork
changes as local edits or publication-time patches.

`Prepare-UAssetApiVoyageUe58.ps1` copies the publisher-approved UAssetAPI
source to a new ignored directory for deliberate tool development. It is not
needed for an ordinary asset query:

```powershell
.\tools\Prepare-UAssetApiVoyageUe58.ps1 `
  -OutputRoot '.\Tmp\tools\uassetapi-development'
```

`Build-RetocUe58Compatibility.ps1` and
`Build-JmapVoyageMappingsDumper.ps1` are lower-level development builders.
Use their public publishers for a canonical binary.

When repacking raw IoStore chunks to a temporary output name, pass
`retoc pack-raw <input> <temporary.utoc> --container-name <final-stem>`.
The final stem determines the container ID stored in the TOC. Move the resulting
`.utoc` and `.ucas` together to the final stem. Without this option, the output
filename stem determines the ID.

## UAssetGUI stress inspection

Use the published `UAssetGUI.exe stress-open` only when diagnosing or
validating GUI asset parsing. Supply one exact container, a virtual prefix, a
fresh output directory, the engine profile, and a reviewed mapping:

```powershell
.\.tools\bin\UAssetGUI.exe --portable stress-open `
  '<stock-container.utoc>' '<virtual-prefix>' `
  '.\Tmp\tools\uassetgui-stress' UE5_8 '<reviewed.usmap>'
```

Inspect `summary.json` first and `results.jsonl` only for reported failures.
Use `--resume` to continue an interrupted run. Binary equality and successful
export parsing are separate results; neither proves gameplay behavior. If the
canonical executable is missing or invalid, call `Publish-UAssetGuiBinary.ps1`
and inspect its failure report before opening source.

## Mapping dumper fallback

If `New-VoyageMappings.ps1` reports a missing or invalid canonical jmap binary,
run `Publish-JmapBinary.ps1` and retry the mapping producer. The publisher owns
the source checkpoint and binary validation; the CLI version string alone does
not establish identity.

If automatic `GUObjectArray` discovery fails, use
`Find-VoyageUObjectArray.ps1`. Its address is valid only for the same game
process; retry `New-VoyageMappings.ps1` with the validated address.

When the standalone path itself is under investigation,
`tools/VoyageMappingsDumper` is an exceptional UE4SS fallback. Install it as a
temporary mod at
`<GameRoot>/Voyage/Binaries/Win64/ue4ss/Mods/VoyageMappingsDumper`, enable
`VoyageMappingsDumper : 1` in `ue4ss/Mods/mods.txt`, start the game, and
inspect the UE4SS log for `Mappings.usmap`. Keep the candidate and diagnostic
log below `Tmp/mappings/`, then disable the temporary mod. Run
`Test-VoyageMappings.ps1` before promoting any candidate to the tracked mapping
registry; a file's existence alone does not establish a valid map.

## Shared generator helpers

`UnrealEditorGeneratorCommon` contains header-only editor helpers, never
runtime payload. Keep only engine-level reflected identities and semantic graph
helpers there. Game paths, reconstructed Voyage contracts, and mod tuning stay
with their owning mod. Extend an existing semantic group before adding another;
consuming generators address semantic roles rather than raw reflected pins such
as `A`, `B`, or `bPickA`.

In C++ generator code, replace every repeated `TEXT("...")` literal with a
named constant. Also name a single-use literal when it represents a logical
contract, tuning value, asset identity, or naturally belongs to an existing
constant group. Keep reusable engine-level names in shared headers under
`tools/` and game- or mod-specific values with their owner. Keep diagnostic and
assertion format strings inline even when repeated; they are messages, not
shared identities or contracts. Helpers may store raw reflected pin names
internally, but call sites use semantic roles such as left/right operands or
select condition/true/false values.

## Maintain tool documentation

When adding or changing a reusable public tool, update its
[catalog entry](tool-catalog.md) and the relevant task guide. Document the
supported call, useful result, output lifetime, and action on failure. Keep
source identities, implementation steps, and run histories in their owning
scripts, manifests, or ignored diagnostic output.
