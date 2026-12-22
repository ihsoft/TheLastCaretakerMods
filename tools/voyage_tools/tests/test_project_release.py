"""Archive, deployment and settings contracts for project-based mods."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from tools.UnrealEditorSupport.host import EditorHost

from .. import (BuildRun, ContentPlugin, CookedProject, LogicMod, PatchMod, UPluginMod,
                container, localization, plugin)
from ..archive import Layout, publish_candidate
from ..paths import REPO
from ..settings import stage_ini


class ProjectReleaseTests(unittest.TestCase):
    def test_plugin_localization_requires_every_culture_and_only_stages_compiled_files(self):
        with tempfile.TemporaryDirectory(dir=REPO / "Tmp") as directory:
            root = Path(directory)
            run = BuildRun(root / "Example", "V1", root)
            cook = CookedProject(run, root / "Voyage.uproject", root / "UE", ())
            descriptor = root / "ExampleCatalogue.uplugin"
            descriptor.write_text("{}")
            self.assertEqual(localization.localization_files(cook, descriptor), ([], {}))
            self.assertFalse((run.output / "localization").exists())
            descriptor.write_text('{"LocalizationTargets":[{"Name":"Labels"}]}')
            with self.assertRaises(FileNotFoundError) as missing:
                localization.localization_files(cook, descriptor)
            self.assertIn("tools/voyage_tools/docs/localization.md#check-the-target", str(missing.exception.__notes__))
            config = root / "Config/Localization"
            config.mkdir(parents=True)
            gather = config / "Labels_Gather.ini"
            compile_ini = config / "Labels_Compile.ini"
            gather.touch()
            compile_ini.touch()
            output = root / "Content/Localization/Labels"
            (output / "pt-BR").mkdir(parents=True)
            (output / "pt-BR/Labels.archive").write_bytes(b"translation")
            source = {"Text": "Open"}
            manifest = json.dumps({"Namespace": "", "Children": [
                {"Source": source, "Keys": [{"Key": "Action", "Path": "/Game/Panel"}]}]})
            native = json.dumps({"Namespace": "", "Children": [
                {"Key": "Action", "Source": source, "Translation": source}]})

            def gather_and_compile(*args, **kwargs):
                self.assertIn("-run=GatherText", args)
                self.assertIn(f"-config={gather};{compile_ini}", args)
                (output / "en").mkdir(parents=True)
                (output / "Labels.manifest").write_text(manifest)
                (output / "en/Labels.archive").write_text(native)
                (output / "Labels.locmeta").write_bytes(b"metadata")
                (output / "en/Labels.locres").write_bytes(b"text")

            with patch.object(localization, "run_tool", side_effect=gather_and_compile):
                with self.assertRaisesRegex(ValueError, "pt-BR"):
                    localization.localization_files(cook, descriptor)
                report = run.output / "localization/Labels"
                self.assertEqual((report / "Labels.manifest").read_text(), manifest)
                self.assertEqual((report / "en/Labels.archive").read_text(), native)
                with self.assertRaisesRegex(ValueError, "Generated localization"):
                    localization.localization_files(cook, descriptor)
                output.rename(root / "incomplete")
                files, coverage = localization.localization_files(cook, descriptor)
                self.assertEqual(coverage, {"Labels": {"en": "1/1"}})
                self.assertEqual((report / "validation.log").read_text().strip(), "Labels: en 1/1")
                self.assertEqual([path for _, path in files],
                                 ["Localization/Labels/Labels.locmeta", "Localization/Labels/en/Labels.locres"])
                output.rename(root / "complete")
                output.mkdir()
                (output / "Labels_Conflicts.txt").write_text("conflicting keys")
                with self.assertRaisesRegex(ValueError, "Localization conflicts"):
                    localization.localization_files(cook, descriptor)

    def test_translation_errors_name_each_required_key_even_for_shared_text(self):
        with tempfile.TemporaryDirectory(dir=REPO / "Tmp") as directory:
            root = Path(directory)
            manifest = root / "Labels.manifest"
            archive = root / "ru/Labels.archive"
            archive.parent.mkdir()
            keys = [{"Key": key, "Path": "/Game/" + key} for key in ("Item", "Skill", "Button", "Title")]
            keys.append({"Key": "Optional", "Optional": True})
            source = {"Text": "Open"}
            manifest.write_text(json.dumps({"Namespace": "", "Subnamespaces": [
                {"Namespace": "UI", "Children": [{"Source": source, "Keys": keys}]}]}))
            rows = [{"Key": "Item", "Source": source, "Translation": {"Text": "Open"}},
                    {"Key": "Button", "Source": source, "Translation": {"Text": "  "}},
                    {"Key": "Title", "Source": {"Text": "Old"}, "Translation": {"Text": "Старое"}}]
            archive.write_text(json.dumps({"Namespace": "UI", "Children": rows}), encoding="utf-16")
            with self.assertRaises(ValueError) as caught:
                localization._coverage(manifest, [archive], root)
            message = str(caught.exception)
            self.assertEqual((root / "validation.log").read_text(encoding="utf-8").strip(), message)
            self.assertIn("tools/voyage_tools/docs/localization.md#fix-translations", message)
            for expected in ("ru 1/4", "ru/Labels.archive", "namespace='UI'", "source='Open'",
                             "/Game/Skill", "/Game/Button", "/Game/Title", "stale translation", "Old"):
                self.assertIn(expected, message)
            self.assertNotIn("/Game/Item", message)

    def test_localize_keeps_distinct_meanings_of_one_source_and_skips_obsolete_keys(self):
        with tempfile.TemporaryDirectory(dir=REPO / "Tmp") as directory:
            root = Path(directory)
            script = root / "Localize_Gather.ini"
            script.write_text("NativeCulture=en\nCulturesToGenerate=en\nCulturesToGenerate=pt-BR\n")
            manifest = root / "Localize.manifest"
            source = {"Text": "Open"}
            keys = [{"Key": "OpenAction"}, {"Key": "OpenState"}]
            manifest.write_text(json.dumps({"Namespace": "HUD", "Subnamespaces": [
                {"Namespace": "Panel", "Children": [{"Source": source, "Keys": keys}]}]}))
            archives = []
            for culture, action, state in (("en", "Open", "Open"), ("pt-BR", 'Abrir "porta",\nagora', "Aberta")):
                path = root / culture / "Localize.archive"
                path.parent.mkdir()
                path.write_text(json.dumps({"Namespace": "HUD.Panel", "Children": [
                    {"Key": key, "Source": source, "Translation": {"Text": text}}
                    for key, text in (("OpenAction", action), ("OpenState", state), ("Obsolete", "Old"))]}),
                    encoding="utf-16")
                archives.append(path)
            rows, coverage = localization._table_rows(manifest, archives, root, script)
            self.assertEqual(coverage, {"en": "2/2", "pt-BR": "2/2"})
            self.assertEqual(rows, {"native": "en", "cultures": "en,pt-BR",
                                    "en|HUD.Panel|OpenAction": "Open", "en|HUD.Panel|OpenState": "Open",
                                    "pt-BR|HUD.Panel|OpenAction": 'Abrir "porta",\nagora',
                                    "pt-BR|HUD.Panel|OpenState": "Aberta"})
            self.assertIn('"Abrir ""porta"",\\nagora"', localization._table_csv(rows))
            with self.assertRaisesRegex(ValueError, "pt-BR"):
                localization._table_rows(manifest, archives[:1], root, script)

    def test_linux_tools_package_the_windows_registry(self):
        parent = REPO / "Tmp/VoyageTools"
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as directory:
            root = Path(directory)
            run = BuildRun(root / "Example", "V1", root)
            run.output.mkdir()
            cook = CookedProject(run, root / "Voyage.uproject", root / "UE", ("/Game/A",))
            registry = root / "Saved/Cooked/Windows/Voyage/AssetRegistry.bin"
            registry.parent.mkdir(parents=True)
            registry.write_bytes(b"registry")
            dump = run.scratch / "registry-dump"
            dump.mkdir(parents=True)
            (dump / "packages.txt").write_text("/Game/A : 1 item(s)")
            binaries = cook.engine / "Engine/Binaries/Linux"
            with (patch.object(plugin, "current_host", return_value=EditorHost.LINUX),
                  patch.object(plugin.subprocess, "run") as editor,
                  patch.object(container, "current_host", return_value=EditorHost.LINUX),
                  patch.object(container, "run_tool", side_effect=InterruptedError) as pak):
                with self.assertRaises(InterruptedError):
                    ContentPlugin("ExampleCatalogue").stage(cook, run.output / "Example.utoc")
            command = editor.call_args.args[0]
            self.assertEqual(command[0], binaries / "UnrealEditor")
            self.assertIn(f"-Path={registry}", command)
            self.assertEqual(pak.call_args.args[1], binaries / "UnrealPak")

    def test_patch_with_catalogue_keeps_patch_priority_in_paks(self):
        with tempfile.TemporaryDirectory(dir=REPO / "Tmp") as tmp:
            root = Path(tmp)
            mod = PatchMod("Example", plugin=ContentPlugin("ExampleCatalogue"))
            run = BuildRun(root / mod.name, "V1", root)
            run.output.mkdir()
            for name in mod.layout.payload:
                (run.output / name).write_bytes(name.encode())
            mod.plugin._stage_descriptor(run)
            publish_candidate(run, mod.layout, [REPO / "tools/voyage_tools"], "42", True)
            manifest = run.output / "release-manifest.json"
            layout = Layout.from_manifest(manifest)
            self.assertEqual(layout, mod.layout)
            self.assertIn("Voyage/Content/Paks/Example_P.utoc", layout.archive_entries)
            layout.validate(manifest, "42", True)
            self.assertIn("Voyage/Mods/ExampleCatalogue/ExampleCatalogue.uplugin", layout.archive_entries)
            data = json.loads(manifest.read_text())
            del data["installation"]
            manifest.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(Layout.from_manifest(manifest), layout)
            layout.validate(manifest, "42", True)
            with self.assertRaises(ValueError):
                Layout("Example", logic=True, plugin="ExampleCatalogue", plugin_patch=True)
            with self.assertRaises(ValueError):
                Layout("Example", plugin_patch=True)

    def test_layouts_with_and_without_flat_or_sectioned_ini(self):
        for cls in (PatchMod, LogicMod, UPluginMod):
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
                        elif cls == LogicMod and mode == "none":
                            self.assertIn("LogicMods/", names)
                            self.assertIn("LogicMods/Example.utoc", names)
                        elif cls == LogicMod:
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

    def test_catalogue_can_be_combined_with_a_logic_mod(self):
        layout = LogicMod("Example", plugin=ContentPlugin("Extra")).layout
        self.assertEqual(layout.entry("Example.utoc"), "Voyage/Content/Paks/LogicMods/Example.utoc")
        self.assertEqual(layout.destination("Extra.uplugin"), "Voyage/Mods/Extra/Extra.uplugin")
        self.assertEqual(layout.kind, "root")
