"""Effective serialized values and boundaries of the AssetNav property index."""

import sqlite3
from types import SimpleNamespace
import unittest

from tools.asset_nav import catalog, properties as props
from tools.voyage_tools.inspection import PackageInspection


def ref(path):
    return {"ObjectPath": path}


class PropertyTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.packages = {
            "Base": {
                1: dict(Name="Base_C", ClassDefaultObject=ref("/Game/Base.4"),
                        SuperStruct=ref("/Script/Voyage")),
                4: dict(Name="Default__Base_C", Flags="RF_ClassDefaultObject",
                        Class="BlueprintGeneratedClass'/Game/Base.Base_C'",
                        Properties=dict(Visible=True, Choice="base", Slots=[{"a/b": 12}])),
            },
            "Child": {
                0: dict(Name="Child_C", ClassDefaultObject=ref("/Game/Child.1"),
                        Super=ref("/Game/Base.1")),
                1: dict(Name="Default__Child_C", Flags="RF_ClassDefaultObject",
                        Class="BlueprintGeneratedClass'/Game/Child.Child_C'",
                        Properties=dict(Choice="child")),
            },
            "Owner": {
                2: dict(Name="FromClass", Class="BlueprintGeneratedClass'/Game/Child.Child_C'"),
                3: dict(Name="Overridden", Template=ref("/Game/Child.1"),
                        Properties=dict(Visible=False, Choice=None, Slots=[])),
                5: dict(Name="Nested", Template=ref("/Game/Owner.3")),
                7: dict(Name="Broken", Template=ref("/Game/Base.2"),
                        Class="BlueprintGeneratedClass'/Game/Child.Child_C'"),
                8: dict(Name="CycleA", Template=ref("/Game/Owner.9")),
                9: dict(Name="CycleB", Template=ref("/Game/Owner.8"), Properties=dict(Visible=0)),
            },
        }
        catalog.prepare(self.db, {"schema": 4}, set(self.packages))
        catalog.scan(self.db, self)

    def inspect(self, path):
        exports = self.packages[path]
        return PackageInspection("/Game/" + path, max(exports) + 1, exports, (), 0)

    def query(self, action, names, **kwargs):
        args = dict(action=action, names=names, type=None, value=None, limit=10, local=False,
                    overrides=False, full=False, export=None, object=None, cdo=False)
        return props.query(self.db, SimpleNamespace(**(args | kwargs)))

    def test_duplicate_slot_names_report_both_trees_without_guessing(self):
        for ordinal, tree in ((2, "Widget"), (3, "Widget_C")):
            key, = self.db.execute("""UPDATE objects SET name='Slot',type='CanvasPanelSlot'
                WHERE src=(SELECT id FROM packages WHERE name='/Game/Owner') AND ordinal=? RETURNING id""",
                                   (ordinal,)).fetchone()
            self.db.execute("INSERT INTO properties VALUES (?, 'Content', json_object('ObjectName',?))",
                            (key, f"{tree}:WidgetTree.Lines"))
        with self.assertRaises(ValueError) as error:
            self.query("get", ["Owner", "Choice"], object="Slot")
        for clue in ("#2 Slot", "#3 Slot", "Widget:WidgetTree", "Widget_C:WidgetTree", "--export"):
            self.assertIn(clue, str(error.exception))

    def test_class_default_super_and_instance_template_preserve_provenance(self):
        result = self.query("get", ["Owner", "Visible"], object="FromClass")
        self.assertEqual(result["declarations"], [{"depth": 2, "value": True}])
        self.assertEqual([node["via"] for node in result["chain"]], ["class-default", "super-default", "native"])
        result = self.query("get", ["Owner", "Choice"], export=5)
        self.assertEqual(result["origin"], "inherited")
        self.assertEqual([d["value"] for d in result["declarations"]], [None, "child", "base"])
        self.assertEqual(result["chain"][1]["ordinal"], 3)

    def test_value_filter_cannot_bypass_an_override_or_confuse_false_with_zero(self):
        result = self.query("search", ["Visible"], value="false")
        self.assertEqual([(r["ordinal"], r["origin"]) for r in result["results"]],
                         [(3, "override"), (5, "inherited")])
        self.assertEqual(self.query("search", ["Visible"], value="true")["total"], 3)
        self.assertEqual(self.query("search", ["Choice"], overrides=True)["total"], 2)
        self.assertEqual(self.query("search", ["Choice"], local=True, value="null")["total"], 1)

    def test_missing_template_and_cycle_stop_without_fabricating_a_value(self):
        broken = self.query("get", ["Owner", "Choice"], export=7)
        self.assertFalse(broken["found"])
        self.assertEqual(broken["stoppedAt"], "missing-template")
        cycle = self.query("get", ["Owner", "Choice"], export=8)
        self.assertFalse(cycle["found"])
        self.assertEqual(cycle["stoppedAt"], "cycle")

    def test_numeric_spelling_does_not_change_matches_or_coerce_other_json_types(self):
        self.db.execute("UPDATE packages SET status='partial' WHERE path='Base'")
        self.packages["Base"][4]["Properties"].update(
            Bandwidth=1000000.0, Nested={"items": [0.0, True]}, Exact=9007199254740993)
        catalog.scan(self.db, self, retry=True)
        for value in ("1000000", "1000000.0", "1e6"):
            self.assertEqual(self.query("search", ["Bandwidth"], value=value)["total"], 5)
        for field, value in (("Bandwidth", '"1000000"'), ("Exact", "9007199254740992.0"),
                             ("Nested", '{"items":[false,true]}'), ("Nested", '{"items":[0,1]}')):
            self.assertEqual(self.query("search", [field], value=value)["total"], 0)
        self.assertEqual(self.query("search", ["Nested"], value='{"items":[0,true]}')["total"], 5)

    def test_replaced_array_does_not_inherit_a_missing_element(self):
        field = "/Properties/Slots/0/a~1b"
        result = self.query("get", ["Owner", field], export=3)
        self.assertFalse(result["found"])
        self.assertTrue(result["declarations"][0]["missingMember"])
        self.assertEqual(self.query("search", [field], value="12")["total"], 3)

    def test_retry_relinks_descendants_and_removes_obsolete_fields(self):
        self.db.execute("UPDATE packages SET status='partial' WHERE path='Child'")
        self.packages["Child"][1]["Properties"] = {}
        catalog.scan(self.db, self, retry=True)
        self.assertEqual(self.query("search", ["Choice"], value="child")["total"], 0)
        result = self.query("get", ["Owner", "Choice"], export=2)
        self.assertEqual(result["declarations"], [{"depth": 2, "value": "base"}])
