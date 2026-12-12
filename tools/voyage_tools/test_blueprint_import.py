from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .blueprint_import import _accept, _asset_file, pending
from .paths import REPO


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
