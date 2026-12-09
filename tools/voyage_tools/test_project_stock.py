from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from .build import BuildRun
from .paths import REPO
from .project_mod import PatchMod
from .project_stock import ProjectStock


class ProjectStockTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=REPO / "Tmp")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.mod = self.root / "mods/Cable"
        self.project = self.mod / "Project/Voyage.uproject"
        self.project.parent.mkdir(parents=True)
        self.project.touch()
        self.game = SimpleNamespace(steam_build_id="100")
        self.edit = Mock(package="/Game/Cable", destination="/Game/Original", child=None)
        self.edit.source_recipe.return_value = {"source": "/Game/Cable", "destination": "/Game/Original"}
        self.edit.write.side_effect = self.write_stock
        self.runs = 0
        extraction = patch(__package__ + ".project_stock.extract_packages",
                           return_value={"/Game/Cable": object()})
        self.extract = extraction.start()
        self.addCleanup(extraction.stop)

    def write_stock(self, asset, target, workspace, *, game):
        workspace.mkdir(parents=True)
        for suffix in (".uasset", ".uexp"):
            target.with_suffix(suffix).write_bytes(game.steam_build_id.encode())
        return [{"Name": "Original"}], [], False

    def prepare(self):
        self.runs += 1
        run = BuildRun(self.mod, "V1", self.root / str(self.runs))
        return ProjectStock(run, self.game, self.project, [self.edit])

    def test_warm_build_leaves_project_untouched_and_stale_stock_refreshes(self):
        first = self.prepare()
        first.accept()
        files = [p for p in self.project.parent.rglob("*") if p.is_file()]
        timestamps = {p: p.stat().st_mtime_ns for p in files}
        warm = self.prepare()
        self.assertEqual(warm.refreshed, [])
        self.assertEqual((warm.run.stage / "Voyage/Content/Original.uexp").read_bytes(), b"100")
        warm.accept()
        self.assertEqual(timestamps, {p: p.stat().st_mtime_ns for p in files})
        self.extract.assert_called_once()

        self.game.steam_build_id = "101"
        update = self.prepare()
        self.assertEqual(update.refreshed, [self.edit.destination])
        # Dropping an unaccepted attempt must preserve the last accepted state.
        self.assertEqual(timestamps, {p: p.stat().st_mtime_ns for p in files})
        self.prepare().accept()
        self.edit.source_recipe.return_value["replace"] = {"Length": [20, 60]}
        self.assertEqual(self.prepare().refreshed, [self.edit.destination])

    def test_missing_or_broken_cache_is_rebuilt_from_stock(self):
        first = self.prepare()
        first.accept()
        cache, = self.project.parent.rglob("*.zip")
        for missing in (True, False):
            if missing:
                cache.unlink()
            else:
                cache.write_bytes(b"broken")
            update = self.prepare()
            self.assertEqual(update.refreshed, [self.edit.destination])
            update.accept()
            self.assertEqual(self.prepare().refreshed, [])

    def test_build_cannot_select_a_maintained_project_by_mod_name(self):
        with self.assertRaisesRegex(ValueError, "explicit .uproject"):
            PatchMod("Cable").copy_project(self.root / "copy")
