"""DML-specific build contracts independent of Unreal and the installed game."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import BuildRun, DmlMod
from .paths import REPO
from .archive import Layout, publish_candidate
from .settings import IniSettings


class DmlTests(unittest.TestCase):
    def test_schema_adds_the_flat_parser_once_and_finds_mod_owned_defaults(self):
        mod = DmlMod("Example", assets=("Panel",), ini_schema="Capacity.settings.json")
        self.assertEqual(mod.packages, ["/Game/Mods/Example/ModActor", "/Game/Mods/Example/Panel",
                                        "/Game/Mods/Example/Settings/BP_IniFileParser"])
        self.assertEqual(mod.settings.schema, REPO / "mods/Example/Settings/Capacity.settings.json")
        self.assertEqual(mod.settings.ini, REPO / "mods/Example/Assets/Example.ini")
        with self.assertRaisesRegex(ValueError, "unique"):
            DmlMod("Example", ini_schema="Capacity.json", assets=("Settings/BP_IniFileParser",))
        for name in ("../Other.json", "C:/Other.json", "Settings/Other.json", "Bad.ini", ""):
            with self.subTest(name=name), self.assertRaises(ValueError):
                DmlMod("Example", ini_schema=name)

    def test_settings_inputs_are_checked_without_running_the_authoring_validator(self):
        parent = REPO / "Tmp/VoyageTools"
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            settings = IniSettings(Path(tmp) / "Example", "Example.settings.json")
            settings.schema.parent.mkdir(parents=True)
            settings.ini.parent.mkdir()
            with self.assertRaises(FileNotFoundError):
                settings.check_inputs()
            settings.schema.write_text('{"schemaVersion":2,"settings":[]}')
            with self.assertRaises(FileNotFoundError):
                settings.check_inputs()
            settings.ini.write_bytes(b"# Preserve comments\r\n")
            with patch.object(IniSettings, "validate") as validator:
                settings.check_inputs()
                validator.assert_not_called()
            settings.schema.write_text('{"schemaVersion":1}')
            with self.assertRaisesRegex(ValueError, "version 2"):
                settings.check_inputs()

    def test_entry_is_implicit_and_only_owned_packages_are_accepted(self):
        mod = DmlMod("Example", assets=("UI/Panel",), tagged=("ModActor",))
        self.assertEqual(mod.packages, ["/Game/Mods/Example/ModActor", "/Game/Mods/Example/UI/Panel"])
        self.assertEqual(mod.entry_class, "/Game/Mods/Example/ModActor.ModActor_C")
        self.assertEqual(DmlMod("Example").packages, mod.packages[:1])
        for assets in [("modactor",), ("UI/Panel", "ui/panel"), ("../Other",),
                       ("/Game/Stock",), ("UI.uasset",), ("UI//Panel",), "Panel"]:
            with self.subTest(assets=assets), self.assertRaises(ValueError):
                DmlMod("Example", assets=assets)
        with self.assertRaises(ValueError):
            DmlMod("Example", tagged=("Other",))
        with self.assertRaises(ValueError):
            DmlMod("../Other")

    def test_entry_must_be_a_concrete_actor_with_its_own_default_object(self):
        mod = DmlMod("Example")
        entry, = mod.packages
        actor = dict(Name="ModActor_C", Type="BlueprintGeneratedClass", Package=entry,
                     bCooked=True, SuperStruct=dict(ObjectName="Class'Actor'", ObjectPath="/Script/Engine"),
                     ClassDefaultObject=dict(ObjectPath=entry + ".1"))
        cdo = dict(Name="Default__ModActor_C", Type="ModActor_C", Package=entry,
                   Class=f"BlueprintGeneratedClass'{mod.entry_class}'", Flags="RF_ClassDefaultObject")
        mod._check_actor([actor, cdo])
        for change in [dict(ClassFlags="CLASS_Abstract"), dict(bCooked=False),
                       dict(SuperStruct={}), dict(ClassDefaultObject=dict(ObjectPath=entry + ".2"))]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                mod._check_actor([actor | change, cdo])
        with self.assertRaises(ValueError):
            mod._check_actor([actor, cdo | dict(Class="Other")])

    def test_archive_and_manifest_use_the_same_identity_with_or_without_ini(self):
        parent = REPO / "Tmp/VoyageTools"
        parent.mkdir(parents=True, exist_ok=True)
        for settings in (False, True):
            with self.subTest(settings=settings), tempfile.TemporaryDirectory(dir=parent) as tmp:
                root = Path(tmp)
                run = BuildRun(root / "Example", "V1", root)
                run.output.mkdir()
                layout = Layout("Example", True, settings)
                for name in layout.files:
                    (run.output / name).write_bytes(name.encode())
                publish_candidate(run, layout, [REPO / "tools/voyage_tools"], "42", True)
                manifest = run.output / "release-manifest.json"
                version, files = layout.validate(manifest, "42", True)
                self.assertEqual(version, "V1")
                self.assertEqual(files, {name: name.encode() for name in layout.files})
                with self.assertRaisesRegex(ValueError, "inventory"):
                    Layout("Example", True, not settings).validate(manifest, "42", True)

    def test_authoring_checks_stored_float_and_ini_keys(self):
        with tempfile.TemporaryDirectory(dir=REPO / "Tmp") as tmp:
            settings = IniSettings(Path(tmp) / "Example", "Example.json")
            settings.schema.parent.mkdir(parents=True)
            settings.ini.parent.mkdir()
            settings.schema.write_text('{"schemaVersion":2,"settings":[{"id":"Limit","type":"number",'
                                       '"storage":"float","default":1,"minimum":0}]}')
            settings.ini.write_text("Limit=2 # separate distributed default")
            self.assertEqual(settings.validate()["settingsCount"], 1)
            for raw in ("Limit=1e-90", "Limit=nan", "Limit=-1", "Limit=1\nLimit=2", "Other=1"):
                settings.ini.write_text(raw)
                with self.assertRaises(ValueError):
                    settings.validate()
