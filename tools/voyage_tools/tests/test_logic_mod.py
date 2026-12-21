"""LogicMod build contracts independent of Unreal and the installed game."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from .. import BuildRun, LogicMod
from ..project_mod import project_packages
from ..paths import REPO
from ..archive import ArchiveLayoutMismatch, Layout, publish_candidate
from ..settings import IniSettings


class LogicModTests(unittest.TestCase):
    def test_schema_finds_mod_owned_defaults(self):
        mod = LogicMod("Example", ini="Assets/Example.ini", ini_schema="Capacity.settings.json")
        self.assertEqual(mod.settings.schema, REPO / "mods/Example/Settings/Capacity.settings.json")
        self.assertEqual(mod.settings.ini, REPO / "mods/Example/Assets/Example.ini")
        for source in (None, True, "../Other.ini", "C:/Other.ini", "Settings/Other.json"):
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, "mod-relative"):
                LogicMod("Example", ini=source, ini_schema="Capacity.settings.json")
        for name in ("../Other.json", "C:/Other.json", "Settings/Other.json", "Bad.ini", ""):
            with self.subTest(name=name), self.assertRaises(ValueError):
                LogicMod("Example", ini="Assets/Example.ini", ini_schema=name)

    def test_settings_inputs_are_checked_without_running_the_authoring_validator(self):
        parent = REPO / "Tmp/VoyageTools"
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            settings = IniSettings(Path(tmp) / "Example", "Example.settings.json", Path("Assets/Example.ini"))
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

    def test_discover_project_packages_across_directories_and_exclude_stubs(self):
        with tempfile.TemporaryDirectory(dir=REPO / "Tmp") as tmp:
            root = Path(tmp)
            rows = {}
            for path, role in [("Mods/Example/ModActor", "unclassified"), ("Data/New", "unclassified"),
                               ("Input/Action", "stub")]:
                file = root / (path + ".uasset")
                file.parent.mkdir(parents=True)
                file.touch()
                rows["/Game/" + path] = {"role": role}
            self.assertEqual(project_packages(root, rows), ["/Game/Data/New", "/Game/Mods/Example/ModActor"])
            del rows["/Game/Data/New"]
            with self.assertRaisesRegex(ValueError, "missing"):
                project_packages(root, rows)
        with self.assertRaises(ValueError):
            LogicMod("../Other")

    def test_entry_must_be_a_concrete_actor_with_its_own_default_object(self):
        mod = LogicMod("Example")
        entry = mod.entry
        actor = dict(Name="ModActor_C", Type="BlueprintGeneratedClass", Package=entry,
                     bCooked=True, SuperStruct=dict(ObjectName="Class'Actor'", ObjectPath="/Script/Engine"),
                     ClassDefaultObject=dict(ObjectPath=entry + ".1"))
        cdo = dict(Name="Default__ModActor_C", Type="ModActor_C", Package=entry,
                   Class=f"BlueprintGeneratedClass'{mod.entry_class}'", Flags="RF_ClassDefaultObject")
        mod._check_actor([actor, cdo])
        parent = "/Game/Mods/Example/Base"
        superclass = dict(ObjectName="BlueprintGeneratedClass'Base_C'", ObjectPath=parent + ".0")
        base = dict(Package=parent, Name="Base_C", Type="BlueprintGeneratedClass",
                    SuperStruct=actor["SuperStruct"])
        mod._check_actor([actor | dict(SuperStruct=superclass), cdo], [parent], lambda _: [base])
        mod._check_actor([actor | dict(SuperStruct=None, Super=superclass), cdo], [parent], lambda _: [base])
        with self.assertRaisesRegex(ValueError, "ancestry"):
            mod._check_actor([actor | dict(SuperStruct=superclass), cdo], [parent],
                             lambda _: [base | dict(SuperStruct=superclass)])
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
                with self.assertRaises(ArchiveLayoutMismatch):
                    Layout("Example", True, not settings).validate(manifest, "42", True)

    def test_authoring_checks_stored_float_and_ini_keys(self):
        with tempfile.TemporaryDirectory(dir=REPO / "Tmp") as tmp:
            settings = IniSettings(Path(tmp) / "Example", "Example.json", Path("Assets/Example.ini"))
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
