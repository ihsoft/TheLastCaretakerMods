# Model and material tools

Choose the output needed, then use its public tool. Open the focused guide only
for that operation's syntax, result, and representation boundary:

| Need | Tool and guide | Output |
| --- | --- | --- |
| Orbit a GLB and switch between PBR and neutral shading | [Interactive preview](../glb/docs/glb-tools.md#interactive-preview) | Standalone HTML |
| Convert a GLB or render a still | [GLB tools](../glb/docs/glb-tools.md) | GLB or preview |
| Export one stock mesh or Blueprint default assembly | [Model export](../voyage_tools/docs/model-export.md) | Static geometry GLB |
| Import a complete rigid GLB hierarchy into an Unreal working project | [GLB model import](../project_assets/docs/unreal-glb-import.md) | Project resources, movable Actor Blueprint and BPT |
| Refresh editable meshes derived from stock | [Derived StaticMeshes](../voyage_tools/docs/release-build.md#derived-staticmeshes) | Project meshes with material bindings |
| Inspect or validate an exact cooked StaticMesh | [StaticMesh tools](../voyage_tools/docs/static-mesh-assets.md) | JSON with material slots, LODs and shipping checks |
| Export stock materials for visual reference | [Material export](../voyage_tools/docs/material-export.md) | Material sample GLB |
| Render material samples | [Material export](../voyage_tools/docs/material-export.md) | PNG contact sheet |

Model and material exporters require an explicit `--material-mode`. Choose
`PbrApproximation` or `BakeReconstructed`. Model export also supports
[`ConversionPreview`](../voyage_tools/docs/model-export.md#python-preview) for visual inspection. Ask which representation is wanted
when the request does not establish it. Exported geometry and PBR materials do
not imply runtime Blueprint behavior, animation, widgets, or complete Unreal
shader fidelity; inspect the adjacent preview.json report for the selected output.
Ordinary export output belongs below `Tmp/`; retained output needs a concrete
continuing consumer under the [artifact lifecycle](../../docs/artifact-lifecycle-rule.md).
Use the material guide's [output contract](../voyage_tools/docs/material-export.md#output-location)
for fresh export paths and adjacent evidence.
