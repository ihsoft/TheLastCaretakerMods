"""Source ownership and final IoStore validation for project meshes."""

from contextlib import nullcontext
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import Mock

from ..blueprint_import import _accept, _asset_file, pending
from ..mesh_geometry import MeshGeometry, write_glb
from ..mesh_import import MATERIAL_GENERATOR, MeshSource, _material_plan, pending_meshes
from ..static_mesh import _inspect, _ray_tracing, MESH_CLASS, mesh_info, validate_meshes


def row(build="10", generator="StaticMesh"):
    return {"role": "unclassified", "build": build, "generator": generator, "class": MESH_CLASS}


class MeshGeometryTests(unittest.TestCase):
    def test_glb_preserves_each_uv_pair_on_coincident_corners(self):
        with TemporaryDirectory() as tmp:
            for channels in (2, 4):
                path = Path(tmp) / f"mesh{channels}.glb"
                vertices = [(0, 0, 0, 0, 0, 1, 1, 1, 1, 1,
                             *(10*i+j for j in range(2*channels))) for i in range(3)]
                write_glb(path, [MeshGeometry("/Game/Mat", vertices, [(0, 1, 2)])])
                glb = path.read_bytes()
                size, = struct.unpack_from("<I", glb, 12)
                doc = json.loads(glb[20:20+size])
                attrs = doc["meshes"][0]["primitives"][0]["attributes"]
                for channel in range(channels):
                    accessor = doc["accessors"][attrs[f"TEXCOORD_{channel}"]]
                    offset = doc["bufferViews"][accessor["bufferView"]]["byteOffset"]
                    actual = struct.unpack_from("<6f", glb, 28 + size + offset)
                    start = 10 + 2*channel
                    self.assertEqual(actual, tuple(x for v in vertices for x in v[start:start+2]))

    def test_mismatched_uv_counts_cannot_be_silently_truncated(self):
        with TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "UV pairs"):
            mesh = MeshGeometry("/Game/Mat", [(0,)*14, (0,)*18, (0,)*14], [(0, 1, 2)])
            write_glb(Path(tmp) / "mesh.glb", [mesh])

    def test_fallback_uses_a_fraction(self):
        with self.assertRaisesRegex(ValueError, "fraction"):
            MeshSource(Path("mesh.glb"), {}, fallback_percent_triangles=25)


