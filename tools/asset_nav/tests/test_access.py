"""Regression checks for confusing class selection or detached exports with live fields."""

import json
import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.asset_nav import catalog, access, native, cli
from tools.asset_nav.tests.test_cli import complete
from tools.asset_nav.tests.test_native import mappings


def blueprint(name, **fields):
    return dict(Name=name + "_C", Type="WidgetBlueprintGeneratedClass",
                ClassDefaultObject=dict(ObjectPath=f"/Game/{name}.1"),
                SuperStruct=dict(ObjectPath="/Script/Test", ObjectName="Class'Widget'"),
                Properties=fields)


class AccessTests(unittest.TestCase):
    def setUp(self):
        db = self.db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.entry = dict(Key="Open", Value=dict(ObjectPath="/Game/Panel.0"))
        packages = {
            "Root": complete("Root", blueprint("Root"),
                             dict(Flags="RF_ClassDefaultObject", Properties=dict(ViewClasses=[self.entry]))),
            "Panel": complete("Panel", blueprint("Panel", WidgetTree=dict(ObjectPath="/Game/Panel.2")), {},
                              dict(Type="WidgetTree", Properties=dict(RootWidget=dict(ObjectPath="/Game/Panel.3"))),
                              dict(Name="List", Type="List_C", Class="WidgetBlueprintGeneratedClass'/Game/List.List_C'")),
            "List": complete("List", blueprint("List"), {})}
        catalog.prepare(db, {}, set(packages))
        catalog.scan(db, SimpleNamespace(inspect=packages.get))
        game = SimpleNamespace(root=catalog.REPO, reflection=mappings())
        self.enterContext(patch.object(native, "_identity", return_value={}))
        targets = [("Widget", "ViewClasses", "Class", "Widget"), ("Widget", "Views", "Object", "Widget")]
        with patch.object(native, "registrations", return_value=({}, [], targets, {})):
            native.ensure(db, game, {})
        db.executemany("INSERT INTO class_fields VALUES ('Widget',?,?,?,1)",
                       [("ViewClasses", "Map<Str, Object>", 1), ("Views", "Map<Name, Object>", 2),
                        ("List", "Object", 3)])

    def query(self, *args):
        parsed = cli.arguments(["access", "Root", "List", *args])
        return access.query(self.db, parsed, None, {})

    def test_class_map_needs_an_independent_instance_field_and_a_compatible_target(self):
        result = self.query()
        self.assertEqual(result["liveInstance"], "unknown")
        route, = result["results"]
        self.assertEqual(route["candidate"], 'Root_C.Views["Open"].List')
        selection, child = route["steps"]
        self.assertEqual(selection["selection"]["source"]["ordinal"], 1)
        self.assertEqual(child["match"], "tree-and-name")
        self.assertEqual(child["template"]["treeExports"], [0, 2, 3])
        self.assertFalse(self.query("--depth", "1")["results"])
        self.db.execute("INSERT INTO class_targets VALUES ('Widget','List','Object','Other')")
        self.assertFalse(self.query()["results"])
        self.db.execute("DELETE FROM class_targets WHERE name='List'")
        self.db.execute("UPDATE class_targets SET target='Other' WHERE name='Views'")
        self.assertFalse(self.query()["results"])
        self.db.execute("DELETE FROM class_targets WHERE name='Views'")
        self.assertFalse(self.query()["results"])

    def test_do_not_guess_between_keys_or_use_a_detached_export(self):
        self.db.execute("UPDATE properties SET value=? WHERE key='ViewClasses'",
                        (json.dumps([self.entry, dict(self.entry, Key="OPEN")]),))
        self.assertFalse(self.query()["results"])
        self.db.execute("UPDATE properties SET value=? WHERE key='ViewClasses'",
                        (json.dumps([self.entry, dict(self.entry, Key="Closed")]),))
        self.assertTrue(self.query("--limit", "1")["truncated"])
        self.db.execute("DELETE FROM properties WHERE key='RootWidget'")
        self.assertFalse(self.query()["results"])
