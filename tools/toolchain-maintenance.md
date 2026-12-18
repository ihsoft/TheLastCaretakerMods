# Toolchain maintenance

## Voyage Tools setup

Use the [Python build setup](release-build.md#prepare-a-checkout) to prepare
or repair a checkout for Python producers. Run from the repository root.

```text
python -m tools.voyage_tools.prepare
python -m tools.voyage_tools.prepare retoc
python -m tools.voyage_tools.prepare cue4parse --rebuild
python -m tools.voyage_tools.prepare cue4parse --acl
```

The first command selects retoc and CUE4Parse. Specify one or more names to
select tools explicitly. The optional `model` and `material` exporters are
only prepared when requested.
`--rebuild` forces compilation of the selected binaries. The equivalent Python
API is `from tools.voyage_tools import prepare_tools` followed by
`prepare_tools()` or, for example, `prepare_tools("cue4parse", rebuild=True)`.
The result reports `built` or `reused` for each tool.

- Setup reuses matching pythonnet and psutil versions or installs the
  [pinned dependencies](voyage_tools/requirements-inspection.txt) under
  `.tools/voyage-python/` for the interpreter and platform.
- [The preparer](voyage_tools/toolchain.py) checks the published retoc
  executable, header library and CUE4Parse bundle under `.tools/bin/`. It runs
  retoc's version check, checks the library entry point and reads .NET
  assembly metadata. Reuse needs the
  .NET 10 runtime. Valid tools can be reused offline.
- A rebuild fetches pinned fork revisions into private working directories.
  It leaves development checkouts alone. Optional `cargo_home` and
  `rustup_home` entries in the root `voyage.local.toml` under `[paths]`
  override the corresponding Rust environment settings.
- `prepare retoc` builds the CLI and the [header library](voyage_tools/retoc_header/lib.rs)
  from the same retoc checkout. The preparer stages the library crate beside
  that checkout and builds it offline using the CLI's Cargo lockfile and cache.
  The pair supports [cooked parent refresh](release-build.md#inheriting-a-cooked-game-blueprint).
- If validation after publication fails, setup restores the previous binaries
  for the selection. Python packages are installed separately. On failure,
  check the reported directory under `Tmp/VoyageTools/prepare-*/`.

### Exporters and private builds

Run these from the repository root. Choose a new output directory for each
private run.

```text
python -m tools.voyage_tools.prepare model material --rebuild
python -m tools.voyage_tools.prepare retoc --sources .tools --output Tmp/VoyageTools/retoc-test
python -m tools.voyage_tools.prepare cue4parse model material --sources .tools --output Tmp/VoyageTools/reader-test
```

- Each exporter uses the installed CUE4Parse bundle and the conversion
  sources from its exact Git revision. Include `cue4parse` in the selection
  to prepare the reader first and build against it in the same transaction.
  Add `--acl` when rebuilding a reader that needs the decoder.
- `--sources .tools` selects clean local `retoc` and/or `CUE4Parse` forks.
  The preparer checks the remotes and tracked state and builds private
  checkouts of their commits. Untracked and ignored files stay out.
  If the conversion checkout and installed reader differ, select them
  together. A subsequent default setup restores pinned tools after a local
  retoc publication or a different CUE4Parse revision.
- `--output` writes the selected binaries and manifests to a fresh folder
  under `Tmp/`. It leaves the binaries under `.tools/bin/` alone. Python
  package setup remains shared. Private runs validate the staged files
  and skip the stock controls that read the installed bundle.
  Both `--sources` and `--output` force a build. The Python equivalent is
  `prepare_tools("retoc", sources=Path(".tools"), output=Path("Tmp/VoyageTools/retoc-test"))`.
- Exporter builds require the .NET 10 SDK and locked NuGet packages.
  They share [conversion settings](VoyageExporter/VoyageExporter.props)
  and include SkiaSharp for Linux. Windows builds copy the optional
  `.tools/bin/oo2core_9_win64.dll` when present. Material publication runs
  the built-in self-test. After source changes, rebuild explicitly and
  check a real [model](model-export.md) or [material](material-export.md).
  The material wrappers still require Windows PowerShell.

### Optional fork maintenance

[UAssetAPI and UAssetGUI](uasset.md) have a separate Python publisher for
fork development and diagnostics beyond the coverage of Voyage Tools.
Ordinary setup and mod builds need neither fork.

### CUE4Parse and ACL

Use `--acl` or `prepare_tools("cue4parse", acl=True)` to read ACL-compressed
animation curves on Windows x64. A first ACL build also needs Visual Studio
C++ tools and CMake on PATH or in the Visual Studio installation. Setup
fetches only the ACL and RTM submodules at the revisions in their parents
and checks that the resulting native library actually exposes ACL.

An ordinary setup reuses a valid ACL bundle. A fresh build without `--acl`
produces a managed-only reader.
Use `--rebuild --acl` to force a rebuild with the decoder. Changing the
reader revision or ACL mode requires a fresh [AssetNav catalog](asset_nav/catalog.md#replace-a-catalog).
Start a new Python process after replacing loaded assemblies.

## Reader controls

When installing a newly built CUE4Parse bundle, Python setup runs the
[stock controls](voyage_tools/check_inspection.py) in a separate process
inside the publication transaction. A failed check restores the previous
selection. Reuse skips this check. Setup reports a skip when the configured
game directory is unavailable or its Steam build differs from the sample.
Run the controls directly to investigate an update with the installed
game and its reviewed mapping.

```text
python -m tools.voyage_tools.check_inspection
```

The direct check requires the sample's Steam build. It compares ordinary
and strict Blueprint reads, verifies a plugin mount and checks that
ownerless Kismet field paths retain their names on reads and writes.
It also checks FastGeo geometry, lighting, vegetation and, when enabled,
ACL curves. A map with
unreadable scatter tiles exercises recovery by original export index. If
those exports start returning JSON, verify the decoded data before changing
the expected gaps.
Review the controls on a game update and retain a genuine failure case when
available. Keep these checks in Voyage Tools so upstream CUE4Parse remains
independent of Voyage samples.

## Repair a published binary

The publishers below serve standalone tools and PowerShell
producers. Canonical binaries live below ignored `.tools/bin/`. If a wrapper reports
one missing or invalid, run the publisher it names. Publishers own source
identity, clean-tree, dependency, and output checks; use their compact result
and diagnostic path before inspecting a checkout under ignored `.tools/`.

| Binary or bundle | Publisher |
| --- | --- |
| `VoyageAssetInspector.exe` | `Publish-VoyageAssetInspectorBinary.ps1` |
| `VoyageExecutableInspector.exe` | `Publish-VoyageExecutableInspectorBinary.ps1` |
| retoc CLI and header library | `python -m tools.voyage_tools.prepare retoc` |
| `jmap_dumper.exe` and `voyage_primary_assets.exe` | `build_jmap.py` |
| `UAssetAPI/` | `python -m tools.uasset prepare api` |
| `CUE4Parse/` | `python -m tools.voyage_tools.prepare cue4parse` |
| `VoyageModelExporter/` | `python -m tools.voyage_tools.prepare model` |
| `VoyageMaterialLibrary/` | `python -m tools.voyage_tools.prepare material` |
| `UAssetGUI.exe` | `python -m tools.uasset prepare gui` |
| `VoyageStaticMeshBuilder/` | `VoyageStaticMeshBuilder/Publish-VoyageStaticMeshBuilder.ps1` |
| `VoyageStaticMeshValidator.exe` | `VoyageStaticMeshValidator/Publish.ps1` |

After validating and committing changes to VoyageAssetInspector, pass
`-Rebuild` to its publisher to replace an existing valid binary. By default
the publisher reuses that binary.

Run commands from the repository root. Use the
[shared PowerShell launcher](powershell-execution.md) for `.ps1` entries. Unreal build, generation, and cook stages
must start outside the restricted sandbox; a UBT `Trace*.uba` access denial is
a launch-permission failure. Pass `-GameRoot` when the game is installed outside
the configured default location.

## Development-only source preparation

If `.tools/CUE4Parse` is absent, restore the ignored source checkout from the
owned fork and keep the original project as `upstream`:

```powershell
git clone https://github.com/ihsoft/CUE4Parse.git .tools/CUE4Parse
git -C .tools/CUE4Parse remote add upstream https://github.com/FabianFG/CUE4Parse.git
git -C .tools/CUE4Parse fetch upstream master
git -C .tools/CUE4Parse switch --track origin/codex/ue58-fastgeo
```

Check the desired revision against `CUE_REF` in the
[preparer](voyage_tools/toolchain.py) before publication. With `--sources`,
the preparer checks the remotes and tracked changes and records the merge base
with `upstream/master`. A shallow checkout needs enough history to resolve it.
Do not recreate fork changes as local edits or publication-time patches.

When updating the fork, check upstream's handling of UE 5.8 FastGeo bulk
strides, HLOD identifiers and shadow enums. Check that StaticMesh render data
retains the ray tracing proxy and its rendering LOD flag. Check that
`FFieldPath` preserves nonempty paths with null owners in JSON while
empty ownerless paths still serialize as null. Rebuild and test
the private StaticMesh validator and single-file AssetInspector separately
after changing the shared bundle. They carry their own copies of the reader.

For retoc development use the [private build](#exporters-and-private-builds)
and the [reader/writer controls](toolchain-validation.md#retoc-import-compatibility).

When repacking raw IoStore chunks to a temporary output name, pass
`retoc pack-raw <input> <temporary.utoc> --container-name <final-stem>`.
The final stem determines the container ID stored in the TOC. Move the resulting
`.utoc` and `.ucas` together to the final stem. Without this option, the output
filename stem determines the ID.

## Mapping dumper fallback

The [offline producer](mappings.md) runs independently of jmap. A producer
failure calls for diagnosing the failed stage. Use jmap only when an
explicitly requested live comparison is necessary under the
[stock-session rules](../docs/game-derived-data-rule.md). Python callers can
use `tools.voyage_tools.mapping_verification.capture(game, dumper, output)`
with the path to the published dumper. To rebuild the optional pair, run

```powershell
python -B tools/build_jmap.py
```

Use the `ihsoft/jmap` fork with UE 5.8 UEnum layout, PPTH, EATR and ordered
enum aliases (commit `e942e51`). The primary asset reader targets UE 5.8.
Review the soft class reference layout, enum layout and reflected settings
when changing engine versions.

Both executables resolve `GUObjectArray` with jmap. Check the pinned
patternsleuth revision and capture diagnostics if discovery fails. Build
a private pair with `python -B tools/build_jmap.py --output-root Tmp/mappings/<new-name>`.
Add `--allow-dirty` only for development builds. Publication requires clean
tracked fork sources and installs the pair together.

When the standalone path itself is under investigation,
`tools/VoyageMappingsDumper` is an exceptional UE4SS fallback. Install it as a
temporary mod at
`<GameRoot>/Voyage/Binaries/Win64/ue4ss/Mods/VoyageMappingsDumper`, enable
`VoyageMappingsDumper : 1` in `ue4ss/Mods/mods.txt`, start the game, and
inspect the UE4SS log for `Mappings.usmap`. Keep the candidate and diagnostic
log below `Tmp/mappings/`, then disable the temporary mod. Use the dump only for comparison. It does not include the
[primary asset profile](mappings.md#primary-asset-profile).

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
