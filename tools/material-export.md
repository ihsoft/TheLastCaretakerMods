# Voyage material export

Run `python -m tools.voyage_tools materials` from the repository root with the
[published material exporter](toolchain-maintenance.md#exporters-and-private-builds).
The output name selects the operation. PNG and both archives also need Blender
5 or later. Set `blender` under `[paths]` in `voyage.local.toml` to its executable.

| Destination | Result |
| --- | --- |
| `.glb` | Assignable material samples on synthetic panels |
| `.png` | Contact sheet with isolated Blender renders |
| `<MaterialName>.materialpack.zip` | One material with a sphere preview, PBR maps and reconstruction metadata |
| `<BundleName>.materialbundle.zip` | Compact comparison set with deduplicated PBR images |

Choose `--material-mode` explicitly. Ask which representation is wanted if the
request leaves it open. `PbrApproximation` transfers supported active PBR
bindings. `BakeReconstructed` applies known recipes to cooked parameters.
Neither recovers or runs the original Unreal shader graph.

Supply 1–128 unique virtual package paths or `--file` with a UTF-8 JSON array
of paths. Omit object suffixes and extensions. Bundle entries need unique
short names. The bundle name may contain ASCII letters, digits, dots,
underscores and hyphens.

```text
python -m tools.voyage_tools materials /Game/AssetSets/Sockets/MI_Socket_NoEmis --material-mode PbrApproximation --output Tmp/material-export/socket.glb
python -m tools.voyage_tools materials --file tools/VoyageMaterialLibrary/socket-materials.example.json --material-mode BakeReconstructed --output Tmp/material-export/sockets.png
python -m tools.voyage_tools materials /Game/AssetSets/Sockets/MI_Socket_NoEmis --material-mode BakeReconstructed --profile Reconstructable --output Tmp/material-export/MI_Socket_NoEmis.materialpack.zip
python -m tools.voyage_tools materials --file tools/VoyageMaterialLibrary/socket-materials.example.json --material-mode PbrApproximation --output Tmp/material-export/sockets.materialbundle.zip
```

To inspect exported panels from several angles, open their GLB with
[interactive preview](glb-tools.md#interactive-preview).

## Python API

```python
from tools.voyage_tools import export_materials

result = export_materials(
    ["/Game/AssetSets/Sockets/MI_Socket_NoEmis", "/Game/AssetSets/Sockets/MI_Socket_Metal_Trim"],
    "Tmp/material-export/trim.png",
    material_mode="BakeReconstructed",
)
```

A single package string works too. Only a single pack accepts `profile=`
or `--profile`. The profile determines source texture handling.

- `Full` (default) keeps full-resolution PBR maps and source metadata.
- `AnalysisCompact` limits PBR resolution and keeps source metadata.
- `Reconstructable` keeps full resolution and includes selected source images
  for known skipped effects.

Bundles always use `AnalysisCompact`. The exporter stages each material,
renders the sphere previews in one Blender session and verifies the archive
after assembly. Archives exclude geometry. When an image is absent, consult
the recorded scalar or factor, warnings and skipped effects.

## Output location

Use a fresh destination under `Tmp/<Mod>/` or `Tmp/material-export/`.
[Retention](../docs/artifact-lifecycle-rule.md) under `artifacts/` needs a
continuing consumer. Existing results and sibling `<output>.evidence` paths
are protected. Choose a new path after a failed run.

Read the compact result first. `partial-textures` indicates incomplete
decoding even if the archive passed format validation. The evidence directory
holds the game fingerprint, tool manifest, requests, diagnostics and
`result.json` on success. Each archive material has its own numbered
`export-report.json` in input order, starting at zero.
