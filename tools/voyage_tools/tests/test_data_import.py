"""Contract for refreshing and accepting editable project DataAssets."""

from contextlib import nullcontext
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from ..data_import import DataAssetEdits, pending_data_assets, verify_data_assets
from .. import declarations, editor_reflection, project_import, project_mod
from ..item_stubs import ItemProfile, _render, _template_defaults
from ..native_defaults import ITEM_FIELDS, for_classes
from ..reflection import Mappings

ITEM = "/Game/Data/Item"
ORIGINAL = "/Game/Stock/Pilot.Pilot_C"
PILOT = "/Game/Mods/Pilot.Pilot_C"
TARGETS = [("VoyageItem", "CraftingLocationGenerator", "Object", "VoyageCraftingLocationGenerator"),
           ("VoyageItem", "CraftingLocationValidator", "Object", "VoyageCraftingLocationValidator")]


def row(build="10", owner="DataAsset"):
    return dict(role="unclassified", dataAsset=True, generator=owner, build=build)


class ItemProfileTests(unittest.TestCase):
    @patch.object(editor_reflection, "instanced_targets", return_value=TARGETS)
    @patch.object(editor_reflection, "declarations", return_value=([], []))
    def test_missing_item_and_graph_headers_share_ownership_through_source_refresh(self, evidence, targets):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(project_mod, "REPO", root))
        project = root / "mods/Test/Project/Voyage.uproject"
        module = project.parent / declarations.HEADER.parent
        module.mkdir(parents=True)
        (module / "Voyage.Build.cs").touch()
        project.touch()
        (project.parent / declarations.PROFILE).write_text(json.dumps(
            dict(schema=1, members=["VoyageItemCable"])))
        mod = project_mod.PatchMod(project)
        mod.import_data_asset(ITEM)
        game = Mock(steam_build_id="27464364", reflection=Mappings.for_build("27464364"))
        reader = Mock()
        reader.inspect.return_value = SimpleNamespace(status="ok", name=ITEM, exports={
            1: dict(Package=ITEM, Name="Item", Type="VoyageItem")})
        game.open_assets.side_effect = lambda: nullcontext(reader)
        headers = project_import.ProjectDeclarations.plan(project, game, mod._data_imports)
        copies = []

        def check(copy, *args, **kwargs):
            graph = (copy.parent / declarations.HEADER).read_bytes()
            items = (copy.parent / ItemProfile.path).read_bytes()
            self.assertIn(b'#include "VoyageItemMirrors.h"', graph)
            self.assertIn(b'UVoyageItemCable : public UVoyageItem', graph)
            self.assertNotIn(b'class VOYAGE_API UVoyageItem :', graph)
            self.assertIn(b'class VOYAGE_API UVoyageItem :', items)
            copies.append((graph, items))
            return ({ITEM: row(game.steam_build_id)} if len(copies) == 3 else {}), None

        def author(copy, *args):
            check(copy)
            target = copy.parent / "Content/Data/Item.uasset"
            target.parent.mkdir(parents=True)
            target.write_bytes(b"generated")
            (copy.parent / "sources-saved.txt").touch()

        run = SimpleNamespace(scratch=root / "Tmp/Test/run")
        with patch.object(project_mod.ProjectMod, "_inspect_and_cook", side_effect=check), \
                patch.object(project_import, "prepare_data_assets", return_value=({ITEM: {}}, {})), \
                patch("tools.UnrealEditorSupport.project_support.run_in_fresh_project", side_effect=author):
            mod._project_inputs(run, None, game, False, True, (), None, headers)
        self.assertEqual(copies, [copies[0]] * 3)
        self.assertFalse((project.parent / declarations.HEADER).exists())
        self.assertFalse((project.parent / ItemProfile.path).exists())
        reader.inspect.assert_called_once()
        headers.stage(project)
        headers = project_import.ProjectDeclarations.plan(project, game, mod._data_imports)
        self.assertIsNone(headers.graph)
        self.assertIsNone(headers.items)
        reader.inspect.assert_called_once()

    def test_nested_layout_follows_reviewed_build_and_keeps_editor_semantics(self):
        old = Mappings.for_build("27024100")
        game = SimpleNamespace(steam_build_id="27464364", reflection=Mappings.for_build("27464364"))
        new, _ = _render(game.reflection, {"VoyageItem"}, TARGETS, for_classes(game, ITEM_FIELDS.keys()))
        self.assertNotIn("FarProxyMesh", old.types["VoyageItemDropVariation"].properties)
        with self.assertRaisesRegex(ValueError, "Missing ownership flags"):
            _render(old, {"VoyageItem"}, TARGETS)
        self.assertLess(new.index(" RenderAsset{"), new.index(" FarProxyMesh{"))
        self.assertLess(new.index(" FarProxyMesh{"), new.index(" PhysicalMaterialOverride{"))
        self.assertIn("bIsRecyclable = true;", new)
        self.assertIn("bSupportsPlacementWithoutAim = false;", new)
        self.assertEqual(new.count("EditInlineNew"), 2)
        self.assertIn("Instanced) TObjectPtr<UVoyageCraftingLocationGenerator> CraftingLocationGenerator", new)
        self.assertIn("Instanced) TObjectPtr<UVoyageCraftingLocationValidator>", new)
        self.assertNotIn("class VOYAGE_API UPrimaryDataAsset", new)

    def test_instance_type_follows_registration_and_rejects_missing_or_ambiguous_classes(self):
        m = Mappings.for_build("27464364")
        owner, field, _, target = TARGETS[0]
        alternative = (owner, field, "Object", TARGETS[1][3])
        new, _ = _render(m, {"VoyageItem"}, [alternative, TARGETS[1]])
        self.assertIn("TObjectPtr<UVoyageCraftingLocationValidator> CraftingLocationGenerator", new)
        for rows in ([], TARGETS + [alternative], [(owner, field, "Class", target)],
                     [(owner, field, "Object", "MissingClass")]):
            with self.subTest(rows=rows), self.assertRaisesRegex(ValueError, "VoyageItem.CraftingLocationGenerator"):
                _render(m, {"VoyageItem"}, rows)

    def test_owned_template_uses_stock_override_and_resets_removed_overrides(self):
        reader = Mock()
        reader.load.return_value = SimpleNamespace(parent="/Script/Voyage.Placement",
                                                   defaults={"Aim": True, "Unrelated": 10})
        obj = {"Class": "BlueprintGeneratedClass'/Game/BP.BP_C'", "Type": "BP_C", "Name": "BP_C_0",
               "Template": {"ObjectPath": "/Game/BP.3", "ObjectName": "BP_C'Default__BP_C'"}}
        defaults = {"Placement": {"Aim": False, "Enabled": True}}
        templates = {}
        _template_defaults(reader, [obj, obj], defaults, templates)
        reader.load.assert_called_once_with("/Game/BP")
        self.assertEqual(templates["/Game/BP"]["values"], {"Aim": True, "Enabled": True})
        reader.load.return_value.defaults = {}
        templates = {}
        _template_defaults(reader, [obj], defaults, templates)
        self.assertEqual(templates["/Game/BP"]["values"], defaults["Placement"])
        reader.load.return_value.defaults = {"Aim": 1}
        with self.assertRaisesRegex(ValueError, "Unsupported template defaults"):
            _template_defaults(reader, [obj], defaults, {})
        with self.assertRaisesRegex(ValueError, "Unsupported item template"):
            _template_defaults(reader, [dict(obj, Type="Other_C")], defaults, {})
        with self.assertRaisesRegex(ValueError, "Missing item template"):
            _template_defaults(reader, [dict(obj, Template=None)], defaults, {})

    @patch.object(editor_reflection, "instanced_targets", return_value=TARGETS)
    def test_discovery_repair_and_current_build_do_not_require_per_build_extraction(self, targets):
        with TemporaryDirectory() as directory:
            project = Path(directory) / "Voyage.uproject"
            header = project.parent / ItemProfile.path
            header.parent.mkdir(parents=True)
            (header.parent / "Voyage.Build.cs").touch()
            game = Mock(steam_build_id="27464364", reflection=Mappings.for_build("27464364"))
            reader = Mock()
            root = dict(Package=ITEM, Name="Item", Type="VoyageInputContextAsset")
            reader.inspect.return_value = SimpleNamespace(status="ok", name=ITEM, exports={2: root})
            game.open_assets.side_effect = lambda: nullcontext(reader)
            self.assertIsNone(ItemProfile.pending(project, game, [ITEM]))
            game.open_assets.assert_not_called()
            targets.assert_not_called()
            self.assertIsNone(ItemProfile.pending(project, game, [ITEM], importing=True))
            root["Type"] = "VoyageItem"
            profile = ItemProfile.pending(project, game, [ITEM], importing=True)
            profile.stage(project)
            targets.assert_called_once_with(game)
            targets.reset_mock()
            game.open_assets.reset_mock()
            self.assertIsNone(ItemProfile.pending(project, game, [ITEM]))
            game.open_assets.assert_not_called()
            targets.assert_not_called()
            header.write_text("// my own declarations")
            with self.assertRaisesRegex(ValueError, "handwritten"):
                ItemProfile.pending(project, game, [ITEM])


