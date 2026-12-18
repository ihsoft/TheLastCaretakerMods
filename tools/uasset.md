# UAssetAPI and UAssetGUI maintenance

We maintain both forks. Start with [AssetNav](asset_nav/AGENTS.md) and
[Voyage Tools](asset-inspection.md) for asset questions and the
[Python producer](release-build.md) for builds. Use the forks for their own
development or to investigate a specific question those tools cannot answer.
Mod builds, cooked verification and mapping generation work independently of
these publications.

## Prepare the forks

From the repository root, select the product you need. Python 3.11 or later,
pip, Git and the .NET 10 SDK are required for a fresh publication. The library
is portable. The WinForms application and its diagnostics require Windows x64
with the .NET 10 Desktop runtime.

```text
python -B -m tools.uasset prepare api
python -B -m tools.uasset prepare gui
python -B -m tools.uasset prepare both
```

The default selection is `api`. Outputs are `.tools/bin/UAssetAPI/` and
`.tools/bin/UAssetGUI.exe` with their publication manifests. The GUI embeds
the API revision referenced by its Git submodule. Building just the GUI
needs the API source and leaves the standalone library alone.

The [publisher](uasset/prepare.py) fetches pinned commits in private checkouts
and builds tracked snapshots. It checks fork URLs, revisions, the GUI's API
reference, assembly metadata and output inventories as applicable. Publications
without matching source metadata are rebuilt. Close programs using a target
before replacing it. A failed post-install check restores the whole selection.
Inspect the reported work directory under `Tmp/VoyageTools/` on failure.

For fork development, test a candidate under `Tmp/` before publishing.
`--sources .tools` selects clean local checkouts named `UAssetAPI` and, for
the GUI, `UAssetGUI`. Omit it to fetch the same revisions. `--rebuild` forces
a build even when the published selection is current. The source command
exports the API project, notices and compatibility manifest to a fresh folder.

```text
python -B -m tools.uasset prepare both --sources .tools --rebuild --output Tmp/tools/uasset-candidate
python -B -m tools.uasset source Tmp/tools/uasset-development --sources .tools
python -B -m unittest discover -s tools/uasset/tests -t .
```

When advancing a fork, follow the [fork rules](../docs/voyage-cooked-asset-toolchain-rule.md#tool-boundary).
Record the reviewed revision and upstream base in the publisher. Advance
the GUI's API gitlink together with the API pin. Run the relevant checks
below against the candidate and then prepare the canonical selection.

## Diagnostics

For a standalone Python diagnostic, load the published assembly with
`from tools.uasset import load_uasset_api` and `load_uasset_api()` in a
fresh process. Pass a candidate's `UAssetAPI` directory to test that bundle.
Check `Usmap.FailedExtensions` before relying on package or attribute lookups.
If the list contains `PPTH` or `EATR`, verify the publication revision and
check the source data with the [Python mapping reader](mappings.md).

For interactive GUI use, the following Windows command validates a USMAP
against its adjacent mapping manifest and installs it in
`%LOCALAPPDATA%\UAssetGUI\Mappings\Voyage-<build>.usmap`. A different previous
copy is backed up alongside it. Portable checks take the mapping directly.

```text
python -B -m tools.uasset install-mapping <mapping.usmap>
```

### JSON round trip

Use an asset that parses completely with its matching mapping and engine
version. The default is 5.8. Use `--engine 5.7` for a matching older input.
Omit `--gui` for the published executable.

```text
python -B -m tools.uasset roundtrip <asset.uasset> <mapping.usmap> --gui Tmp/tools/uasset-candidate/UAssetGUI.exe
```

The test reopens both unchanged JSON and JSON containing an obsolete engine
hint. It checks for raw exports, leaked engine hints, version changes and
changes to the separate export payload. The header can differ. Inspect
`byteIdentical` in the returned report under `Tmp/tests/` for full byte
identity. Only for `BP_FabricationPlacementComponent`, add `--can-place` to
test a true assignment in `GenerateAndSetLocation`. These checks cover
serialization. Gameplay changes still need [runtime validation](../docs/game-experiment-rule.md).

### Stress inspection

Supply an exact container, a virtual prefix, a fresh output directory,
the engine profile and a reviewed mapping.

```text
.tools/bin/UAssetGUI.exe --portable stress-open <stock-container.utoc> <virtual-prefix> Tmp/tools/uassetgui-stress UE5_8 <mapping.usmap>
```

Inspect `summary.json` first and `results.jsonl` for individual failures.
Use `--resume` to continue an interrupted run. Check binary equality and
export parsing separately.
