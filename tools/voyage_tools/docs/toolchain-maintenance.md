# Toolchain maintenance

## Voyage Tools setup

Use the [Python build setup](release-build.md#prepare-a-checkout) to prepare
or repair a checkout for Python producers. Run from the repository root.

```text
python -m tools.voyage_tools.prepare
python -m tools.voyage_tools.prepare retoc
python -m tools.voyage_tools.prepare retoc-cli
python -m tools.voyage_tools.prepare cue4parse --rebuild
python -m tools.voyage_tools.prepare cue4parse --acl
```

### Python dependencies

Run `python -m tools.voyage_tools.prepare python` from the repository root
to install both groups without a game, UE or native build tools. Use the
same interpreter for setup and execution. The preparer checks local pins
and installs binary wheels under `.tools/voyage-python/<group>/<ABI-platform>/`.
Repeat after switching interpreter or updating requirements. Matching groups
are reused offline. The command leaves global packages alone.

- Native setup installs the [inspection packages](../requirements-inspection.txt)
  (pythonnet, pefile and capstone) together with [psutil](../../runtime/requirements.txt).
  The initial wheel installation needs only Python with pip.
- [images](../requirements-images.txt) supplies NumPy and Pillow
  for GLB tools, BlueprintText model previews and Nexus gallery comparison.
  Viewer setup prepares this group automatically.

### Native tools and viewer

Install UE 5.8 and set `paths.engine_root` before native setup. The retoc
selection also requires UnrealBuildTool's Windows x64 `oo2core.dll`.
The first command selects CUE4Parse. Use `prepare retoc` for stock extraction,
cooked parent refresh and standalone container diagnostics. Use
`prepare cue4parse retoc` to prepare both. Only fork compatibility tests
and direct executable diagnostics need `prepare retoc-cli`.
Model and material export use the shared reader and
the shared image libraries.
`python -m tools.voyage_tools.prepare viewer` installs the
pinned Three.js modules and their license in `.tools/bin/viewer/` for
all interpreters. It requires network access on first
setup. Viewer-only setup skips the native build tools and game configuration.
`--rebuild` forces compilation of the selected binaries. The equivalent Python
API is `from tools.voyage_tools import prepare_tools` followed by
`prepare_tools()` or, for example, `prepare_tools("cue4parse", rebuild=True)`.
The result reports `built` or `reused` for each tool.

- [The preparer](../toolchain.py) checks the selected tools under
  `.tools/bin/`. For `retoc` it checks library entry points for header
  operations, verification and extraction. For `retoc-cli` it checks the
  executable's version.
  For CUE4Parse it reads .NET assembly metadata. Reusing CUE4Parse needs the
  .NET 10 runtime. Valid tools can be reused offline.
- A rebuild fetches pinned fork revisions into private working directories.
  It leaves development checkouts alone. Optional `cargo_home` and
  `rustup_home` entries in the root `voyage.local.toml` under `[paths]`
  override the corresponding Rust environment settings.
- `prepare retoc` publishes the [Rust library](../retoc_header/lib.rs)
  and `voyage_header.manifest.json`. Run it once after upgrading from the
  combined manifest. The preparer stages the library beside the pinned fork,
  copies its Cargo lockfile, fetches dependencies for the host from the library
  crate, then builds with `--frozen`. The library supports
  [cooked parent refresh](release-build.md#inheriting-a-cooked-game-blueprint).
  For extraction and standalone verification the library uses the repository's
  [read-only loader](../retoc_header/oodle_loader/lib.rs) with the
  absolute UnrealBuildTool Oodle path. This dependency selection applies
  only to the library. The external CLI retains its own loader for
  [compatibility checks](toolchain-validation.md#retoc-import-compatibility).
- `prepare retoc-cli` builds the fork's executable with `--locked` and
  publishes it with `retoc.manifest.json`. Request `prepare retoc retoc-cli`
  to share one checkout when rebuilding both. Each selection can be reused,
  repaired or replaced independently. Unselected files stay in place.
- If validation after publication fails, setup restores the previous binaries
  for the selection. Python packages are installed separately. On failure,
  check the reported directory under `Tmp/VoyageTools/prepare-*/`. Each
  external build or probe has its own `result.json`, `stdout.log` and
  `stderr.log`. An initial reuse check and the subsequent validation of a
  rebuilt tool keep separate logs.

### Exporters and private builds

Run these from the repository root. Choose a new output directory for each
private run.

```text
python -m tools.voyage_tools.prepare cue4parse viewer
python -m tools.voyage_tools.prepare retoc-cli --sources .tools --output Tmp/VoyageTools/retoc-test
python -m tools.voyage_tools.prepare cue4parse --sources .tools --output Tmp/VoyageTools/reader-test
```

- The reader bundle includes CUE4Parse-Conversion from the same commit,
  SharpGLTF and the platform SkiaSharp library. Add `--acl` for ACL decoding.
- `--sources .tools` selects clean local `retoc` and/or `CUE4Parse` forks.
  The preparer checks the remotes and tracked state and builds private
  checkouts of their commits. Untracked and ignored files stay out.
  To restore pinned tools after a local publication, run setup again for
  the same selection without `--sources`.
- `--output` writes the selected binaries and manifests to a fresh folder
  under `Tmp/`. It leaves the binaries under `.tools/bin/` alone. Python
  package setup remains shared. Private runs validate the staged files
  and skip the stock controls that read the installed bundle.
  Both `--sources` and `--output` force a build. The Python equivalent is
  `prepare_tools("retoc-cli", sources=Path(".tools"), output=Path("Tmp/VoyageTools/retoc-test"))`.
- Pass `--preview-bundle Tmp/VoyageTools/reader-test/CUE4Parse` to a
  [model](model-export.md) or [material](material-export.md) export to test
  a private reader in a fresh Python process.

### Optional fork maintenance

[UAssetAPI and UAssetGUI](../../uasset/docs/uasset.md) have a separate Python publisher for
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
reader revision or ACL mode requires a fresh [AssetNav catalog](../../asset_nav/catalog.md#replace-a-catalog).
Start a new Python process after replacing loaded assemblies.

## Reader controls

When installing a newly built CUE4Parse bundle, Python setup runs the
[stock controls](../check_inspection.py) in a separate process
inside the publication transaction. A failed check restores the previous
selection. Reuse skips this check. Setup reports a skip when the configured
game directory is unavailable or its Steam build has no reviewed sample.
Run the controls directly to investigate an update with the installed
game and its reviewed mapping.

```text
python -m tools.voyage_tools.check_inspection
```

The direct check requires a reviewed Steam build. It compares ordinary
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

Canonical binaries live below ignored `.tools/bin/`. If a wrapper reports
one missing or invalid, run the publisher it names. Publishers own source
identity, clean-tree, dependency, and output checks; use their compact result
and diagnostic path before inspecting a checkout under ignored `.tools/`.

| Binary or bundle | Publisher |
| --- | --- |
| Rust reader and header codec | `python -m tools.voyage_tools.prepare retoc` |
| retoc executable for fork checks | `python -m tools.voyage_tools.prepare retoc-cli` |
| `UAssetAPI/` | `python -m tools.uasset prepare api` |
| `CUE4Parse/` | `python -m tools.voyage_tools.prepare cue4parse` |
| `UAssetGUI.exe` | `python -m tools.uasset prepare gui` |

[Asset inspection](asset-inspection.md) and [StaticMesh checks](static-mesh-assets.md)
share CUE4Parse. [Executable inspection](../../native_access/docs/executable-inspection.md) uses the
Python mapping reader. Run publishers from the repository root.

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
[preparer](../toolchain.py) before publication. With `--sources`,
the preparer checks the remotes and tracked changes and records the merge base
with `upstream/master`. A shallow checkout needs enough history to resolve it.
Do not recreate fork changes as local edits or publication-time patches.

When updating the fork, check upstream's handling of UE 5.8 FastGeo bulk
strides, HLOD identifiers and shadow enums. Check that StaticMesh render data
retains the ray tracing proxy and its rendering LOD flag. Check that
`FFieldPath` preserves nonempty paths with null owners in JSON while
empty ownerless paths still serialize as null. After changing the reader,
exercise the [mesh inspector](static-mesh-assets.md#inspect-or-validate-a-cooked-staticmesh).
Exercise both model and material exports against the same installed bundle.

For retoc development use the [private build](#exporters-and-private-builds)
and the [reader/writer controls](toolchain-validation.md#retoc-import-compatibility).

When repacking raw IoStore chunks to a temporary output name, pass
`retoc pack-raw <input> <temporary.utoc> --container-name <final-stem>`.
The final stem determines the container ID stored in the TOC. Move the resulting
`.utoc` and `.ucas` together to the final stem. Without this option, the output
filename stem determines the ID.

## jmap fork

Maintain [ihsoft/jmap](https://github.com/ihsoft/jmap) in its own checkout
with [trumank/jmap](https://github.com/trumank/jmap) as upstream. Check the
UE 5.8 UEnum layout, ordered aliases, PPTH, EATR and nullable Blueprint
metadata when reviewing upstream changes. The local reference is `e942e51`.

From the fork root (usually `.tools/jmap`), build and check the CLI with Cargo.

```powershell
cargo build --release --locked -p jmap_dumper --bin jmap_dumper
./target/release/jmap_dumper.exe --version
```

Keep binaries in the fork's target directory. Voyage Tools has no jmap
publication or Python adapter. Use the [offline producer](../../mappings/docs/mappings.md) for
Voyage mappings and primary asset profiles. If a specific mapping question
requires an explicitly requested live comparison, use the fork directly
under the [stock-session rules](../../../docs/game-derived-data-rule.md).

## C++ generator conventions

In C++ generator code, replace every repeated `TEXT("...")` literal with a
named constant. Also name a single-use literal when it represents a logical
contract, tuning value, asset identity, or naturally belongs to an existing
constant group. Keep constants with the tool or mod that owns them. Keep diagnostic and
assertion format strings inline even when repeated; they are messages, not
shared identities or contracts. Helpers may store raw reflected pin names
internally, but call sites use semantic roles such as left/right operands or
select condition/true/false values.

## Maintain tool documentation

When adding or changing a reusable public tool, update its
[catalog entry](../../docs/tool-catalog.md) and the relevant task guide. Document the
supported call, useful result, output lifetime, and action on failure. Keep
source identities, implementation steps, and run histories in their owning
scripts, manifests, or ignored diagnostic output.
