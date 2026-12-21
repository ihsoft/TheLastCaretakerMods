# Voyage cooked-asset toolchain rules

This document owns the repository workflow for cooked-asset tools. Game and
engine contracts are in [toolchain knowledge](voyage-cooked-asset-toolchain-knowledge.md);
commands and parameters are in the guides linked from [the tool index](../tools/AGENTS.md).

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

Use the repository's [public tools](../tools/docs/tool-catalog.md) first for
inspection, mapping generation, builds and verification. We maintain the
[UAssetAPI and UAssetGUI forks](../tools/uasset/docs/uasset.md) separately. Use them for
fork maintenance or a specific diagnostic question the repository tools
cannot answer. Keep both out of the mod build and verification pipeline.
Normal callers do not compare tool commits, sizes, or
hashes in advance; the shared [hash-usage rule](hash-usage-rule.md) applies.

For mappings, follow the [offline workflow](../tools/mappings/docs/mappings.md). The
[live comparison rules](game-derived-data-rule.md) govern exceptional use of
the [separately maintained jmap fork](../tools/voyage_tools/docs/toolchain-maintenance.md#jmap-fork).

If a tool fails or produces unexpected output, inspect its diagnostics before
changing the asset contract. The reviewed mapping still has its structural,
required-name, and Steam-build gates.

For optional fork diagnostics, see the
[JSON serialization boundaries](voyage-cooked-asset-toolchain-knowledge.md#json-opaque-exports-and-schemas).

## LogicMod installation

Install each LogicMod's `.pak`, `.ucas`, and `.utoc` together directly in
`Voyage/Content/Paks/LogicMods`. Release instructions target that directory;
extract a ZIP containing root-level container files into `LogicMods`, not the
parent Paks directory. Validate first-time discovery without relying on an
existing saved registration or a loader command such as `DML add <ModName>`. The
[observed discovery contract](voyage-cooked-asset-toolchain-knowledge.md#logicmod-entry-and-installation)
explains this layout.

## Operations

For [Python producers](../tools/voyage_tools/docs/release-build.md#python-builds), the shared
Voyage Tools API owns game identity, reviewed mappings, extraction, cook,
container verification and candidate creation. Patch and LogicMod candidates use
manifest schema 4. A content plugin selects schema 5. Use the
[Python setup](../tools/voyage_tools/docs/release-build.md#prepare-a-checkout) for dependencies.
Voyage Tools reads cooked exports in process, packs IoStore with UnrealPak
and uses the optional Rust library built with retoc for package extraction
and standalone container verification. It loads Oodle from the configured
engine. Prepare the library with `prepare retoc`. Use the separate
`prepare retoc-cli` for explicit fork compatibility checks.
Use the [Python installer](../tools/voyage_tools/docs/release-installation.md#python-candidates)
for these patch and LogicMods candidates. Keep tool selection and local paths
inside the API.

For standalone operations use the [tool catalog](../tools/docs/tool-catalog.md).

- read the installation identity with `python -B -m tools.mappings --fingerprint`;
- resolve the existing reviewed mapping with `python -B -m tools.mappings --resolve`; create a
  new offline candidate with `python -B -m tools.mappings` for an unmatched Steam
  build or demonstrated mapping defect, then validate it with
  `python -B -m tools.mappings --validate <usmap>`;
- use [AssetNav](../tools/asset_nav/AGENTS.md) for indexed Blueprint behavior
  and dependency questions. Use [Voyage Tools](../tools/voyage_tools/docs/asset-inspection.md)
  for live inventory, focused reads, USMAP declarations and exact package
  extraction. Request complete export JSON only when necessary. Check read
  errors and source ownership before interpreting missing fields.
- publish retoc and CUE4Parse through their
  [dedicated publishers](../tools/voyage_tools/docs/toolchain-maintenance.md#repair-a-published-binary),
  then consume the published tools under `.tools/bin/`;
- when a third-party tool requires source changes, maintain them as clear,
  human-readable commits in an owned fork. Keep the original repository as
  `upstream`, record the upstream base, and make comments and commit messages
  understandable outside this repository. Publishers consume one exact clean
  fork commit; they must not apply local source patches during publication;
- run [native inspection](../tools/native_access/docs/executable-inspection.md) against the
  installed build and keep its identity with any saved addresses. A static
  reference alone does not establish ownership or runtime dispatch.
- build or prepare fork source only while deliberately changing a dependency
  checkpoint or diagnosing an unexpected publisher/tool result;
- use the [Python producer](../tools/voyage_tools/docs/release-build.md#python-builds) with the
  exact source scope to create and validate the ZIP and manifest together.
  Use schema 4 for ordinary releases and schema 5 for releases with a
  content-plugin descriptor.
- validate or install a ready package through the
  [shared installer](../tools/voyage_tools/docs/release-installation.md#python-candidates).
  Retain finalized packages under the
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

See the [StaticMesh inspection guide](../tools/voyage_tools/docs/static-mesh-assets.md#inspect-or-validate-a-cooked-staticmesh)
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
6. UnrealPak writes the container, reports the expected chunk inventory
   and validates all reads. CUE4Parse independently reports the expected
   package inventory;
7. an independent rebuild has equivalent reviewed package structure and
   Blueprint behavior, when byte equality is not expected;
8. a separately named unchanged or deliberately changed canary loads in the
   game;
9. the requested runtime behavior is tested in the real game.

Apply the checks relevant to the operation. A tool that preserves one
reviewed layout may still reject structural changes. For example,
[cooked Blueprint inheritance](../tools/voyage_tools/docs/release-build.md#inheriting-a-cooked-game-blueprint)
preserves the original export stream. Verify the child's parent and default
object in the packed container separately.