class DataAssetTests(unittest.TestCase):
    def setUp(self):
        self.stock = [dict(Name="Generator", Properties={"MaxRange": 2000}),
                      dict(Name="Item", Package=ITEM, Properties={
                          "DroppedActor": dict(AssetPathName=ORIGINAL, SubPathString="")})]
        self.recipe = DataAssetEdits()
        self.recipe.precondition("DroppedActor", ORIGINAL)
        self.recipe.replace("DroppedActor", PILOT)

    def test_only_declared_change_is_recorded_without_mutating_stock(self):
        expected, history = self.recipe.resolve(ITEM, self.stock)
        self.assertEqual(expected[1]["Properties"]["DroppedActor"]["AssetPathName"], PILOT)
        self.assertEqual(self.stock[1]["Properties"]["DroppedActor"]["AssetPathName"], ORIGINAL)
        self.assertEqual(expected[0], self.stock[0])
        self.assertEqual(json.loads(history)["edits"], [
            dict(owner={"kind": "dataAsset"}, property="DroppedActor", before=ORIGINAL, after=PILOT)])
        edits = DataAssetEdits()
        edits.replace("DroppedActor", ORIGINAL)
        self.assertEqual(edits.resolve(ITEM, self.stock), (self.stock, ""))

    def test_recipe_rejects_changed_stock_unsupported_reference_and_duplicate_edit(self):
        self.stock[1]["Properties"]["DroppedActor"]["AssetPathName"] = PILOT
        with self.assertRaisesRegex(ValueError, "Precondition"):
            self.recipe.resolve(ITEM, self.stock)
        with self.assertRaisesRegex(ValueError, "one declaration"):
            self.recipe.replace("DroppedActor", PILOT)
        other = DataAssetEdits()
        other.replace("DroppedActor", PILOT)
        self.stock[1]["Properties"]["DroppedActor"]["SubPathString"] = "Nested"
        with self.assertRaisesRegex(ValueError, "soft reference"):
            other.resolve(ITEM, self.stock)

    def test_map_redirect_keeps_other_devices_and_requires_the_original_target(self):
        rows = [{"Key": "EDevice::" + key, "Value": {
            "ObjectName": f"InputMappingContext'{key}'", "ObjectPath": f"/Game/Stock/{key}.0"}}
                for key in ("Keyboard", "Gamepad")]
        self.stock[1]["Properties"]["Contexts"] = rows
        edits = DataAssetEdits()
        edits.redirect_map_entry("Contexts", "EDevice::Keyboard",
                                 source="/Game/Stock/Keyboard", destination="/Game/Private/Keyboard")
        expected, history = edits.resolve(ITEM, self.stock)
        actual = expected[1]["Properties"]["Contexts"]
        self.assertEqual(json.loads(history)["edits"][0]["mapKey"], "EDevice::Keyboard")
        self.assertEqual(actual[0]["Value"]["ObjectPath"], "/Game/Private/Keyboard.0")
        self.assertEqual(actual[1], rows[1])
        self.assertEqual(rows[0]["Value"]["ObjectPath"], "/Game/Stock/Keyboard.0")
        rows[0]["Value"]["ObjectPath"] = "/Game/Stock/Revised.0"
        with self.assertRaisesRegex(ValueError, "single reference"):
            edits.resolve(ITEM, self.stock)

    def test_build_refreshes_only_missing_or_stale_sources(self):
        rows = {ITEM: row(), "/Game/Old": row("9")}
        self.assertEqual(pending_data_assets(rows, "10", [*rows, "/Game/New"]), {"/Game/Old", "/Game/New"})
        legacy = {ITEM: row("", "")}
        with self.assertRaisesRegex(ValueError, "adopt_data_assets"):
            pending_data_assets(legacy, "10", [ITEM])
        self.assertEqual(pending_data_assets(legacy, "10", [ITEM], [ITEM]), {ITEM})
        for invalid in (row("9", "StaticMesh"), row("x"), dict(row(), role="stub"), dict(row(), dataAsset=False)):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                pending_data_assets({ITEM: invalid}, "10", [ITEM])

    def test_incomplete_or_changed_owned_exports_block_acceptance(self):
        expected, _ = self.recipe.resolve(ITEM, self.stock)
        reader = Mock()
        actual = SimpleNamespace(status="ok", name=ITEM, exports=dict(enumerate(deepcopy(expected))))
        reader.inspect.return_value = actual
        game = Mock()
        game.open_assets.return_value = nullcontext(reader)
        verify_data_assets(game, "container", {ITEM: expected})
        actual.status = "partial"
        with self.assertRaises(ValueError):
            verify_data_assets(game, "container", {ITEM: expected})
        actual.status = "ok"
        actual.exports[0]["Properties"]["MaxRange"] = 1
        with self.assertRaises(ValueError):
            verify_data_assets(game, "container", {ITEM: expected})
