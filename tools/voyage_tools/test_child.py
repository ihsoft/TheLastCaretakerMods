"""Child identity and inheritance must survive the container round trip."""

from copy import deepcopy
import unittest

from . import StockMod


class ChildTests(unittest.TestCase):
    def setUp(self):
        self.mod = StockMod("Example")
        self.edit = self.mod.relocate("/Game/A", as_name="B")
        self.edit.create_child(generator="GenerateExample", require_functions=("Refresh",))
        self.parent = [dict(Name="B_C", Type="BlueprintGeneratedClass"),
                       dict(Name="Default__B_C", Type="B_C")]
        self.objects = [
            dict(Name="A_C", Type="BlueprintGeneratedClass",
                 Super=dict(ObjectName="BlueprintGeneratedClass'B_C'", ObjectPath="/Game/B.0")),
            dict(Name="Default__A_C", Type="A_C", Class="BlueprintGeneratedClass'/Game/A.A_C'",
                 Template=dict(ObjectName="B_C'Default__B_C'", ObjectPath="/Game/B.1"),
                 Properties=dict(RootComponent={})),
            dict(Name="Refresh", Type="Function"),
            dict(Name="SCS", Type="SimpleConstructionScript", Properties={}),
        ]

    def test_child_owns_original_identity_once(self):
        with self.assertRaises(ValueError):
            self.edit.create_child(generator="Again")
        with self.assertRaises(ValueError):
            self.mod.override("/Game/C").create_child(generator="Other")
        self.mod.relocate("/Game/D", as_name="a")
        with self.assertRaisesRegex(ValueError, "Duplicate output"):
            self.mod.verify()

    def test_parent_class_and_template_must_resolve_to_the_right_exports(self):
        verify = self.edit.child.verify
        self.assertEqual(verify(self.objects, self.parent)["package"], "/Game/A")
        for i, key, path in [(0, "Super", "/Game/Other/B.0"), (1, "Template", "/Game/B.0")]:
            objects = deepcopy(self.objects)
            objects[i][key]["ObjectPath"] = path
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "reference"):
                verify(objects, self.parent)

    def test_rejects_local_defaults_active_roots_and_missing_function(self):
        for i, update in [(1, dict(Properties=dict(Length=20))), (2, dict(Type="Object")),
                          (3, dict(Properties=dict(RootNodes=[1])))]:
            objects = deepcopy(self.objects)
            objects[i].update(update)
            with self.subTest(index=i), self.assertRaises(ValueError):
                self.edit.child.verify(objects, self.parent)

    def test_declared_default_must_be_present_on_the_child_with_the_exact_value(self):
        edit = StockMod("Example").relocate("/Game/A", as_name="B")
        edit.create_child(generator="GenerateExample", require_defaults={"Length": 6000.0})
        verify = edit.child.verify
        props = self.objects[1]["Properties"]
        with self.assertRaisesRegex(ValueError, "Expected child default"):
            verify(self.objects, self.parent)
        props["Length"] = 2000.0
        with self.assertRaisesRegex(ValueError, "Expected child default"):
            verify(self.objects, self.parent)
        props["Length"] = 6000.0
        self.assertEqual(verify(self.objects, self.parent)["defaults"], {"Length": 6000.0})
        props["Other"] = 1
        with self.assertRaisesRegex(ValueError, "Unexpected child defaults"):
            verify(self.objects, self.parent)
