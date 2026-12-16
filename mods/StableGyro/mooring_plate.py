"""Keep the positive-Y half of the stock paired plate at its original pivot."""

from tools.voyage_tools import MeshRecipeContext, MeshSource
from tools.voyage_tools.mesh_geometry import MeshGeometry, read_geometry, write_glb

GYRO = "/Game/Blueprints/Vehicles/BP_GyroCopter_Possessable"


def _positive_y(mesh, material):
    faces = []
    for face in mesh.triangles:
        y = [mesh.vertices[i][1] for i in face]
        if min(y) >= 0:
            faces.append(face)
        elif max(y) > 0:
            raise ValueError("A stock mooring plate triangle now crosses Y=0")
    if not faces or len(faces) == len(mesh.triangles):
        raise ValueError("Expected separate mooring plates on both sides of Y=0")

    # Coincident corners can have distinct UVs and normals. Preserve source indices.
    used = sorted({i for face in faces for i in face})
    remap = {old: new for new, old in enumerate(used)}
    return MeshGeometry(material, [mesh.vertices[i] for i in used],
                        [tuple(remap[i] for i in face) for face in faces])


def make_mooring_plate(context: MeshRecipeContext) -> MeshSource:
    with context.game.open_assets() as reader:
        component, = [obj["Properties"] for obj in reader.load(GYRO).objects
                      if obj["Name"] == "MooringPlate_GEN_VARIABLE"]
        package = component["StaticMesh"]["ObjectPath"].split(".")[0]
        # The mesh itself has WorldGridMaterial. Use the visible component material.
        override, = component["OverrideMaterials"]
        material = override["ObjectPath"].split(".")[0]
        plate = _positive_y(read_geometry(reader, package, uv_channels=4), material)

    glb = context.work / "MooringPlatePositiveY.glb"
    return MeshSource(glb, write_glb(glb, [plate]), position_precision=4, normal_precision=8,
                      fallback_percent_triangles=0.25)
