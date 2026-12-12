import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .blueprint_import import _accept, _asset_file, _import_edits, pending
from .paths import REPO
from .properties import Replacement


class ImportEditTests(unittest.TestCase):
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
