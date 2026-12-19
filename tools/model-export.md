# Voyage model export

Use `export_voyage_model_glb.py` to export one exact `StaticMesh` package or one
Blueprint's default static-mesh assembly to a self-contained GLB. The source
can be the current game, an exact local mod container, or the maintained Unreal
project of a repository mod. The wrapper validates its published exporter and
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

Choose `--material-mode` explicitly:

- `PbrApproximation` transfers supported active glTF PBR bindings.
- `BakeReconstructed` applies supported cooked-parameter recipes and records
  unresolved layers and source identities. It is not Unreal shader baking.
- `ConversionPreview` builds a [Python preview](#python-preview) with the fork's
  SharpGLTF builder. The exact geometry contract below applies to the first two modes.

`--geometry-mode Ordinary` is the default. Use `--geometry-mode Nanite` only when
the untrimmed Nanite representation matters. That mode is limited to direct
static meshes and fails instead of silently falling back when the complete
cluster and attribute contract cannot be decoded.

The output must be a fresh `.glb` below `Tmp/`, or below ignored `artifacts/`
only when a continuing consumer justifies retention. Its sibling evidence
directory contains the fingerprint, request, report, omissions, tool manifest,
and detailed log. Consume the compact result and omission summary first.

## Python preview

Use the local fork containing `GltfStaticMeshBuilder` and the viewer's Python
image dependencies. The current remote reader pin predates this API. Prepare
a private bundle once, choosing a fresh directory. Omit the viewer preparation
if it is already installed.

```powershell
python -B -m tools.voyage_tools.prepare viewer
python -B -m tools.voyage_tools.prepare cue4parse --sources .tools --output Tmp/PreviewTools
python -B tools/export_voyage_model_glb.py --material-mode ConversionPreview `
  --preview-bundle Tmp/PreviewTools/CUE4Parse `
  --asset /Game/Blueprints/Modules/Utility/BP_Module_Fabricator `
  --output Tmp/Fabricator.glb
```

Use `preview_bundle=Path(...)` with the Python API. Omit this option when
the installed reader already contains the conversion assembly. Use a fresh
process when changing .NET bundles. The GLB and adjacent `.glb.evidence/preview.json`
record the result and component, material and omission details. Check the
per-material records for unresolved bindings.

The preview uses the first requested LOD of rigid static meshes. SharpGLTF
can merge vertices and remove degenerate triangles. Missing Nanite tangents
are omitted. Use the other modes for topology work or inferred atlas transforms.
The preview applies enabled RGB ColorMask tints in linear space and uses
the Recycler guide's Tint with an illustrative emissive strength of 9.
This represents the lit state only. It does not evaluate runtime lighting,
widgets, instanced or spline meshes, or arbitrary Unreal material graphs.

## Representation boundary

The exporter preserves static mesh sections, component hierarchy, default
relative transforms, supported vertex attributes, material slot overrides, and
bounded PBR material data. It does not establish runtime Blueprint behavior,
construction-script effects, animation, dynamic visibility, skeletal content,
widgets, Niagara, collision, audio, or exact Unreal shader fidelity.
For a wide texture atlas whose selected mesh UVs span multiple horizontal
tiles, the PBR export applies `KHR_texture_transform` to the bound textures;
the original UV arrays remain available in the GLB. This is an inferred mapping,
so inspect the exported model in the intended viewer before claiming visual parity.

Use the GLB as an editable static/default reference. The omissions report is
part of the result: do not synthesize missing textures or present a successful
structural export as gameplay or visual-parity evidence.

## Failure and maintenance

If the wrapper fails, inspect its compact error and returned evidence path
before opening exporter source. A mapping or published-binary failure follows
the relevant guide in [tool index](tool-index.md). For deliberate source changes,
use `python -m tools.voyage_tools.prepare model --rebuild`, then validate through the public wrapper.
