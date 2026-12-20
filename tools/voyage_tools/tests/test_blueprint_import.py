import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from .. import blueprint_import
from ..blueprint_import import _NativeRefresh, _accept, _asset_file, _import_edits, pending
from ..native_stubs import NativeStubs
from ..paths import REPO
from ..properties import Replacement


class ImportEditTests(unittest.TestCase):
    def test_planning_accepts_both_scs_guid_spellings_without_changing_stock(self):
        for key in ("VariableGuid", "VariableGUID"):
            fields = {key: "1234abcd-11223344-55667788-99aabbcc"}
            self.assertEqual(blueprint_import._component_guid(fields), fields[key])
            self.assertEqual(list(fields), [key])
        for fields in ({}, dict(VariableGuid="A", VariableGUID="B")):
            with self.assertRaisesRegex(ValueError, "component GUID"):
                blueprint_import._component_guid(fields)

    def test_tagged_import_preserves_guid_and_collision_values_across_reader_spellings(self):
        def view(key, guid, response):
            return blueprint_import._import_view([
                dict(Type="SCS_Node", Properties={key: guid}),
                dict(Type="PrimitiveComponent", Properties=dict(BodyInstance=dict(
                    CollisionResponses=dict(ResponseArray=[dict(Channel="Pawn", Response=response)])))),
            ])
        expected = view("VariableGUID", "A", "ECollisionResponse::ECR_Ignore")
        self.assertEqual(expected, view("VariableGuid", "A", "ECR_Ignore"))
        self.assertNotEqual(expected, view("VariableGuid", "B", "ECR_Ignore"))
        self.assertNotEqual(expected, view("VariableGuid", "A", "ECR_Block"))

    def test_history_distinguishes_inherited_defaults_scs_and_native_fields(self):
        objects = {"Default__A_C": dict(kind="default"), "Template": dict(kind="template"),
                   "Cable": dict(kind="native")}
        nodes = [dict(template="Template", name="Socket", guid="1234abcd-11223344-55667788-99aabbcc")]
        changes = [
            Replacement("Default__A_C", "Length", 20, 60, ("/Game/Base", "Default__Base_C")),
            Replacement("Template", "Length", 30, 60, None),
            Replacement("Cable", "Offset", (1, 2, 3), (4, 5, 6), None),
        ]
        self.assertEqual(json.loads(_import_edits(changes, objects, nodes)), dict(schema=1, edits=[
            dict(owner=dict(kind="classDefaults"), property="Length", before=20, after=60,
                 inheritedFrom="/Game/Base"),
            dict(owner=dict(kind="component", name="Socket", guid="1234ABCD112233445566778899AABBCC"),
                 property="Length", before=30, after=60),
            dict(owner=dict(kind="native", name="Cable"), property="Offset", before=[1, 2, 3], after=[4, 5, 6]),
        ]))
        self.assertFalse(_import_edits([], objects, nodes))


class NativeRefreshTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=REPO / "Tmp")
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.project = self.work / "Project/Voyage.uproject"
        self.module = self.project.parent / "EditorSupport/Source/Voyage"
        self.module.mkdir(parents=True)
        (self.module / "Voyage.Build.cs").touch()
        self.header = self.module / "VoyageStubs.h"
        self.source = self.module / "Voyage.cpp"
        self.edits = ["/Game/A", "/Game/B"]

    def stage(self, build):
        update = _NativeRefresh.pending(self.project, build, self.edits)
        with patch.object(NativeStubs, "from_import", return_value=NativeStubs("header", "source")):
            update.stage(self.project, SimpleNamespace(reflection=None), {}, {})
        return update

    def test_current_pair_survives_checkout_and_only_depends_on_import_identities_and_build(self):
        self.stage("10")
        self.header.write_bytes(self.header.read_bytes().replace(b"\n", b"\r\n"))
        self.assertIsNone(_NativeRefresh.pending(self.project, "10", self.edits[::-1]))
        self.assertIsNotNone(_NativeRefresh.pending(self.project, "11", self.edits))
        self.assertIsNotNone(_NativeRefresh.pending(self.project, "10", ["/Game/B"]))
        self.source.unlink()
        self.assertIsNotNone(_NativeRefresh.pending(self.project, "10", self.edits))

    def test_author_sources_are_not_adopted_even_if_one_generated_file_survives(self):
        self.stage("10")
        self.source.write_text("authored", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "handwritten"):
            _NativeRefresh.pending(self.project, "11", self.edits)
        self.header.unlink()
        self.assertIsNone(_NativeRefresh.pending(self.project, "11", self.edits))
        self.assertEqual(self.source.read_bytes(), b"authored")

    def test_repair_precedes_first_editor_load_and_failure_leaves_project_intact(self):
        self.stage("10")
        original = self.header.read_bytes()
        copy = self.work / "Copy/Voyage.uproject"
        for path in self.module.iterdir():
            target = copy.parent / path.relative_to(self.project.parent)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(path.read_bytes())
        native = _NativeRefresh.pending(copy, "11", self.edits)

        def load(project, engine, work):
            staged = project.parent / self.header.relative_to(self.project.parent)
            self.assertTrue(staged.read_bytes().endswith(b"updated"))
            raise RuntimeError("editor refused module")

        mod = SimpleNamespace(project_file=self.project)
        game = SimpleNamespace(steam_build_id="11", reflection=None)
        with patch.object(blueprint_import, "plan_import", return_value=({}, {})), \
                patch.object(NativeStubs, "from_import", return_value=NativeStubs("updated", "source")), \
                patch.object(blueprint_import, "catalog", side_effect=load), \
                self.assertRaisesRegex(RuntimeError, "editor refused"):
            blueprint_import.refresh_inputs(mod, copy, None, game, self.edits, self.work, native=native)
        self.assertEqual(self.header.read_bytes(), original)

    def test_native_files_roll_back_with_assets_on_a_concurrent_edit(self):
        self.stage("10")
        original = self.header.read_bytes()
        self.source.unlink()
        update = _NativeRefresh.pending(self.project, "11", self.edits)
        generated = self.work / "New/Voyage.uproject"
        for relative in update.previous:
            target = generated.parent / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"new")
        for project in (self.project, generated):
            path = _asset_file(project, "/Game/A")
            path.parent.mkdir(parents=True)
            path.write_bytes(b"concurrent" if project == self.project else b"generated")
        with self.assertRaisesRegex(RuntimeError, "Concurrent"):
            _accept(self.project, generated, ["/Game/A"], {}, self.work, update)
        self.assertEqual(self.header.read_bytes(), original)
        self.assertFalse(self.source.exists())
        self.assertEqual(_asset_file(self.project, "/Game/A").read_bytes(), b"concurrent")


