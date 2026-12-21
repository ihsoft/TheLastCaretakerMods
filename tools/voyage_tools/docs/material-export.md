# Voyage material export

Run `python -m tools.voyage_tools.prepare cue4parse viewer` from the repository
root. Use `--acl` when rebuilding a reader with ACL support. Both material and
[model](model-export.md) exports use the same in-process Python pipeline.
A PNG also requires Blender 5 or later configured as `paths.blender`.

Supply 1–128 unique exact virtual material package paths or `--file` with a
UTF-8 JSON array. Omit object suffixes and extensions. Use a fresh output
below `Tmp/`. For a [private bundle](toolchain-maintenance.md#exporters-and-private-builds)
pass `--preview-bundle Tmp/PreviewTools/CUE4Parse`.

```text
python -m tools.voyage_tools materials /Game/AssetSets/Sockets/MI_Socket_NoEmis --material-mode PbrApproximation --output Tmp/material-export/socket.glb
python -m tools.voyage_tools materials --file tools/glb/examples/socket-materials.example.json --material-mode BakeReconstructed --output Tmp/material-export/sockets.png
```

`PbrApproximation` transfers the selected PBR channels and converts linear color
inputs to sRGB. `BakeReconstructed` also applies enabled RGB ColorMask tints,
the StackedOpaque microtexture recipe and the masked Recycler guide's Tint
with preview emission strength 9. These recipes approximate selected effects.
They do not execute Unreal shaders or reproduce runtime lighting.

## Python API

```python
from tools.voyage_tools import export_materials

result = export_materials(
    ["/Game/AssetSets/Sockets/MI_Socket_NoEmis", "/Game/AssetSets/Sockets/MI_Socket_Metal_Trim"],
    "Tmp/material-export/trim.png", material_mode="BakeReconstructed",
)
```

A single package string also works. A GLB contains independent assignable
panels and schema 4 metadata for material identity, recipe, mode and reader
revision. Use [GLB tools](../../glb/docs/glb-tools.md) to validate it. PNG output renders
isolated swatches from the same GLB. Its intermediate `samples.glb` remains
in the sibling evidence directory.

## Output location

The sibling `<output>.evidence` directory contains the game fingerprint,
reader manifest, request, preview details, result and any Blender diagnostics.
Inspect `preview.json` for each source and applied recipe. The export includes
bound images only. Existing destinations and evidence paths are protected.
Use [retained output](../../../docs/artifact-lifecycle-rule.md) only for a continuing consumer.
