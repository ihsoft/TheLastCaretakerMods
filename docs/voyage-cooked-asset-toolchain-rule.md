# Voyage cooked-asset toolchain rules

This document owns the repository workflow for cooked-asset tools. Game and
engine contracts are in [toolchain knowledge](voyage-cooked-asset-toolchain-knowledge.md);
commands and parameters are in the guides linked from [the tool index](../tools/tool-index.md).

## Operating rule

Use the repository scripts as black boxes first. Pick the operation from the
tool-routing table, run the documented interface, and consume its diagnostics,
manifest, summary, and output. Do not spend an ordinary task re-reading the
implementation or reconstructing the dependency chain.

Investigate internals only when a tool exits non-zero, crashes or opens a crash
dialog, hangs, rejects valid-looking inputs, returns an unexpected result, or
lacks a documented operation required by the task. Diagnose from the outside
in: inputs and game identity, paths, mapping gate,
tool log/manifest, minimal reproducer, then source.

## Tool boundary

Use the repository's [public tools](../tools/tool-catalog.md) first for
inspection, mapping generation, builds and verification. We maintain the
[UAssetAPI and UAssetGUI forks](../tools/uasset.md) separately. Use them for
fork maintenance or a specific diagnostic question the repository tools
cannot answer. Keep both out of the mod build and verification pipeline.
Normal callers do not compare tool commits, sizes, or
hashes in advance; the shared [hash-usage rule](hash-usage-rule.md) applies.

For mappings, follow the [offline workflow](../tools/mappings.md). The
[live comparison rules](game-derived-data-rule.md) govern exceptional use of jmap.

If a tool fails or produces unexpected output, inspect its diagnostics before
changing the asset contract. The reviewed mapping still has its structural,
required-name, and Steam-build gates.