class BlueprintImportTests(unittest.TestCase):
    def setUp(self):
        self.build = "10"
        self.edits = ["/Game/A", "/Game/B"]
        self.rows = {
            "/Game/A": dict(build="10", role="unclassified", blueprint=True, dependencies='["/Game/Parent"]'),
            "/Game/B": dict(build="10", role="unclassified", blueprint=True, dependencies="[]"),
            "/Game/Parent": dict(build="10", role="stub", blueprint=True, dependencies='["/Game/Table"]'),
            "/Game/Table": dict(build="10", role="stub", blueprint=False),
            "/Game/Extra": dict(build="", role="unclassified", blueprint=True),
        }

    def test_updates_only_missing_or_outdated_sources(self):
        self.assertEqual(pending({}, self.build, self.edits), set(self.edits))
        self.assertFalse(pending(self.rows, self.build, self.edits))
        del self.rows["/Game/Table"]
        self.rows["/Game/B"]["build"] = "9"
        self.assertEqual(pending(self.rows, self.build, self.edits), {"/Game/B", "/Game/Table"})
        self.build = "11"
        self.assertEqual(pending(self.rows, self.build, self.edits), {*self.edits, "/Game/Parent", "/Game/Table"})

    def test_unmarked_inputs_cannot_be_claimed_on_game_update(self):
        self.build = "11"
        for package in ["/Game/A", "/Game/Parent", "/Game/Table"]:
            rows = dict(self.rows)
            rows[package] = dict(rows[package], build="")
            with self.assertRaisesRegex(ValueError, "Unmanaged"):
                pending(rows, self.build, self.edits)

    def test_imported_stubs_cannot_ship_and_overrides_cannot_become_stubs(self):
        with self.assertRaisesRegex(ValueError, "ownership"):
            pending(self.rows, self.build, self.edits[:1])
        self.rows["/Game/Table"]["role"] = "unclassified"
        with self.assertRaisesRegex(ValueError, "role"):
            pending(self.rows, self.build, self.edits)

    def test_partial_refresh_preserves_edits_and_rolls_back_on_conflict(self):
        with TemporaryDirectory(dir=REPO / "Tmp") as tmp:
            root = Path(tmp)
            project, generated = root / "Project/Voyage.uproject", root / "New/Voyage.uproject"
            for package in self.edits:
                path = _asset_file(generated, package)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"import")
            a, b = [_asset_file(project, p) for p in self.edits]
            a.parent.mkdir(parents=True)
            a.write_bytes(b"edited")
            _accept(project, generated, {"/Game/B"}, {}, root)
            self.assertEqual(a.read_bytes(), b"edited")
            before = {a: a.read_bytes(), b: b.read_bytes()}
            b.write_bytes(b"concurrent")
            with self.assertRaisesRegex(RuntimeError, "Concurrent"):
                _accept(project, generated, self.edits, before, root)
            self.assertEqual(a.read_bytes(), b"edited")
            self.assertEqual(b.read_bytes(), b"concurrent")
            self.assertEqual((root / "previous/Content/A.uasset").read_bytes(), b"edited")
