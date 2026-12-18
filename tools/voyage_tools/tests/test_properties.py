"""Guard property selection and the separation of stock and expected data."""

from dataclasses import replace
from pathlib import Path
import struct
import tempfile
import unittest

from .. import StockAsset, StockMod
from ..paths import REPO
from ..properties import AssetEdits


class OverrideTests(unittest.TestCase):
    def setUp(self):
        parent = REPO / "Tmp" / "VoyageTools"
        parent.mkdir(parents=True, exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=parent, prefix="test-properties-")
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        self.asset = StockAsset("/Game/Example", folder / "x.uasset", folder / "x.uexp", [
            dict(Name="First", Properties=dict(Length=10, Ref=dict(Id="original"))),
            dict(Name="Second", Properties=dict(Length=10, Offset=dict(X=1, Y=2, Z=3))),
        ], folder / "example.usmap")
        self.target = folder / "stage/Example"
        self.edit = AssetEdits(self.asset.package)

    def test_named_export_and_reference_guard(self):
        self.edit.replace("Length", 20)
        with self.assertRaisesRegex(ValueError, "exactly one"):
            self.edit.resolve(self.asset)
        edit = AssetEdits(self.asset.package, export="First")
        edit.precondition("Ref.Id", "original")
        edit.replace("Length", 20)
        _, result = edit.resolve(self.asset)
        self.assertEqual(result[0]["Properties"]["Length"], 20)
        self.assertEqual(self.asset.objects[0]["Properties"]["Length"], 10)
        self.assertEqual(result[1], self.asset.objects[1])
        self.asset.objects[0]["Properties"]["Ref"]["Id"] = "other"
        with self.assertRaisesRegex(ValueError, "Ref.Id"):
            edit.resolve(self.asset)

    def test_component_edits_follow_the_scs_template_reference(self):
        objects = []
        for name, template in (("Socket", "CustomTemplate"), ("Spare", "Socket_GEN_VARIABLE")):
            index = len(objects)
            objects.append(dict(Type="View", Name=template, Properties={"Length": 10},
                                Outer={"ObjectName": "BlueprintGeneratedClass'Example_C'"}))
            objects.append(dict(Type="SCS_Node", Properties=dict(InternalVariableName=name,
                                ComponentTemplate=dict(ObjectPath=f"/Game/Example.{index}",
                                                       ObjectName=f"View'Example_C:{template}'"))))
        asset = replace(self.asset, objects=objects)
        for name, length in (("Socket", 60), ("Spare", 30)):
            component = self.edit.component(name)
            component.precondition("Length", 10)
            component.replace("Length", length)
        _, expected = self.edit.resolve(asset)
        self.assertEqual([expected[i]["Properties"]["Length"] for i in (0, 2)], [60, 30])
        objects[0]["Properties"]["Length"] = 20
        with self.assertRaisesRegex(ValueError, "Length"):
            self.edit.resolve(asset)
        objects[0]["Properties"]["Length"] = 10
        node = objects[1]
        with self.assertRaisesRegex(ValueError, "found 2"):
            self.edit.resolve(replace(asset, objects=[*objects, node]))
        with self.assertRaisesRegex(ValueError, "found 0"):
            self.edit.resolve(replace(asset, objects=objects[:1]))
        for path in ("/Game/Other.0", "/Game/Example.99", "/Game/Example.2"):
            node["Properties"]["ComponentTemplate"]["ObjectPath"] = path
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "template reference"):
                self.edit.resolve(asset)

    def test_optional_comparisons_and_equal_target(self):
        for op, bound, passes in ((">", 9, True), (">", 10, False),
                                  ("<", 11, True), ("<", 10, False),
                                  ("==", 10, True), ("==", 9, False),
                                  (">=", 10, True), ("<=", 10, True)):
            with self.subTest(op=op, bound=bound):
                edit = AssetEdits(self.asset.package, export="First")
                edit.precondition("Length", op, bound)
                edit.replace("Length", 10)
                if passes:
                    self.assertEqual(edit.resolve(self.asset)[1], self.asset.objects)
                else:
                    with self.assertRaisesRegex(ValueError, "Precondition failed"):
                        edit.resolve(self.asset)
        edit = AssetEdits(self.asset.package, export="First")
        edit.replace("Length", 9)
        self.assertEqual(edit.resolve(self.asset)[1][0]["Properties"]["Length"], 9)

    def test_inherited_replacement_uses_the_effective_value(self):
        def cdo(name, parent, **props):
            return dict(Name=f"Default__{name}_C", Flags="RF_ClassDefaultObject",
                        Template=dict(ObjectName=f"{parent}_C'Default__{parent}_C'",
                                      ObjectPath=f"/Game/{parent}.0"), Properties=props)

        child = cdo("Example", "Parent")
        asset = replace(self.asset, objects=[child])
        parent = cdo("Parent", "Base")
        base = cdo("Base", "Native")
        ancestors = {"/Game/Parent": replace(asset, objects=[parent]),
                     "/Game/Base": replace(asset, objects=[base])}
        self.edit.precondition("Limit", "<=", 6000)
        self.edit.replace("Limit", 6000)
        for initial in (2000, 3000, 6000, 7000):
            base["Properties"]["Limit"] = initial
            with self.subTest(initial=initial):
                if initial > 6000:
                    with self.assertRaisesRegex(ValueError, "7000 <= 6000"):
                        self.edit.resolve(asset, load_parent=ancestors.__getitem__)
                else:
                    _, result, fields = self.edit._resolved(asset, ancestors.__getitem__)
                    if initial == 6000:
                        self.assertEqual(result, asset.objects)
                        self.assertEqual(fields, [])
                    else:
                        self.assertEqual(result[0]["Properties"]["Limit"], 6000)
                        self.assertEqual(fields[0].parent, ("/Game/Base", base["Name"]))
                self.assertEqual(child["Properties"], {})
                self.assertEqual(base["Properties"]["Limit"], initial)
        child["Properties"]["Limit"] = 3000
        self.assertEqual(self.edit.resolve(asset)[1][0]["Properties"]["Limit"], 6000)
        del child["Properties"]["Limit"], base["Properties"]["Limit"]
        parent["Template"] = child["Template"]
        with self.assertRaisesRegex(ValueError, "Cyclic"):
            self.edit.resolve(asset, load_parent=ancestors.__getitem__)

    def test_cooked_edits_require_local_vectors_even_on_components(self):
        edit = StockMod("Example").override(self.asset.package, export="First")
        for target in (edit, edit.component("Socket")):
            with self.assertRaisesRegex(ValueError, "local XYZ vector"):
                target.replace("Length", 10)

        edit = StockMod("Example").override(self.asset.package)
        edit.replace("Offset", (1, 2, 3))
        child = dict(Name="Default__Example_C", Flags="RF_ClassDefaultObject", Properties={})
        with self.assertRaisesRegex(ValueError, "local vectors.*Offset"):
            edit.write(replace(self.asset, objects=[child]), self.target, self.target.parent)
        self.assertFalse(self.target.parent.exists())

    def test_cooked_vector_can_check_an_inherited_limit_without_writing_it(self):
        child = dict(Name="Default__Example_C", Flags="RF_ClassDefaultObject",
                     Template=dict(ObjectName="Base_C'Default__Base_C'", ObjectPath="/Game/Base.0"),
                     Properties=dict(Offset=dict(X=1, Y=2, Z=3)))
        base = dict(Name="Default__Base_C", Properties=dict(Limit=10))
        edit = StockMod("Example").override(self.asset.package)
        edit.precondition("Limit", "<", 11)
        edit.replace("Offset", (2, 3, 4))
        asset = replace(self.asset, objects=[child])
        parents = {"/Game/Base": replace(self.asset, objects=[base])}
        _, expected = edit.resolve(asset, load_parent=parents.__getitem__)
        self.assertEqual(expected[0]["Properties"], dict(Offset=dict(X=2, Y=3, Z=4)))
        base["Properties"]["Limit"] = 11
        with self.assertRaisesRegex(ValueError, "Precondition failed"):
            edit.resolve(asset, load_parent=parents.__getitem__)

    def test_vector_requires_the_complete_original_and_unique_encoding(self):
        self.edit = StockMod("Example").override(self.asset.package)
        self.edit.precondition("Offset", (1, 2, 3))
        self.edit.replace("Offset", (5, 2, 3))
        blob = struct.pack("<3d", 1, 2, 3)
        self.asset.header.write_bytes(b"header")
        for invalid in [b"", blob * 2]:
            self.asset.export.write_bytes(invalid)
            with self.assertRaisesRegex(ValueError, "one serialized vector"):
                self.edit.write(self.asset, self.target, self.target.parent)
        self.asset.export.write_bytes(b"prefix" + blob + b"tail")
        bad = replace(self.asset, objects=[dict(Name="Second", Properties=dict(Offset=dict(X=1, Y=2, Z=4)))])
        with self.assertRaisesRegex(ValueError, "Offset"):
            self.edit.write(bad, self.target, self.target.parent)
        self.edit.write(self.asset, self.target, self.target.parent)
        self.assertEqual(self.target.with_suffix(".uexp").read_bytes(),
                         b"prefix" + struct.pack("<3d", 5, 2, 3) + b"tail")
        self.assertEqual(self.asset.export.read_bytes(), b"prefix" + blob + b"tail")
