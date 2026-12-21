"""Offline coverage for additional project and stock package contracts."""

from contextlib import contextmanager
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from .. import BuildRun, LogicMod, StockAsset
from ..archive import Layout, publish_candidate
from ..assets import stock_path, virtual_path
from ..blueprint_import import source_packages
from ..paths import REPO
from ..project_mod import project_packages
from ..relocation import PackageCopy


class PackageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=REPO / "Tmp")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_world_header_must_match_catalog_and_be_unique(self):
        content = self.root / "Content"
        content.mkdir()
        (content / "Empty.umap").touch()
        world = "/Game/Empty"
        rows = {world: {"role": "unclassified", "class": "/Script/Engine.World"}}
        self.assertEqual(source_packages(self.root / "Voyage.uproject"), [world])
        self.assertEqual(project_packages(content, rows), [world])
        with self.assertRaises(ValueError):
            project_packages(content, {world: {"role": "unclassified"}})
        (content / "Empty.uasset").touch()
        with self.assertRaises(ValueError):
            project_packages(content, rows)

    def test_stock_plugin_is_an_input_only(self):
        self.assertEqual(stock_path("/Example/Materials/PM"), "Voyage/Plugins/Example/Content/Materials/PM.uasset")
        for name in ("/Example/../PM", "//PM", "/Example/PM.uasset"):
            with self.assertRaises(ValueError):
                stock_path(name)
        with self.assertRaises(ValueError):
            virtual_path("/Example/Materials/PM")

    def test_copy_preserves_exports_and_rejects_payload_references(self):
        old, new = "/Game/A/BP_Old", "/Game/B/BP_New"
        header, export = self.root / "old.uasset", self.root / "old.uexp"
        header.write_bytes((old + "\0BP_Old_C\0" + old).encode())
        export.write_bytes(b"BP_Old_C")
        asset = StockAsset(old, header, export, [dict(Package=old, Name="BP_Old_C")], self.root / "map")
        edit = PackageCopy(old, new)
        target = self.root / "new"
        expected, _ = edit.write(asset, target, self.root, game=None)
        self.assertEqual(expected, [dict(Package=new, Name="BP_Old_C")])
        self.assertEqual(asset.objects[0]["Package"], old)
        self.assertEqual(target.with_suffix(".uexp").read_bytes(), export.read_bytes())
        self.assertEqual(target.with_suffix(".uasset").read_bytes().count(new.encode()), 2)
        export.write_bytes(old.encode())
        with self.assertRaises(ValueError):
            asset.copy_package(new, target)
        with self.assertRaises(ValueError):
            PackageCopy(old, new + "_longer")

    def test_alternate_actor_keeps_release_owner(self):
        mod = LogicMod("Example", actor_name="ExampleProbe")
        self.assertEqual(mod.entry, "/Game/Mods/ExampleProbe/ModActor")
        run = BuildRun(self.root / "Example", "V1", self.root)
        run.output.mkdir()
        for name in mod.layout.payload:
            (run.output / name).write_bytes(name.encode())
        publish_candidate(run, mod.layout, [REPO / "tools/voyage_tools"], "42", True)
        manifest = run.output / "release-manifest.json"
        layout = Layout.from_manifest(manifest)
        self.assertEqual(layout, mod.layout)
        self.assertIn("LogicMods/ExampleProbe.utoc", layout.archive_entries)
        layout.validate(manifest, "42", True)
        with self.assertRaises(ValueError):
            LogicMod("Example", actor_name="OtherMod")

    def test_two_ini_variants_share_one_container_preparation(self):
        mod = LogicMod("Example", ini="One.ini")
        run = BuildRun(self.root / "Example", "V1", self.root)
        run.mod.mkdir()
        run.output.mkdir()
        for item in mod.layout.payload:
            (run.output / item).write_bytes(item.encode())
        for name in ("One", "Two"):
            (run.mod / (name + ".ini")).write_text(name)
        calls = []

        @contextmanager
        def prepare(*args, **kwargs):
            calls.append("prepare")
            yield run, None, None, {}, []

        def package(variant, *args, validation, **kwargs):
            for file in mod.layout.payload:
                self.assertEqual((variant.output / file).read_bytes(), file.encode())
            self.assertTrue(Path(validation["container"]).exists())
            return (variant.output / "Example.ini").read_text()

        with patch.object(LogicMod, "_prepare", prepare), patch("tools.voyage_tools.project_mod.package_release", package):
            self.assertEqual(mod.build_variants("A", {"B": "Two.ini"}), {"A": "One", "B": "Two"})
            for bad in ("a", "../B", "scratch", "output", "NUL"):
                with self.assertRaises(ValueError):
                    mod.build_variants("A", {bad: "Two.ini"})
        self.assertEqual(calls, ["prepare"])
