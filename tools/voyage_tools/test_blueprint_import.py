from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from .blueprint_import import _accept, _asset_file, pending, verify_roles
from .native import write
from .paths import REPO


class BlueprintImportTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=REPO / "Tmp")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / "Project/Voyage.uproject"
        self.generated = self.root / "New/Voyage.uproject"
        self.marker = self.project.parent / "BlueprintSources.json"
        self.game = SimpleNamespace(steam_build_id="10")
        self.edits = ["/Game/A", "/Game/B"]
        self.state = dict(schema=1, steamBuildId="10", assets=self.edits, stubs=["/Game/Parent"])
        for package in self.edits + self.state["stubs"]:
            path = _asset_file(self.generated, package)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"import")
        self.a, self.b = [_asset_file(self.project, p) for p in self.edits]
        self.assertTrue(pending(self.project, self.game, self.edits))
        _accept(self.project, self.generated, self.state, {}, self.root, current=False)

    def snapshot(self):
        return {p: p.read_bytes() for p in self.project.parent.rglob("*") if p.is_file()}

    def test_repair_preserves_existing_edits_and_version_change_refreshes(self):
        self.a.write_bytes(b"edited")
        self.assertFalse(pending(self.project, self.game, self.edits))
        self.b.unlink()
        self.assertTrue(pending(self.project, self.game, self.edits))
        changed = _accept(self.project, self.generated, self.state, self.snapshot(), self.root, current=True)
        self.assertEqual(changed, ["Content/B.uasset"])
        self.assertEqual(self.a.read_bytes(), b"edited")
        write(self.marker, dict(self.state, steamBuildId="9"))
        self.assertTrue(pending(self.project, self.game, self.edits))
        _accept(self.project, self.generated, self.state, self.snapshot(), self.root, current=False)
        self.assertFalse(pending(self.project, self.game, self.edits))
        self.assertEqual(self.a.read_bytes(), b"import")
        self.assertEqual((self.root / "previous/Content/A.uasset").read_bytes(), b"edited")

    def test_concurrent_edit_rolls_back_earlier_replacements(self):
        self.a.write_bytes(b"original")
        before = self.snapshot()
        self.b.write_bytes(b"concurrent")
        with self.assertRaisesRegex(RuntimeError, "Concurrent"):
            _accept(self.project, self.generated, self.state, before, self.root, current=False)
        self.assertEqual(self.a.read_bytes(), b"original")
        self.assertEqual(self.b.read_bytes(), b"concurrent")
        self.assertEqual(self.marker.read_bytes(), before[self.marker])

    def test_release_may_add_authored_assets_but_never_import_stubs(self):
        verify_roles(self.project, self.edits + ["/Game/Extra"])
        for packages in [self.edits[:1], self.edits + self.state["stubs"]]:
            with self.assertRaisesRegex(ValueError, "roles"):
                verify_roles(self.project, packages)

    def test_missing_marker_cannot_overwrite_existing_project_assets(self):
        self.marker.unlink()
        self.a.write_bytes(b"edited")
        before = self.snapshot()
        with self.assertRaisesRegex(RuntimeError, "unmanaged"):
            _accept(self.project, self.generated, self.state, {}, self.root, current=False)
        self.assertEqual(self.snapshot(), before)

    def test_stale_marker_cannot_change_ownership(self):
        self.game.steam_build_id = "11"
        with self.assertRaisesRegex(ValueError, "ownership"):
            pending(self.project, self.game, self.edits[:1])
        write(self.marker, dict(self.state, stubs=["/Game/a"]))
        with self.assertRaisesRegex(ValueError, "ownership"):
            pending(self.project, self.game, self.edits)