For optional fork diagnostics, see the
[JSON serialization boundaries](voyage-cooked-asset-toolchain-knowledge.md#json-opaque-exports-and-schemas).

## DML installation

Install each new DML mod's `.pak`, `.ucas`, and `.utoc` together directly in
`Voyage/Content/Paks/LogicMods`. Release instructions target that directory;
extract a ZIP containing root-level container files into `LogicMods`, not the
parent Paks directory. Validate first-time discovery without relying on an
existing saved registration or the `DML add <ModName>` command. The
[observed discovery contract](voyage-cooked-asset-toolchain-knowledge.md#dml-actor-identity-and-physical-installation)
explains this layout.

## Operations

For [Python producers](../tools/release-build.md#python-builds), the shared
Voyage Tools API owns game identity, reviewed mappings, extraction, cook,
container verification and candidate creation. Patch and DML candidates use
manifest schema 4. A content plugin selects schema 5. Use the
[Python setup](../tools/release-build.md#prepare-a-checkout) for dependencies.
Voyage Tools reads cooked exports in process and runs retoc through its CLI.
Use the [Python installer](../tools/release-installation.md#python-candidates)
for these patch and LogicMods candidates. Keep tool selection and local paths
inside the API.

For standalone operations and PowerShell producers use the wrappers listed
in the [tool catalog](../tools/tool-catalog.md):

- read the installation identity with `new_voyage_mappings.py --fingerprint`;
- resolve the existing reviewed mapping with `new_voyage_mappings.py --resolve`; create a
  new offline candidate with `new_voyage_mappings.py` for an unmatched Steam
  build or demonstrated mapping defect, then validate it with
  `new_voyage_mappings.py --validate <usmap>`;
- cache an asset as versioned JSON with `Get-VoyageAssetJson.ps1`;
- answer ordinary Blueprint structure questions with
  `Get-VoyageAssetSummary.ps1`, selecting only the needed focus and opening the
  full returned summary only when the compact records are insufficient;
- extract an exact loose package with `Extract-VoyagePackage.ps1`;
- inspect packages and reflection with `Inspect-VoyageAsset.ps1`;
- publish retoc, jmap and CUE4Parse through their
  [dedicated publishers](../tools/toolchain-maintenance.md#repair-a-published-binary),
  then consume the published tools under `.tools/bin/`;
- when a third-party tool requires source changes, maintain them as clear,
  human-readable commits in an owned fork. Keep the original repository as
  `upstream`, record the upstream base, and make comments and commit messages
  understandable outside this repository. Publishers consume one exact clean
  fork commit; they must not apply local source patches during publication;
- publish the tracked Inspector through `Publish-VoyageAssetInspectorBinary.ps1`;
  both inspection wrappers resolve `.tools/bin/VoyageAssetInspector.exe` with
  `Get-VoyageAssetInspectorBinary.ps1`. Runtime paths check provenance and never
  build or restore. The framework-dependent EXE requires .NET 10 and external
  reviewed mappings; source/dependency changes invalidate it, not a new query;
- run native name, address, and member-offset correlation through
  `Invoke-VoyageExecutableInspector.ps1`; it resolves the validated EXE and
  returns compact game-version evidence while retaining the detailed report.
  Publish through `Publish-VoyageExecutableInspectorBinary.ps1` only after an
  intentional committed source change. Its output does not prove reflected
  ownership, call relations, or lifecycle;
- build or prepare fork source only while deliberately changing a dependency
  checkpoint or diagnosing an unexpected publisher/tool result;
- create the common schema-4 manifest for an ordinary triplet and ZIP, or
  schema 5 when the release owns one exact content-plugin descriptor, with
  `New-VoyageReleaseManifest.ps1`; give it the exact source scope and let its
  installer validation gate publish the immutable manifest;
- validate or install an already-built standalone IoStore release through
  `Install-VoyageRelease.ps1`; retain finalized packages under the
  [release workflow](release-and-installation-rule.md#finalize-a-release-locally);
  use temporary transaction data during mutation and reinstall the
  previous ready package if a game test fails;
- install and remove unchanged runtime canaries only through their guarded
  probe scripts.

The script is the reusable method. Generated output follows the
[artifact lifecycle](artifact-lifecycle-rule.md): use ignored `Tmp/` by default
and retain only selected output with a continuing use under `artifacts/`.

## Shipping Nanite StaticMeshes

For each new or rebuilt Nanite `StaticMesh` shipped with ray-tracing support
enabled, cook for the game's hardware ray-tracing configuration. Before
installing the candidate or finalizing its release, validate the mesh from the
final candidate UTOC. Require a decoded ray-tracing proxy, a LOD at the index
the engine selects, and usable vertex buffers with vertices for that LOD.
Reuse the result for the same package. Missing or inconclusive buffer evidence
blocks acceptance. Meshes authored with ray-tracing support intentionally
disabled are outside this requirement.

See the [StaticMesh inspection guide](../tools/static-mesh-assets.md#inspect-or-validate-a-cooked-staticmesh)
for the package checks and the [cooking notes](static-mesh-cooking-knowledge.md#independent-cooked-representations)
for the engine's LOD selection.

## Validation ladder

Passing a lower level never implies a higher one:

1. relevant Steam build and asset provenance match;
2. the mapping passes header, payload, required-schema, and Steam build
   gates;
3. the reader decodes the required exports and fields. Report missing or
   opaque data explicitly. A partial read cannot establish a complete match;
4. unchanged save reopens and preserves the reviewed package semantics;
   require binary equality only when the selected save path's contract promises
   it. Otherwise compare the relevant structure and values, allowing differences
   only under an established normalization contract; see
   [roundtrip boundaries](voyage-cooked-asset-toolchain-knowledge.md#known-boundaries);
5. independent CUE4Parse inspection agrees with the intended structure;
6. retoc converts, verifies, and reports the exact semantic inventory;
7. an independent rebuild has equivalent reviewed package structure and
   Blueprint behavior, when byte equality is not expected;
8. a separately named unchanged or deliberately changed canary loads in the
   game;
9. the requested runtime behavior is tested in the real game.

Apply the checks relevant to the operation. A tool that preserves one
reviewed layout may still reject structural changes. For example,
[cooked Blueprint inheritance](../tools/release-build.md#inheriting-a-cooked-game-blueprint)
preserves the original export stream. Verify the child's parent and default
object in the packed container separately.