class MeshRefreshTests(unittest.TestCase):
    def test_refresh_reuses_existing_materials_and_only_prunes_proven_unused_stubs(self):
        target = "/Game/Mesh"

        def stub(*users, owner=MATERIAL_GENERATOR, role="stub"):
            return {"class": "/Script/Engine.Material", "generator": owner, "role": role, "referencers": users}

        rows = {"/Game/Old": stub(target), "/Game/Kept": stub(target),
                "/Game/Other": stub(target, "/Game/Blueprint"), "/Game/Unknown": stub(),
                "/Game/Manual": stub(target, owner=""), "/Game/Authored": stub(target, role="unclassified")}
        rows[target] = dict(row("9"), dependencies=json.dumps(sorted(rows)))
        requests = {target: {"materials": {"A": "/Game/Kept", "B": "/Game/New", "C": "/Game/New"}}}
        reader = Mock()
        reader.load.return_value.objects = [{"Name": "New", "Type": "MaterialInstanceConstant"}]
        created, removed = _material_plan(rows, requests, Obj(open_assets=lambda: nullcontext(reader)))
        self.assertEqual(created, {"/Game/New": "MaterialInstanceConstant"})
        reader.load.assert_called_once_with("/Game/New")
        self.assertEqual(removed, {"/Game/Old"})

    def test_legacy_mesh_reuses_project_material_without_claiming_it(self):
        rows = {"/Game/Mesh": row("9"), "/Game/Manual": {"role": "stub"}}
        requests = {"/Game/Mesh": {"materials": {"A": "/Game/Manual"}}}
        self.assertEqual(_material_plan(rows, requests, None), ({}, set()))
        for conflict in ("/Game/manual", "/Game/Mesh"):
            requests["/Game/Mesh"]["materials"]["A"] = conflict
            with self.subTest(conflict=conflict), self.assertRaisesRegex(ValueError, "conflicts"):
                _material_plan(rows, requests, None)

    def test_missing_material_requires_an_actual_stock_material_export(self):
        reader = Mock()
        reader.load.return_value.objects = [{"Name": "Wrong", "Type": "Texture2D"}]
        requests = {"/Game/Mesh": {"materials": {"A": "/Game/Wrong"}}}
        with self.assertRaisesRegex(ValueError, "stock material"):
            _material_plan({}, requests, Obj(open_assets=lambda: nullcontext(reader)))

    def test_removals_and_new_stubs_roll_back_together_with_mesh(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            src, dst = (root / name / "Voyage.uproject" for name in ("Generated", "Project"))

            def write(project, package, data):
                asset = _asset_file(project, package)
                asset.parent.mkdir(parents=True, exist_ok=True)
                asset.write_bytes(data)
                return asset

            write(src, "/Game/Mesh", b"updated")
            write(src, "/Game/New", b"stub")
            mesh = write(dst, "/Game/Mesh", b"original")
            old = write(dst, "/Game/Old", b"old")
            race = write(dst, "/Game/Z", b"concurrent edit")
            before = {mesh: b"original", old: b"old", race: b"other"}
            with self.assertRaisesRegex(RuntimeError, "Concurrent"):
                _accept(dst, src, ["/Game/Mesh", "/Game/New"], before, root, remove=["/Game/Old", "/Game/Z"])
            self.assertEqual(old.read_bytes(), b"old")
            self.assertEqual(mesh.read_bytes(), b"original")
            self.assertEqual(race.read_bytes(), b"concurrent edit")
            self.assertFalse(_asset_file(dst, "/Game/New").exists())

    def test_plan_contains_only_missing_and_stale_targets(self):
        rows = {"/Game/Keep": row(), "/Game/Update": row("9")}
        targets = [*rows, "/Game/New"]
        self.assertEqual(pending_meshes(rows, "10", targets), {"/Game/Update", "/Game/New"})
        self.assertFalse(pending_meshes(rows, "10", ["/Game/Keep"]))

    def test_adoption_is_explicit_and_only_for_unmanaged_project_meshes(self):
        target = ["/Game/M"]
        legacy = {target[0]: row("", "")}
        with self.assertRaisesRegex(ValueError, "adopt_static_meshes"):
            pending_meshes(legacy, "10", target)
        self.assertEqual(pending_meshes(legacy, "10", target, target), set(target))
        for invalid in (row(), row("10", ""), row("", "Other"), row("x"), dict(row("", ""), role="stub")):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                pending_meshes({target[0]: invalid}, "10", target, target)

    def test_blueprint_import_does_not_own_a_stamped_mesh(self):
        rows = {"/Game/M": row("9"),
                "/Game/B": dict(role="unclassified", build="10", blueprint=True, dependencies="[]")}
        self.assertFalse(pending(rows, "10", ["/Game/B"]))
        rows["/Game/B"]["dependencies"] = '["/Game/M"]'
        with self.assertRaisesRegex(ValueError, "Another generator"):
            pending(rows, "10", ["/Game/B"])


def buffers(n):
    return Obj(VertexBuffer=Obj(NumVertices=n, UV=[0]*n),
               PositionVertexBuffer=Obj(NumVertices=n, Verts=[0]*n))


def render():
    return Obj(bHasRayTracingProxy=True,
               NaniteResources=Obj(NumRootPages=1),
               LODs=[buffers(0), buffers(4), buffers(2)],
               RayTracingProxy=Obj(bUsingRenderingLODs=True, LODs=[Obj(bOwnsBuffers=False) for _ in range(3)]))


class PackedMeshTests(unittest.TestCase):
    def test_inspection_distinguishes_skipped_geometry_from_selected_proxy_buffers(self):
        data = render()
        data.Bounds = None
        for lod in data.LODs:
            lod.VertexBuffer.NumTexCoords = 2
            lod.Sections = [Obj(NumTriangles=2), Obj(NumTriangles=3)]
            lod.ColorVertexBuffer = None
            lod.SkipLod = not lod.VertexBuffer.NumVertices
        data.LODs[0].PositionVertexBuffer = None
        data.LODs[0].VertexBuffer = None
        slot = Obj(MaterialSlotName="Stock", MaterialInterface=Obj(ResolvedObject=None))
        mesh = Obj(RenderData=data, Properties=[], StaticMaterials=[slot], Owner=Obj(Provider=Obj(Versions=None)))
        info = mesh_info(mesh)
        self.assertEqual(info["rayTracing"]["selectedLod"], 1)
        self.assertIsNone(info["renderingLods"][0]["vertices"])
        self.assertEqual(info["renderingLods"][1]["triangles"], 5)
        self.assertEqual(info["materials"], [dict(slot="Stock", material=None)])

    def test_shared_proxy_clamps_to_available_render_lods_and_requires_selected_lod(self):
        data = render()
        self.assertEqual(_ray_tracing(data, 0, None)["selectedLod"], 1)
        self.assertEqual(_ray_tracing(data, 9, None)["vertices"], 2)
        data.RayTracingProxy.LODs.pop()
        with self.assertRaisesRegex(ValueError, "LOD 2"):
            _ray_tracing(data, 2, None)

    def test_independent_proxy_uses_own_lod_zero_and_requires_decoded_data(self):
        data = render()
        first = buffers(7)
        first.bOwnsBuffers = first.bBuffersInlined = True
        data.RayTracingProxy = Obj(bUsingRenderingLODs=False, LODs=[first])
        self.assertEqual(_ray_tracing(data, 2, None)["vertices"], 7)
        first.VertexBuffer.UV = []
        with self.assertRaisesRegex(ValueError, "incomplete"):
            _ray_tracing(data, 2, None)
        first.bBuffersInlined = False
        first.StreamableData = Obj(Data=None)
        with self.assertRaisesRegex(ValueError, "streamed"):
            _ray_tracing(data, 2, None)

    def test_nanite_absent_proxy_blocks_unless_rt_explicitly_disabled(self):
        data = render()
        data.RayTracingProxy = None
        mesh = Obj(RenderData=data, Properties=[], Owner=Obj(Provider=Obj(Versions=None)))
        with self.assertRaisesRegex(ValueError, "proxy"):
            _inspect(mesh, None)
        mesh.Properties.append(Obj(Name="bSupportRayTracing", Tag=Obj(GenericValue=False)))
        self.assertFalse(_inspect(mesh, None)["supportRayTracing"])

    def test_shipped_mesh_is_checked_once_and_stubs_cannot_satisfy_a_requirement(self):
        game = Mock()
        rows = {"/Game/A": row(), "/Game/Stub": dict(row(), role="stub")}
        data = render()
        leaf = Obj(EdgeLength=-1, NumTris=2, TriIndices=[0, 1], NumVerts=1, Vertices=[1])
        data.NaniteResources = Obj(NumRootPages=1, NumClusters=1, LoadedPages=[Obj(Clusters=[leaf])],
                                   PageStreamingStates=[1], LoadAllPages=Mock())
        mesh = Obj(RenderData=data, Properties=[], Owner=Obj(Provider=Obj(Versions=None)))
        reader = Mock()
        reader.static_mesh.return_value = nullcontext(mesh)
        game.open_assets.return_value = nullcontext(reader)
        info = validate_meshes(game, "final.utoc", ["/Game/A"], rows, {"/Game/A": 1})
        self.assertEqual(info["staticMeshes"]["/Game/A"]["decodedTriangles"], 2)
        reader.static_mesh.assert_called_once_with("/Game/A", decode_nanite=True)
        with self.assertRaisesRegex(ValueError, "expected at least"):
            _inspect(mesh, 3)
        with self.assertRaisesRegex(ValueError, "not shipped"):
            validate_meshes(game, "final.utoc", ["/Game/A"], rows, {"/Game/Stub": 1})
