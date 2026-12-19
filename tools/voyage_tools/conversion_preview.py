"""Build rigid preview scenes directly from the CUE4Parse conversion DTOs."""

from contextlib import contextmanager
from pathlib import Path
import sys

from .inspection import open_assets
from .native import BIN, write
from .viewer_assets import validate


@contextmanager
def _conversion(folder):
    import clr

    previous = sys.path[:]
    sys.path[:0] = [str(folder), str(validate(BIN) / "python")]
    try:
        for name in ("SharpGLTF.Core", "SharpGLTF.Toolkit", "CUE4Parse-Conversion"):
            path = folder / (name + ".dll")
            assembly = clr.AddReference(str(path))
            if Path(assembly.Location) != path:
                raise RuntimeError(f"Unexpected assembly location: {assembly.Location}")
        from CUE4Parse_Conversion.Textures import TextureDecoder
        old = TextureDecoder.UseAssetRipperTextureDecoder
        try:
            TextureDecoder.UseAssetRipperTextureDecoder = True
            yield
        finally:
            TextureDecoder.UseAssetRipperTextureDecoder = old
    finally:
        sys.path[:] = previous


def _scene(source, nanite):
    from CUE4Parse.UE4.Assets.Exports.Material import EMaterialDepth
    from CUE4Parse.UE4.Assets.Exports.StaticMesh import UStaticMesh
    from CUE4Parse_Conversion.Dto import BlueprintDto, MeshMaterialDto, StaticMeshDto, StaticMeshComponentDto
    from CUE4Parse_Conversion.Options import ExportOptions, EMeshFormat, ENaniteMeshFormat
    from CUE4Parse_Conversion.Writers.Gltf import GltfStaticMeshBuilder
    from SharpGLTF.Scenes import SceneBuilder, NodeBuilder
    from System.Numerics import Vector3, Quaternion
    from .preview_materials import PreviewMaterials

    options = ExportOptions(meshFormat=EMeshFormat.Gltf2, materialDepth=EMaterialDepth.AllLayers,
                            naniteMeshFormat=ENaniteMeshFormat.NaniteOnly if nanite else ENaniteMeshFormat.NoNanite)
    builder = GltfStaticMeshBuilder(options)
    materials = PreviewMaterials(options)
    scene = SceneBuilder(str(source.Name))
    meshes = []
    omissions = []

    def add_mesh(mesh, node, overrides):
        dto = StaticMeshDto(mesh, options)
        try:
            for index, ref in enumerate(overrides):
                if ref and not ref.IsNull and index < dto.Materials.Length:
                    dto.Materials[index] = MeshMaterialDto(dto.Materials[index].SlotName, ref)
            lod = next(iter(dto.LODs), None)
            if lod is None or lod.IsNanite != nanite:
                raise ValueError(f"Requested geometry unavailable for {mesh.GetPathName()}")
            result = builder.Build(node.Name, lod)
            if result.IsEmpty:
                raise ValueError(f"No triangles exported for {mesh.GetPathName()}")
            materials.apply(result, dto.Materials)
            scene.AddRigidMesh(result, node)
            meshes.append(dict(node=str(node.Name), mesh=str(mesh.GetPathName()),
                               sourceTriangles=sum(s.NumFaces for s in lod.Sections)))
        finally:
            dto.Dispose()

    def visit(component, parent=None):
        name = str(component.Name).removesuffix("_GEN_VARIABLE")
        node = parent.CreateNode(name) if parent else NodeBuilder(name)
        transform = component.Transform
        v, q, s = transform.Translation, transform.Rotation, transform.Scale3D
        # Match Conversion's centimetre scale and Y/Z exchange, including handedness.
        node.WithLocalTranslation(Vector3(v.X * .01, v.Z * .01, v.Y * .01))
        node.WithLocalRotation(Quaternion.Normalize(Quaternion(q.X, q.Z, q.Y, -q.W)))
        node.WithLocalScale(Vector3(s.X, s.Z, s.Y))
        if type(component) is StaticMeshComponentDto:
            add_mesh(component.MeshPtr.Load(), node, component.OverrideMaterials)
        else:
            if hasattr(component, "MeshPtr"):
                omissions.append(dict(node=name, unsupported=str(component.GetType().Name)))
            scene.AddNode(node)
        for child in component.Children:
            visit(child, node)

    if isinstance(source, UStaticMesh):
        add_mesh(source, NodeBuilder(str(source.Name)), ())
    else:
        for actor in BlueprintDto(source).Actors:
            visit(actor.RootComponent)
    if not meshes:
        raise ValueError(f"No rigid meshes in {source.Name}, omitted {omissions}")
    return scene.ToGltf2(), dict(components=meshes, materials=materials.report, omissions=omissions)


def export_preview(job, *, asset, geometryMode, modContainerPath):
    folder = job.executable.parent
    container = Path(modContainerPath) if modContainerPath else None
    nanite = geometryMode == "Nanite"
    with open_assets(job.game, container, bundle=folder) as reader, _conversion(folder):
        from SharpGLTF.Schema2 import ModelRoot

        with reader.rigid_model(asset, decode_nanite=nanite) as source:
            model, details = _scene(source, nanite)
        path = job.evidence / job.output.name
        model.SaveGLB(str(path))
        check = ModelRoot.Load(str(path))
        if not check.LogicalMeshes.Count:
            raise ValueError(f"No meshes in {path}")
        result = dict(asset=asset, glbPath=str(job.output), bytes=path.stat().st_size,
                      materialMode=job.mode, geometryMode=geometryMode, cueCommit=reader.cue_commit,
                      nodes=check.LogicalNodes.Count, meshes=check.LogicalMeshes.Count,
                      triangles=sum(p.IndexAccessor.Count // 3 for m in check.LogicalMeshes for p in m.Primitives))
        write(job.evidence / "preview.json", {**result, **details})
        path.rename(job.output)
        return result
