# Voyage model exporter index

This project exports one exact stock or locally cooked `StaticMesh`, or one
Blueprint's default static-mesh assembly, to GLB. Use the public wrapper as a
black box; the [model export guide](../model-export.md) covers local projects:

```powershell
python -B tools/export_voyage_model_glb.py --asset '/Game/Path/Asset' --material-mode PbrApproximation --output 'Tmp/model-export/asset.glb'
```

- [Model export](../model-export.md): asset identity, material and geometry
  modes, output evidence, and representation limits.
- [GLB tools](../glb-tools.md): inspect or preview the resulting file.
- [Toolchain maintenance](../toolchain-maintenance.md): publication boundary.

Run the wrapper before reading source. After deliberate source changes,
run `python -m tools.voyage_tools.prepare model --rebuild` from the repository root.
