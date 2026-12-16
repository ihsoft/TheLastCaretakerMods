"""Read single-material Nanite geometry and write static glTF primitives for Unreal."""

from dataclasses import dataclass
import json
from pathlib import Path
import struct

from .assets import virtual_path
from .static_mesh import nanite_leaves


@dataclass
class MeshGeometry:
    """UE centimetres, normal, linear RGBA and the source UV pairs per vertex."""
    material: str
    vertices: list[tuple]
    triangles: list[tuple]


def read_geometry(reader, package: str, *, uv_channels: int = 2) -> MeshGeometry:
    with reader.static_mesh(package, decode_nanite=True) as mesh:
        if len(mesh.StaticMaterials) != 1:
            raise ValueError(f"Expected a single material for {package}")
        ref = mesh.StaticMaterials[0].MaterialInterface.ResolvedObject
        material = str(ref.Outer.Name)
        if str(ref.Name) != material.rsplit("/", 1)[1]:
            raise ValueError(f"Unexpected material reference: {ref}")
        vertices, triangles = [], []
        resources = mesh.RenderData.NaniteResources
        for cluster in nanite_leaves(resources):
            if cluster.NumUVs != uv_channels:
                raise ValueError(f"Expected {uv_channels} UV channels in {package}, got {cluster.NumUVs}")
            if cluster.bHasTangents:
                raise ValueError(f"Cannot preserve explicit Nanite tangents in {package}")
            offset = len(vertices)
            for v in cluster.Vertices:
                pos, attrs = v.Pos, v.Attributes
                normal, color, uv = attrs.Normal, attrs.Color, attrs.UVs
                coords = [value for i in range(uv_channels) for value in (uv[i].X, uv[i].Y)]
                vertices.append((pos.X, pos.Y, pos.Z, normal.X, normal.Y, normal.Z,
                                 color.R/255, color.G/255, color.B/255, color.A/255,
                                 *coords))
            for tri in cluster.TriIndices:
                indices = (tri.X, tri.Y, tri.Z)
                if max(indices) >= cluster.NumVerts:
                    raise ValueError(f"Invalid Nanite triangle in {package}")
                triangles.append(tuple(offset + i for i in indices))
        if not triangles or len(triangles) != resources.NumInputTriangles:
            raise ValueError(f"Incomplete Nanite geometry in {package}")
        return MeshGeometry(material, vertices, triangles)


def write_glb(path: Path, parts: list[MeshGeometry]) -> dict[str, str]:
    """Return the material slot bindings for MeshSource. No textures are embedded."""
    groups = {}
    for part in parts:
        virtual_path(part.material)
        groups.setdefault(part.material, []).append(part)
    bindings = {p.rsplit("/", 1)[1]: p for p in groups}
    if not bindings or len(bindings) != len(groups):
        raise ValueError("Expected distinct material slot names")
    primitives, views, accessors, data = [], [], [], bytearray()

    def accessor(rows, width, *, indices=False):
        start = len(data)
        item = struct.Struct("<I" if indices else f"<{width}f")
        for row in rows:
            data.extend(item.pack(*row))
        views.append(dict(buffer=0, byteOffset=start, byteLength=len(data)-start))
        descriptor = dict(bufferView=len(views)-1, count=len(rows), componentType=5125 if indices else 5126,
                          type="SCALAR" if indices else f"VEC{width}")
        if not indices and width == 3:
            descriptor.update(min=list(map(min, zip(*rows))), max=list(map(max, zip(*rows))))
        accessors.append(descriptor)
        return len(accessors)-1

    for material, group in enumerate(groups.values()):
        vertices, indices = [], []
        for part in group:
            offset = len(vertices)
            for triangle in part.triangles:
                if len(triangle) != 3 or min(triangle) < 0 or max(triangle) >= len(part.vertices):
                    raise ValueError("Invalid mesh triangle")
                indices.extend((offset + i,) for i in triangle)
            vertices.extend(part.vertices)
        if not indices:
            raise ValueError("Empty mesh primitive")
        width = len(vertices[0])
        if width < 10 or width % 2 or any(len(v) != width for v in vertices):
            raise ValueError("Expected complete, consistent UV pairs within a mesh primitive")
        attrs = dict(POSITION=accessor([(v[0]/100, v[2]/100, v[1]/100) for v in vertices], 3),
                     NORMAL=accessor([(v[3], v[5], v[4]) for v in vertices], 3),
                     COLOR_0=accessor([v[6:10] for v in vertices], 4))
        for index, start in enumerate(range(10, width, 2)):
            attrs[f"TEXCOORD_{index}"] = accessor([v[start:start+2] for v in vertices], 2)
        primitives.append(dict(attributes=attrs, indices=accessor(indices, 1, indices=True), material=material))
    doc = dict(asset=dict(version="2.0"), scene=0, scenes=[dict(nodes=[0])],
               nodes=[dict(name=path.stem, mesh=0)], meshes=[dict(name=path.stem, primitives=primitives)],
               materials=[dict(name=slot) for slot in bindings], buffers=[dict(byteLength=len(data))],
               bufferViews=views, accessors=accessors)
    header = json.dumps(doc, allow_nan=False, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    with path.open("xb") as stream:
        stream.write(struct.pack("<4sIII4s", b"glTF", 2, 28+len(header)+len(data), len(header), b"JSON"))
        stream.write(header)
        stream.write(struct.pack("<I4s", len(data), b"BIN\0"))
        stream.write(data)
    return bindings
