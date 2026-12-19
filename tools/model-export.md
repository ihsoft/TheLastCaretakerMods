# Voyage model export

Use `export_voyage_model_glb.py` to export one exact `StaticMesh` package or one
Blueprint's default static-mesh assembly to a self-contained GLB. The source
can be the current game, an exact local mod container, or the maintained Unreal
project of a repository mod. The wrapper validates its CUE4Parse bundle and
returns a compact result plus paths to detailed ignored evidence.

The same operation is available as `tools.voyage_tools.export_model(asset,
output, material_mode, ...)`. The [material API](material-export.md#python-api)
shares the game and mapping selection and destination checks.

Use [interactive preview](glb-tools.md#interactive-preview) to review the
result with its PBR materials or neutral shading without repeating the export.

## Normal call

```powershell
python -B tools/export_voyage_model_glb.py `
  --asset '/Game/AssetSets/Vehicles/Gyrocopter/Mesh/Gyro_MooringPlate' `
  --material-mode PbrApproximation `
  --output 'Tmp/model-export/gyro-mooring-plate.glb'
```

`--asset` is one exact virtual package path without `.uasset`, object suffix,
wildcard, or fragment. Convert `Voyage/Content/.../SM_Name.uasset` to
`/Game/.../SM_Name`; preserve other mount names.

For a maintained local project, pass the maintained `.uproject` with `--project`. The exporter derives the mod root from its location.

```powershell
python -B tools/export_voyage_model_glb.py `
  --asset '/Game/Mods/Example/SM_Example' `
  --project 'mods/Example/Project/Voyage.uproject' `
  --material-mode PbrApproximation --geometry-mode Nanite `
  --output 'Tmp/Example/SM_Example-preview.glb'
```

The exporter copies the maintained project to a disposable workspace,
cooks the selected package with the shared mod pipeline, packs a temporary
container, and reads that container alongside the current stock game. Use
`--engine` to override the local engine_root setting.
Repeat `--additional-package` for exact `/Game/...` packages whose locally
authored materials or other dependencies must accompany the selected asset;
stock game dependencies need no such entry. A selected existing container can
instead be passed as `--mod-container '<path>.utoc'` without `--project`.

## Python preview

Prepare dependencies with `python -m tools.voyage_tools.prepare cue4parse viewer`.
Add `--acl` to retain native animation support when rebuilding the reader.
The Python exporter uses CUE4Parse-Conversion for static geometry and PBR
materials. Choose `--material-mode` explicitly.

- `PbrApproximation` exports Conversion bindings with color-space and atlas corrections.
- `BakeReconstructed` also applies [Voyage material recipes](material-export.md).
- `ConversionPreview` is the model-only compatibility name for `BakeReconstructed`.

For a [private build](toolchain-maintenance.md#exporters-and-private-builds),
pass `--preview-bundle Tmp/PreviewTools/CUE4Parse` or `preview_bundle=Path(...)`.
Use a fresh process when switching .NET bundles.

## Representation boundary

The scene includes rigid static meshes, default hierarchy, relative transforms
and component material overrides. Runtime behavior, skeletal meshes, widgets,
instancing, spline deformation, collision and construction scripts are outside
the preview. The lit Recycler guide is an illustrative state.
Wide atlases with matching texture dimensions and UV ranges use an inferred
`KHR_texture_transform` on textures. Source UVs remain unchanged. Shader mask
colors use `_UE_COLOR_0` to avoid tinting glTF base color or opacity.

`--geometry-mode Ordinary` selects the first ordinary LOD. `Nanite` requires
a Nanite LOD for every included mesh and rejects an ordinary fallback.
SharpGLTF can merge vertices and drop degenerate triangles in both modes.
Use [StaticMesh inspection](static-mesh-assets.md) for geometry validation.
Inspect the sibling `.glb.evidence/preview.json` for source triangle counts,
material paths, recipes and detected omissions. The report covers the
components Conversion exposes and does not enumerate every Unreal object.
Choose a fresh path below `Tmp/` or an authorized retained path below
`artifacts/`. A failed run can leave the evidence directory in place.
