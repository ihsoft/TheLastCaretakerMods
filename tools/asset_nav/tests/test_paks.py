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
        self.contents = {}

    def read(self, path):
        self.opened.append(path)
        text = path.read_text()
        if text == "bad":
            raise ValueError("unreadable PAK")
        entries = [PakEntry(path, name, 1) for name in text.splitlines()]
        return nullcontext(SimpleNamespace(inventory=lambda: entries, mount_point="Voyage/",
                                           read_text=lambda file: self.contents[path, file],
                                           read_bytes=lambda file: self.contents[path, file]))

    def test_ini_retains_order_and_operators_across_providers_and_inventory_refresh(self):
        path = "Voyage/Config/Game.ini"
        self.sidecar.write_text(path)
        self.contents[self.stock, path] = "[Options]\n+Names=Base"
        self.contents[self.sidecar, path] = "[Options]\n; note\n+Names=A=B\n-Names=A\n!Names=ClearArray"
        request = dict(op="pak-search", mod="Example", section="OPTIONS", key="names", file=path, limit=3)
        page = execute(request)
        self.assertEqual((page["total"], page["selectedTotal"], page["truncated"]), (4, 3, True))
        self.assertEqual([(r["operator"], r["value"], r["line"]) for r in page["results"]],
                         [("+", "A=B", 3), ("-", "A", 4), ("!", "ClearArray", 5)])
        self.opened.clear()
        self.assertEqual(execute(request), page)
        self.assertFalse(self.opened)
        # A path-only lookup can refresh first. The old content must still disappear.
        self.sidecar.write_text(path + "\nVoyage/Changed.txt")
        self.contents[self.sidecar, path] = "[Options]\nNames=Changed"
        execute(dict(op="paks", mod="Example"))
        self.assertEqual([r["value"] for r in execute(request)["results"]], ["Changed", "Base"])
        self.assertNotIn(self.stock, self.opened)

    def test_descriptor_commas_json_pointers_and_parse_gaps_are_file_scoped(self):
        good, bad = "Voyage/Mod.uplugin", "Voyage/Broken.json"
        self.sidecar.write_text(good + "\n" + bad)
        self.contents[self.sidecar, good] = r'{"A/B~": [{"Name":"literal,]","Enabled":false,},],}'
        self.contents[self.sidecar, bad] = '{"Name":"lost","Name":"other"}'
        page = execute(dict(op="pak-search", file="Voyage/", text="literal", mod="Example", format="plugin"))
        row, = page["results"]
        self.assertEqual((row["pointer"], row["value"]), ("/A~1B~0/0/Name", "literal,]"))
        self.assertFalse(page["gaps"])
        page = execute(dict(op="pak-search", mod="Example", format="json"))
        self.assertEqual(page["gaps"][0]["path"], bad)
        self.assertEqual(page["coverage"]["unreadableDocuments"], 1)
        self.assertFalse(page["results"])

    def test_localized_text_uses_unicode_and_exact_namespace_and_key(self):
        en, ru = "Game/en/Mod.locres", "Game/ru/Mod.locres"
        self.sidecar.write_text(en + "\n" + ru)
        self.contents[self.sidecar, en] = "Battery"
        self.contents[self.sidecar, ru] = "\u0411\u0430\u0442\u0430\u0440\u0435\u044f"

        def decode(path, data):
            return [dict(namespace=ns, key="Label", value=data) for ns in ("", "Other")]

        with patch("tools.asset_nav.pak_content._localization", side_effect=decode):
            page = execute(dict(op="pak-search", text="\u0411\u0410\u0422", culture="ru", mod="Example", namespace=""))
            self.assertEqual(page["total"], 1)
            row, = page["results"]
            self.assertEqual(row["culture"], "ru")
            translations = execute(dict(op="pak-search", mod="Example", namespace=row["namespace"], key=row["key"]))
            self.assertEqual([r["culture"] for r in translations["results"]], ["en", "ru"])
            self.assertEqual(execute(dict(op="pak-search", mod="Example", namespace="", key="label"))["total"], 0)

    def test_registry_distinguishes_linked_classes_from_primary_id_collisions(self):
        stock = "Voyage/AssetRegistry.bin"
        plugin = "Voyage/Mods/Example/AssetRegistry.bin"
        self.stock.write_text(stock)
        self.sidecar.write_text(plugin)
        obj = "/Game/A.A"
        tags = dict(PrimaryAssetType="Item", PrimaryAssetName="Shared")
        blueprint = dict(PackageName="/Game/A", ObjectPath=obj, AssetClass="Blueprint",
                         TagsAndValues=dict(tags, GeneratedClass=f"BlueprintGeneratedClass'{obj}_C'"))
        generated = dict(blueprint, ObjectPath=obj + "_C", AssetClass="BlueprintGeneratedClass", TagsAndValues=tags)
        self.contents[self.stock, stock] = [blueprint, generated]
        self.contents[self.sidecar, plugin] = [dict(blueprint, ObjectPath="/Game/B.B", PackageName="/Game/B",
                                                   AssetClass="VoyageItem", TagsAndValues=tags)]
        with patch("tools.asset_nav.registry._decode", side_effect=lambda path, data: data):
            page = execute(dict(op="registry", primary="item:shared"))
            self.assertEqual(page["total"], 2)
            self.assertEqual(page["coverage"]["primaryConflicts"], 0)
            self.assertEqual(page["results"][1]["generatedClassOf"], obj)
            page = execute(dict(op="registry", conflicts=True, asset_class="VoyageItem", limit=1, full=True))
            row, = page["results"]
            self.assertEqual((row["path"], row["primaryId"], row["tags"]), (plugin, "Item:Shared", tags))
            self.assertEqual(row["conflictingObjects"], [obj, "/Game/B.B"])
            self.assertEqual(row["packageProviders"], [])
            self.assertEqual(page["gaps"][0]["source"], "packages")
            # The suffix alone cannot justify collapsing two registrations.
            self.stock.write_text(stock + "\nVoyage/Other.txt")
            self.contents[self.stock, stock] = [dict(blueprint, TagsAndValues=tags), generated]
            self.assertEqual(execute(dict(op="registry"))["coverage"]["primaryConflicts"], 1)

    def test_registry_refresh_excludes_failed_files_and_retries_without_stale_records(self):
        path = "Voyage/AssetRegistry.bin"
        self.stock.write_text(path)
        self.contents[self.stock, path] = b"example"
        row = dict(PackageName="/Game/One", ObjectPath="/Game/One.One", AssetClass="VoyageItem",
                   TagsAndValues=dict(PrimaryAssetType="Item"))
        with patch("tools.asset_nav.registry._decode", side_effect=[[row], ValueError("bad registry"), []]):
            self.assertIsNone(execute(dict(op="registry"))["results"][0]["primaryId"])
            self.stock.write_text(path + "\nVoyage/OldAssetRegistry.bin")
            execute(dict(op="paks"))
            failed = execute(dict(op="registry"))
            self.assertEqual((failed["total"], failed["gaps"][0]["path"]), (0, path))
            retry = execute(dict(op="registry"))
            self.assertEqual((retry["gaps"], retry["registries"][0]["entries"]), ([], 0))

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
