"""Contract for refreshing and accepting editable project DataAssets."""

from contextlib import nullcontext
from copy import deepcopy
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from ..data_import import DataAssetEdits, pending_data_assets, verify_data_assets

ITEM = "/Game/Data/Item"
ORIGINAL = "/Game/Stock/Pilot.Pilot_C"
PILOT = "/Game/Mods/Pilot.Pilot_C"


def row(build="10", owner="DataAsset"):
    return dict(role="unclassified", dataAsset=True, generator=owner, build=build)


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
