"""Archive, deployment and settings contracts for project-based mods."""

import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from . import BuildRun, ContentPlugin, DmlMod, PatchMod, UPluginMod
from .archive import Layout, publish_candidate
from .paths import REPO
from .settings import stage_ini


class ProjectReleaseTests(unittest.TestCase):
    def test_layouts_with_and_without_flat_or_sectioned_ini(self):
        for cls in (PatchMod, DmlMod, UPluginMod):
            for mode in ("none", "flat", "sectioned"):
                with self.subTest(cls=cls.__name__, mode=mode), tempfile.TemporaryDirectory(dir=REPO / "Tmp") as tmp:
                    root = Path(tmp)
                    mod = cls("Example", ini_schema="Example.json" if mode == "flat" else None,
                              ini="Defaults/shipped.ini" if mode != "none" else None)
                    layout = mod.layout
                    run = BuildRun(root / mod.name, "V1", root)
                    run.output.mkdir()
                    if layout.settings:
                        (run.mod / "Defaults").mkdir(parents=True)
                        raw = b"[Rules]\r\n[Slot1]\r\nEnable=true\r\n" if mode == "sectioned" else b"Enable=true\r\n"
                        (run.mod / "Defaults/shipped.ini").write_bytes(raw)
                        if mode == "flat":
                            (run.mod / "Settings").mkdir()
                            (run.mod / "Settings/Example.json").write_text(json.dumps({
                                "schemaVersion": 2, "settings": [{"id": "Enable", "type": "boolean", "default": True}]}))
                            (run.mod / "Defaults/shipped.ini").write_bytes(b"Enable=invalid")
                            with self.assertRaisesRegex(ValueError, "Invalid boolean"):
                                stage_ini(run, layout, mod.ini, mod.ini_schema, {})
                            self.assertFalse((run.output / "Example.ini").exists())
                            (run.mod / "Defaults/shipped.ini").write_bytes(raw)
                    for name in layout.payload:
                        (run.output / name).write_bytes(name.encode())
                    if layout.plugin:
                        mod.plugin._stage_descriptor(run)
                    stage_ini(run, layout, mod.ini, mod.ini_schema, {})
                    publish_candidate(run, layout, [REPO / "tools/voyage_tools"], "42", True)
                    manifest = run.output / "release-manifest.json"
                    self.assertEqual(Layout.from_manifest(manifest), layout)
                    self.assertEqual(json.loads(manifest.read_text())["schemaVersion"], 5 if cls == UPluginMod else 4)
                    _, files = layout.validate(manifest, "42", True)
                    with ZipFile(run.output / "Example-V1.zip") as archive:
                        names = set(archive.namelist())
                        if cls == UPluginMod:
                            self.assertIn("Voyage/Mods/ExampleCatalogue/ExampleCatalogue.uplugin", names)
                            self.assertIn("Voyage/Content/Paks/Example.utoc", names)
                        elif cls == DmlMod and mode == "none":
                            self.assertIn("LogicMods/", names)
                            self.assertIn("LogicMods/Example.utoc", names)
                        elif cls == DmlMod:
                            self.assertIn("Voyage/Content/Paks/LogicMods/Example.ini", names)
                        else:
                            self.assertIn("Example_P.utoc", names)
                            self.assertEqual("vortex_override_instructions.json" in names, mode != "none")
                            if mode != "none":
                                instructions = json.loads(archive.read("vortex_override_instructions.json"))
                                self.assertEqual(instructions[-1]["value"], "thelastcaretaker-pakalt")
                                self.assertEqual({x["destination"] for x in instructions[:-1]}, set(files))
                    if layout.settings:
                        self.assertEqual(files["Example.ini"], raw)

    def test_catalogue_can_be_combined_with_a_dml_actor(self):
        layout = DmlMod("Example", plugin=ContentPlugin("Extra")).layout
        self.assertEqual(layout.entry("Example.utoc"), "Voyage/Content/Paks/LogicMods/Example.utoc")
        self.assertEqual(layout.destination("Extra.uplugin"), "Voyage/Mods/Extra/Extra.uplugin")
        self.assertEqual(layout.kind, "root")
