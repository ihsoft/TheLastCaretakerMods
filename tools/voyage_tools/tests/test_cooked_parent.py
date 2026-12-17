from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from ..build import BuildRun
from ..cooked_parent import CookedParent
from ..paths import REPO
from ..project_mod import PatchMod, project_packages
from ..project_stock import ProjectStock


class CookedParentTests(unittest.TestCase):
    def setUp(self):
        self.edit = CookedParent("/Game/UI/BP_Hud", "/Game/Mods/Example/BP_Parent")

    def test_rename_only_owned_identities_including_optional_ubergraph(self):
        with self.assertRaisesRegex(ValueError, "distinct"):
            CookedParent(self.edit.package, "/Game/Mods/bp_hud")
        exports = ["BP_Hud_C", "Default__BP_Hud_C", "GetState"]
        names = [self.edit.package, *exports, "ExecuteUbergraph_External"]
        self.assertEqual(self.edit.renames(names, exports), {
            self.edit.package: self.edit.destination,
            "BP_Hud_C": "BP_Parent_C", "Default__BP_Hud_C": "Default__BP_Parent_C"})
        name = "ExecuteUbergraph_BP_Hud"
        names.append(name)
        exports.append(name)
        self.assertEqual(self.edit.renames(names, exports)[name], "ExecuteUbergraph_BP_Parent")
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            self.edit.renames(names + ["BP_Parent_C"], exports)

    def test_class_and_default_object_must_both_resolve_to_the_moved_parent(self):
        reader = Mock()
        p = self.edit.destination
        cls, cdo = p + ".BP_Parent_C", p + ".Default__BP_Parent_C"
        reader.blueprint_bases.return_value = cls, cdo
        self.edit.verify(reader)
        for pair in [(cls, cdo.replace("Parent", "Hud")), (cls.replace("Parent", "Hud"), cdo)]:
            reader.blueprint_bases.return_value = pair
            with self.assertRaisesRegex(ValueError, "inherit"):
                self.edit.verify(reader)

    def test_projectless_patch_cannot_own_a_cooked_parent(self):
        with self.assertRaisesRegex(ValueError, "maintained project"):
            PatchMod("Example").inherit(self.edit.package, parent=self.edit.destination)

    def test_map_instances_require_public_nested_objects_with_their_original_templates(self):
        edit = CookedParent("/Game/BP_Truck", "/Game/Mods/BP_Base", preserve_instances=True)
        reader = Mock()
        cls = edit.destination + ".BP_Base_C"
        cdo = edit.destination + ".Default__BP_Base_C"
        reader.blueprint_bases.return_value = cls, cdo
        parent = {"BP_Base_C": ("BlueprintGeneratedClass", "class default"),
                  "Default__BP_Base_C": (cls, "native default"),
                  "Default__BP_Base_C:Camera": ("CameraComponent", "native camera"),
                  "BP_Base_C:Lever.Actor": ("Lever", "lever default")}
        child = {"BP_Truck_C": ("BlueprintGeneratedClass", "class default"),
                 "Default__BP_Truck_C": (edit.package + ".BP_Truck_C", cdo),
                 "Default__BP_Truck_C:Camera": ("CameraComponent", cdo + ":Camera"),
                 "BP_Truck_C:Lever.Actor": ("Lever", cls + ":Lever.Actor")}
        reader.public_exports.side_effect = {edit.destination: parent, edit.package: child}.__getitem__
        edit.verify(reader)
        child["BP_Truck_C:Lever.Actor"] = ("Lever", "lever default")
        with self.assertRaisesRegex(ValueError, "Unexpected template"):
            edit.verify(reader)
        del child["BP_Truck_C:Lever.Actor"]
        with self.assertRaisesRegex(ValueError, "Missing public instance export"):
            edit.verify(reader)
        child["Default__BP_Truck_C:Camera"] = ("SceneComponent", cdo + ":Camera")
        with self.assertRaisesRegex(ValueError, "Unexpected class"):
            edit.verify(reader)
        # A widget without preplaced instances needs only the base class and CDO.
        ordinary = CookedParent(edit.package, edit.destination)
        ordinary.verify(reader)
        self.assertEqual(edit.source_recipe(), ordinary.source_recipe())


class ParentRefreshTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=REPO / "Tmp")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.mod = self.root / "mods/Example"
        self.project = self.mod / "Project/Voyage.uproject"
        self.header = self.project.parent / "Content/Mods/BP_Parent.uasset"
        self.header.parent.mkdir(parents=True)
        self.payload = self.header.with_suffix(".uexp")
        self.project.touch()
        self.edit = CookedParent("/Game/BP_A", "/Game/Mods/BP_Parent")
        self.game = SimpleNamespace(steam_build_id="100")
        self.extract = self.enterContext(patch.object(CookedParent, "extract", side_effect=self.write))
        self.runs = 0

    def write(self, game, work, target):
        target.write_bytes(game.steam_build_id.encode())
        target.with_suffix(".uexp").write_bytes(b"payload" + game.steam_build_id.encode())

    def prepare(self):
        self.runs += 1
        run = BuildRun(self.mod, "V1", self.root / str(self.runs))
        return ProjectStock(run, self.game, self.project, [self.edit])

    def test_missing_pair_or_new_game_refreshes_but_current_project_needs_no_cache(self):
        fresh = self.prepare()
        copy = self.root / "copy/Voyage.uproject"
        copy.parent.mkdir()
        copy.touch()
        fresh.stage_parents(copy)
        self.assertFalse(self.header.exists())
        self.assertEqual((copy.parent / "Content/Mods/BP_Parent.uexp").read_bytes(), b"payload100")
        self.assertEqual(project_packages(copy.parent / "Content", {
            self.edit.destination: {"role": "cookedParent"}}, allow_empty=True), [])
        fresh.accept()
        self.assertEqual(self.header.read_bytes(), b"100")
        self.assertEqual(self.payload.read_bytes(), b"payload100")
        self.assertFalse((self.project.parent / "Intermediate").exists())
        warm = self.prepare()
        self.assertEqual(warm.refreshed, [])
        self.assertEqual(warm.updates, {})
        self.extract.assert_called_once()
        self.payload.unlink()
        self.prepare().accept()
        self.assertEqual(self.payload.read_bytes(), b"payload100")
        self.game.steam_build_id = "101"
        stale = self.prepare()
        self.assertEqual(stale.refreshed, [self.edit.destination])
        self.assertEqual(self.header.read_bytes(), b"100")
        stale.accept()
        self.assertEqual(self.header.read_bytes(), b"101")
        self.assertEqual(self.payload.read_bytes(), b"payload101")

    def test_unowned_or_concurrently_edited_input_cannot_be_replaced(self):
        self.header.write_bytes(b"authored")
        with self.assertRaisesRegex(ValueError, "unmanaged"):
            self.prepare()
        self.extract.assert_not_called()
        self.header.unlink()
        prepared = self.prepare()
        self.payload.write_bytes(b"other edit")
        with self.assertRaisesRegex(RuntimeError, "Concurrent"):
            prepared.accept()
        self.assertFalse(self.header.exists())
        self.assertFalse(prepared.marker.exists())
        self.assertEqual(self.payload.read_bytes(), b"other edit")

    def test_native_declarations_are_accepted_with_parent_and_reused_until_stale(self):
        from ..native_stubs import NativeStubs
        from unittest.mock import MagicMock

        support = self.project.parent / "EditorSupport"
        support.mkdir()
        recipe = support / "InheritedStubs.json"
        recipe.write_text("{}")
        source = support / "Source/Voyage/VoyageInherited.cpp"
        self.game.open_assets = MagicMock()
        self.game.reflection = object()
        generate = self.enterContext(patch("tools.voyage_tools.inherited_stubs.generate",
                                           return_value=NativeStubs("header", "source")))
        first = self.prepare()
        copy = self.root / "copy/Voyage.uproject"
        copy.parent.mkdir()
        copy.touch()
        first.stage_parents(copy)
        self.assertTrue((copy.parent / source.relative_to(self.project.parent)).is_file())
        self.assertFalse(source.exists())
        first.accept()
        self.assertEqual(self.prepare().updates, {})
        generate.assert_called_once()
        source.unlink()
        self.prepare().accept()
        self.assertTrue(source.read_text().endswith("source"))
        recipe.write_text('{"classes":["New"]}')
        pending = self.prepare()
        recipe.write_text('{"classes":["Other"]}')
        with self.assertRaisesRegex(RuntimeError, "Concurrent"):
            pending.accept()
        self.assertNotIn('"New"', first.marker.read_text())
        self.prepare().accept()
        self.assertEqual(generate.call_count, 4)
        self.extract.assert_called_once()
        self.game.steam_build_id = "101"
        generate.side_effect = ValueError("unknown layout")
        with self.assertRaisesRegex(ValueError, "unknown layout"):
            self.prepare()
        self.assertIn("build 100", source.read_text())
        self.assertEqual(self.header.read_bytes(), b"100")
        source.write_text("authored")
        with self.assertRaisesRegex(ValueError, "handwritten"):
            self.prepare()
