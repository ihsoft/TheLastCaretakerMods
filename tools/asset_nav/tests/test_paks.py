"""PAK identity, collisions and independent refresh without a package catalog."""

from contextlib import closing, nullcontext
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.asset_nav import catalog, cli, execute, paks
from tools.voyage_tools.paks import PakEntry


class PakTests(unittest.TestCase):
    def setUp(self):
        root = catalog.REPO / "Tmp/tools/AssetNav"
        root.mkdir(parents=True, exist_ok=True)
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(dir=root)))
        self.stock = self.folder / "stock.pak"
        self.stock.write_text("Voyage/Config/Game.ini\nVoyage/Other/Game.ini")
        self.extra = self.folder / "extra.pak"
        self.extra.write_text("voyage/config/game.ini\nVoyage/Mods/Only.ini")
        self.sidecar = self.folder / "Example.pak"
        (self.folder / "mods").mkdir()
        with closing(sqlite3.connect(self.folder / "mods/mod-example.sqlite")) as db, db:
            db.execute("CREATE TABLE source(identity TEXT)")
            info = dict(mod="Example", modContainers=[str(self.sidecar.with_suffix(".utoc"))])
            db.execute("INSERT INTO source VALUES (?)", (json.dumps(info),))
        game = SimpleNamespace(steam_build_id="42", open_paks=self.read)
        self.enterContext(patch.object(catalog.Game, "open", return_value=game))
        self.enterContext(patch.object(catalog, "location", return_value=self.folder))
        self.enterContext(patch.object(paks, "_reader", return_value="test"))
        self.enterContext(patch.object(paks, "stock_chunks", return_value=[self.stock]))
        self.enterContext(patch.object(paks, "open_pak", side_effect=self.read))
        self.enterContext(patch.object(catalog, "stderr"))
        self.opened = []

    def read(self, path):
        self.opened.append(path)
        text = path.read_text()
        if text == "bad":
            raise ValueError("unreadable PAK")
        entries = [PakEntry(path, name, 1) for name in text.splitlines()]
        return nullcontext(SimpleNamespace(inventory=lambda: entries, mount_point="Voyage/"))

    def register(self, name, *paths):
        paks.index_pak(cli.arguments(["index-pak", name, *map(str, paths)]))

    def test_full_mounted_paths_retain_all_owners_before_limiting(self):
        self.sidecar.write_text("Voyage/Config/Game.ini")
        self.register("Other", self.extra)
        self.register("Alias", self.extra)
        row, = execute(dict(op="paks", conflicts=True))["results"]
        self.assertEqual({p["mod"] for p in row["providers"]}, {None, "Other", "Alias", "Example"})
        self.assertTrue(row["override"])
        self.assertEqual(execute(dict(op="paks", overrides=True))["total"], 1)
        self.assertEqual(execute(dict(op="paks", conflicts=True, mod=["Other", "Alias"]))["total"], 0)
        result = cli.query(cli.arguments(["paks", r"Mods\Only", "--mod", "other"]))
        self.assertEqual(result["results"][0]["path"], "Voyage/Mods/Only.ini")
        result = execute(dict(op="paks", all_mods=True, limit=1))
        self.assertEqual((result["total"], result["selectedTotal"], result["truncated"]), (3, 2, True))
        self.assertEqual(execute(dict(op="paks", fragment="Game.ini"))["total"], 2)

    def test_sidecar_appears_changes_fails_and_disappears_without_rescanning_stock(self):
        def query():
            return execute(dict(op="paks", mod="Example", fragment="Mods/"))

        self.assertEqual(query()["missingSidecars"][0]["mod"], "Example")
        self.sidecar.touch()
        self.assertEqual(query()["archives"][-1]["files"], 0)
        self.sidecar.write_text("Voyage/Mods/Old")
        self.assertEqual(query()["total"], 1)
        self.opened.clear()
        query()
        self.assertFalse(self.opened)
        self.sidecar.write_text("Voyage/Mods/NewFile")
        self.assertEqual(query()["results"][0]["path"], "Voyage/Mods/NewFile")
        self.assertEqual(self.opened, [self.sidecar])
        self.sidecar.write_text("bad")
        failed = query()
        self.assertEqual(failed["total"], 0)
        self.assertEqual(failed["gaps"][0]["mod"], "Example")
        self.sidecar.unlink()
        self.assertEqual(query()["total"], 0)

    def test_explicit_registration_rolls_back_and_clear_keeps_automatic_sidecars(self):
        self.sidecar.write_text("Voyage/Mods/Original")
        self.register("Example", self.extra)
        bad = self.folder / "bad.pak"
        bad.write_text("bad")
        with self.assertRaisesRegex(ValueError, "unreadable"):
            self.register("Example", self.sidecar, bad)
        self.assertEqual(execute(dict(op="paks", mod="Example"))["selectedTotal"], 3)
        self.extra.unlink()
        result = execute(dict(op="paks", mod="Example"))
        self.assertEqual(result["gaps"][0]["container"], str(self.extra))
        self.register("Example", "--clear")
        result = execute(dict(op="paks", mod="Example"))
        self.assertEqual((result["selectedTotal"], result["gaps"]), (1, []))
