"""Rebuild the compact chamber from the current stock rack, preserving its surface data."""

from math import cos, hypot, radians, sin

from tools.voyage_tools import MeshRecipeContext, MeshSource
from tools.voyage_tools.mesh_geometry import MeshGeometry, read_geometry, write_glb


RACK = "/Game/Blueprints/Modules/Utility/HumanGrowing/BP_Module_Lazarus_Rack"
BODY = ("SM_Lazarus_Detail_Vent1", "SM_Lazarus_Detail_Vent", "SM_Lazarus_Pump",
        "SM_Lazarus_Rack", "SM_Lazarus_Stand1", "SM_Lazarus_Stand")
FLOOR = 107.5  # Stock platform cut height in centimeters.
SEAT_TRIANGLES = 3864


def _normalized(vertex):
    length = hypot(*vertex[3:6])
    if not length:
        raise ValueError("Cannot normalize a zero-length chamber normal")
    return (*vertex[:3], *(v / length for v in vertex[3:6]), *vertex[6:])


def _place(geometry, properties):
    rotation = properties.get("RelativeRotation", {})
    pitch, yaw, roll = (radians(rotation.get(k, 0)) for k in ("Pitch", "Yaw", "Roll"))
    sp, cp, sy, cy, sr, cr = sin(pitch), cos(pitch), sin(yaw), cos(yaw), sin(roll), cos(roll)
    x, y, z = (properties.get("RelativeLocation", {}).get(k, 0) for k in "XYZ")
    sx, sy_scale, sz = (properties.get("RelativeScale3D", {}).get(k, 1) for k in "XYZ")
    if not all((sx, sy_scale, sz)):
        raise ValueError("Review the zero scale on a stock rack component")

    def rotate(a, b, c):
        b, c = cr*b + sr*c, cr*c - sr*b
        a, c = cp*a - sp*c, cp*c + sp*a
        return cy*a - sy*b, cy*b + sy*a, c

    vertices = []
    for v in geometry.vertices:
        i, j, k = rotate(v[0]*sx, v[1]*sy_scale, v[2]*sz)
        normal = rotate(v[3]/sx, v[4]/sy_scale, v[5]/sz)
        vertices.append(_normalized((i+x, j+y, k+z-FLOOR, *normal, *v[6:])))
    faces = geometry.triangles
    if sx * sy_scale * sz < 0:
        faces = [(a, c, b) for a, b, c in faces]
    return MeshGeometry(geometry.material, vertices, faces)


def _seat(platform):
    # Clip at floor height. Interpolate both UV sets, vertex colors and normals at every cut.
    sections = []
    for face in platform.triangles:
        verts = [platform.vertices[i] for i in face]
        if max(v[2] for v in verts) <= FLOOR:
            continue
        polygon = []
        for a, b in zip(verts, verts[1:] + verts[:1]):
            if a[2] >= FLOOR:
                polygon.append(a)
            if (a[2] - FLOOR) * (b[2] - FLOOR) < 0:
                t = (FLOOR - a[2]) / (b[2] - a[2])
                polygon.append(tuple(x + t * (y - x) for x, y in zip(a, b)))
        for i in range(1, len(polygon) - 1):
            sections.append((polygon[0], polygon[i], polygon[i+1]))

    # Select only the connected island directly under the pod axis.
    owners = {}
    parent = list(range(len(sections)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for index, face in enumerate(sections):
        for vertex in face:
            point = tuple(round(x, 4) for x in vertex[:3])
            parent[root(index)] = root(owners.setdefault(point, index))

    def distance(i):
        return hypot(*(sum(v[axis] for v in sections[i]) for axis in (0, 1)))

    if not sections:
        raise ValueError("The stock platform has no seat above the chamber floor. Review the cut.")
    center = root(min(range(len(sections)), key=distance))
    selected = [face for i, face in enumerate(sections) if root(i) == center]
    if len(selected) != SEAT_TRIANGLES:
        raise ValueError(f"Pod seat topology changed ({len(selected)} triangles). Review the cut.")
    vertices = [_normalized((x, y, z-FLOOR, *rest)) for face in selected for x, y, z, *rest in face]
    return MeshGeometry(platform.material, vertices, [(i, i+1, i+2) for i in range(0, len(vertices), 3)])


def make_chamber(context: MeshRecipeContext) -> MeshSource:
    with context.game.open_assets() as reader:
        components = {o["Name"].removesuffix("_GEN_VARIABLE"): o["Properties"]
                      for o in reader.load(RACK).objects if o.get("Properties", {}).get("StaticMesh")}
        missing = {*BODY, "Root"} - components.keys()
        if missing:
            raise ValueError(f"Missing stock mesh components in {RACK}: {sorted(missing)}")
        meshes = {}

        def geometry(name):
            props = components[name]
            package = props["StaticMesh"]["ObjectPath"].split(".")[0]
            if package not in meshes:
                meshes[package] = read_geometry(reader, package)
            mesh = meshes[package]
            overrides = props.get("OverrideMaterials") or []
            if len(overrides) > 1:
                raise ValueError(f"Review multiple material overrides on {name} in {RACK}")
            if not overrides or not overrides[0]:
                return mesh
            material = overrides[0]["ObjectPath"].split(".")[0]
            return MeshGeometry(material, mesh.vertices, mesh.triangles)

        parts = [_place(geometry(name), components[name]) for name in BODY]
        parts.append(_seat(geometry("Root")))

    glb = context.work / (context.package.rsplit("/", 1)[1] + ".glb")
    bindings = write_glb(glb, parts)

    # Leave the pod bay open, with separate collision for walls, feet and rim.
    boxes = [
        ((0, -191, 174), (245, 83, 348)),
        ((0, -29, 458), (278, 174, 112)),
        ((0, 13, 11), (198, 218, 22)),
        ((0, 0, 34), (150, 145, 22)),
    ]
    for side in (-1, 1):
        boxes.extend([
            ((side * 158, -50, 173), (56, 260, 346)),
            ((side * 201, -115, 170), (38, 130, 180)),
            ((side * 176, -40, 30), (56, 180, 60)),
            ((side * 167.5, -52.5, 305), (75, 245, 90)),
            ((side * 165, -25, 390), (60, 170, 80)),
        ])
    return MeshSource(glb, bindings, boxes=tuple(boxes), sockets={
        "PodCapture": ((1.6352755, -.7524011, 64.4087733), (0, 0, 0)),
        "PodLocation": ((0, 0, 142.5), (0, 0, 0)),
        "Electricity": ((25.6, -249.75, 110), (-90, 0, 180)),
        "FreshWater": ((-25.6, -249.75, 110), (-90, 0, 180)),
    }, placement_floor=0, position_precision=6)
