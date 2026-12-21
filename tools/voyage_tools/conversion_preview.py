"""Build rigid preview scenes directly from the CUE4Parse conversion DTOs."""

from contextlib import contextmanager
import json
from pathlib import Path
import sys

from tools.runtime.packages import use_local_packages
from .inspection import open_assets
from .native import write


@contextmanager
def _conversion(folder):
    import clr

    previous = sys.path[:]
    use_local_packages("images")
    sys.path.insert(0, str(folder))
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


def _options(nanite):
    from CUE4Parse.UE4.Assets.Exports.Material import EMaterialDepth
    from CUE4Parse_Conversion.Options import ExportOptions, EMeshFormat, ENaniteMeshFormat

    return ExportOptions(meshFormat=EMeshFormat.Gltf2, materialDepth=EMaterialDepth.AllLayers,
                         naniteMeshFormat=ENaniteMeshFormat.NaniteOnly if nanite else ENaniteMeshFormat.NoNanite)


def _scene(source, nanite, mode):
    from CUE4Parse.UE4.Assets.Exports.StaticMesh import UStaticMesh
    from CUE4Parse_Conversion.Dto import BlueprintDto, MeshMaterialDto, StaticMeshDto, StaticMeshComponentDto
    from CUE4Parse_Conversion.Writers.Gltf import GltfStaticMeshBuilder
    from SharpGLTF.Scenes import SceneBuilder, NodeBuilder, SceneBuilderSchema2Settings
    from System.Numerics import Vector3, Quaternion
    from .preview_materials import PreviewMaterials

    options = _options(nanite)
    builder = GltfStaticMeshBuilder(options)
    materials = PreviewMaterials(options, builder.Materials, mode)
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
            materials.apply_mesh(result, lod)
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
    # Components sharing a CLR vertex type can have different UV counts.
    # Let the GLB writer pack buffers after SharpGLTF has built individual meshes.
    settings = SceneBuilderSchema2Settings()
    settings.MergeBuffers = False
    return scene.ToGltf2(settings), dict(components=meshes, materials=materials.report, omissions=omissions)


def _samples(reader, packages, mode):
    from CUE4Parse_Conversion.Writers.Gltf import GltfMaterialExporter
    from SharpGLTF.Geometry import MeshBuilder, VertexBuilder
    from SharpGLTF.Geometry.VertexTypes import VertexPositionNormal, VertexTexture1, VertexEmpty
    from SharpGLTF.Scenes import SceneBuilder, NodeBuilder
    from System.Numerics import Vector2, Vector3
    from System.Text.Json.Nodes import JsonNode
    from .preview_materials import PreviewMaterials

    options = _options(False)
    exporter = GltfMaterialExporter(options)
    recipes = PreviewMaterials(options, exporter, mode)
    scene = SceneBuilder("Materials")
    vertex = VertexBuilder[VertexPositionNormal, VertexTexture1, VertexEmpty]
    panel = MeshBuilder[VertexPositionNormal, VertexTexture1, VertexEmpty]

    def corner(x, y):
        return vertex(VertexPositionNormal(Vector3(x - .5, y - .5, 0), Vector3.UnitZ),
                      VertexTexture1(Vector2(x, 1 - y)), VertexEmpty())

    corners = [corner(0, 0), corner(1, 0), corner(1, 1), corner(0, 1)]
    for index, package in enumerate(packages):
        material = exporter.Build(reader.material(package))
        recipes.apply(material)
        material.Extras = JsonNode.Parse(json.dumps({"package": package}))
        mesh = panel(material.Name)
        surface = mesh.UsePrimitive(material)
        surface.AddTriangle(corners[0], corners[1], corners[2])
        surface.AddTriangle(corners[0], corners[2], corners[3])
        node = NodeBuilder(material.Name)
        node.WithLocalTranslation(Vector3(1.1 * (index % 6), -1.1 * (index // 6), 0))
        scene.AddRigidMesh(mesh, node)
    model = scene.ToGltf2()
    by_path = {item["path"].rsplit(".", 1)[0]: item for item in recipes.report}
    ordered = [by_path[json.loads(m.Extras.ToJsonString())["package"]] for m in model.LogicalMaterials]
    model.Extras = JsonNode.Parse(json.dumps(dict(schemaVersion=4, materialMode=mode,
                                cueCommit=reader.cue_commit, materials=ordered), allow_nan=False))
    return model, dict(materials=ordered)


def export_preview(job, output, *, asset=None, geometryMode="Ordinary", modContainerPath=None, materials=None):
    container = Path(modContainerPath) if modContainerPath else None
    nanite = geometryMode == "Nanite"
    with open_assets(job.game, container, bundle=job.bundle) as reader, _conversion(job.bundle):
        from SharpGLTF.Schema2 import ModelRoot

        if materials:
            model, details = _samples(reader, materials, job.mode)
            selection = dict(materialCount=len(materials))
        else:
            with reader.rigid_model(asset, decode_nanite=nanite) as source:
                model, details = _scene(source, nanite, job.mode)
            selection = dict(asset=asset, geometryMode=geometryMode)
        path = job.evidence / "scene.glb"
        model.SaveGLB(str(path))
        check = ModelRoot.Load(str(path))
        if not check.LogicalMeshes.Count or (materials and check.LogicalMaterials.Count != len(materials)):
            raise ValueError(f"Unexpected mesh or material count in {path}")
        result = dict(**selection, glbPath=str(output), bytes=path.stat().st_size, evidence=str(job.evidence),
                      steamBuildId=job.game.steam_build_id, materialMode=job.mode, cueCommit=reader.cue_commit,
                      nodes=check.LogicalNodes.Count, meshes=check.LogicalMeshes.Count,
                      triangles=sum(p.IndexAccessor.Count // 3 for m in check.LogicalMeshes for p in m.Primitives))
        write(job.evidence / "preview.json", {**result, **details})
        path.rename(output)
        return result
