"""Contract for refreshing and accepting editable project DataAssets."""

from contextlib import nullcontext
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from ..data_import import DataAssetEdits, pending_data_assets, verify_data_assets
from ..item_stubs import ItemProfile, generate
from ..reflection import Mappings

ITEM = "/Game/Data/Item"
ORIGINAL = "/Game/Stock/Pilot.Pilot_C"
PILOT = "/Game/Mods/Pilot.Pilot_C"


def row(build="10", owner="DataAsset"):
    return dict(role="unclassified", dataAsset=True, generator=owner, build=build)


class ItemProfileTests(unittest.TestCase):
    def test_nested_layout_follows_reviewed_build_and_keeps_editor_semantics(self):
        old = generate(Mappings.for_build("27024100"), {"VoyageItem"})
        new = generate(Mappings.for_build("27464364"), {"VoyageItem"})
        self.assertNotIn("FarProxyMesh", old)
        self.assertLess(new.index(" RenderAsset{"), new.index(" FarProxyMesh{"))
        self.assertLess(new.index(" FarProxyMesh{"), new.index(" PhysicalMaterialOverride{"))
        self.assertIn("bool bIsRecyclable{true}", new)
        self.assertIn("Instanced) TObjectPtr<UVoyageCraftingLocationValidator>", new)
        self.assertNotIn("class VOYAGE_API UPrimaryDataAsset", new)

    def test_discovery_repair_and_current_build_do_not_require_per_build_extraction(self):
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
            self.assertIsNone(ItemProfile.pending(project, game, [ITEM], importing=True))
            root["Type"] = "VoyageItem"
            profile = ItemProfile.pending(project, game, [ITEM], importing=True)
            profile.stage(project)
            game.open_assets.reset_mock()
            self.assertIsNone(ItemProfile.pending(project, game, [ITEM]))
            game.open_assets.assert_not_called()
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
