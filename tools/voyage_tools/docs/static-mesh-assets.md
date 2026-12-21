# StaticMesh authoring and inspection

## Build StaticMesh assets

The maintained Unreal project owns editable meshes. Choose the operation
by what should happen on the next game update.

- For authored geometry, [import the GLB](../../project_assets/docs/unreal-glb-import.md) into a working
  project. This brings in a rigid assembly with materials and an Actor Blueprint.
  Review the hierarchy and its dependencies before accepting the project files.
  Use the editor for mesh-specific settings and edits to existing assets.
- For geometry derived from the game, declare
  [`mod.derive_static_mesh`](release-build.md#derived-staticmeshes) in the
  producer. A recipe returns a `MeshSource` with its material bindings. The
  pipeline checks the game build, refreshes the source when needed and handles
  material stubs.
- For an editable copy of a stock mesh or assembly outside Unreal, use
  [model export](model-export.md). For local face selection see
  [GLB selection](../../glb/docs/glb-tools.md#select-whole-triangles).

The [project build](release-build.md) cooks the accepted assets and checks
the final container. There is no separate loose-package producer or batch
manifest for overwriting project meshes.

## Inspect or validate a cooked StaticMesh

Use [Voyage Tools](release-build.md#prepare-a-checkout) from the repository
root. Supply an exact virtual package without an object suffix. The default
source is the installed stock game. With `--container`, only that UTOC can
supply the mesh. Stock packages remain available as dependencies.

```text
python -m tools.voyage_tools mesh /Game/AssetSets/Vehicles/Gyrocopter/Mesh/Gyro_MooringPlate
python -m tools.voyage_tools mesh /Game/Mods/Example/SM_Example --container Tmp/Example/Example_P.utoc --decode-nanite
```

The JSON result includes material slots, local bounds when available, rendering
LOD counts and Nanite presence. Each LOD lists sections, triangles, vertices,
UV channels, colors and whether the reader skipped it. A missing buffer has an
unknown count. Add `--decode-nanite` to require a full page decode and at
least one leaf triangle. Its `decodedTriangles` count is independent of the
ordinary rendering LODs.

For a Nanite mesh with ray tracing enabled, both the inspector and the
[shipping check](../../../docs/voyage-cooked-asset-toolchain-rule.md#shipping-nanite-staticmeshes)
require a usable proxy. `rayTracing` identifies the selected LOD and its
vertex count. A shared proxy uses the selected rendering buffers. A separate
proxy uses its own buffers, including streamed data. Missing or inconclusive
evidence fails the operation. See [cooking notes](../../../docs/static-mesh-cooking-knowledge.md)
for the boundaries of each representation.

For additional criteria, use the detached result directly in Python. One
reader can serve several packages in the same container.

```python
from pathlib import Path
from tools.voyage_tools import Game

with Game.open().open_assets(Path("Tmp/Example/Example_P.utoc")) as reader:
    mesh = reader.mesh_info("/Game/Mods/Example/SM_Example", decode_nanite=True)
if len(mesh["materials"]) != 2:
    raise ValueError("The example requires two material slots")
```

For routine releases reuse the [packed mesh result](release-build.md#packed-staticmesh-checks).
Declare `mod.require_static_mesh` when a mod needs a minimum decoded triangle
count. Authoring and buffer checks cannot prove runtime appearance or performance.
