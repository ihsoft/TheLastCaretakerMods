"""Guard property selection and the separation of stock and expected data."""

from dataclasses import replace
from pathlib import Path
import struct
import tempfile
import unittest

from . import StockAsset, StockMod
from .paths import REPO
from .properties import _parent_identity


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
        self.edit = StockMod("Example").override(self.asset.package)

    def test_named_export_and_reference_guard(self):
        self.edit.replace("Length", expect=10, value=20)
        with self.assertRaisesRegex(ValueError, "exactly one"):
            self.edit.resolve(self.asset)
        edit = StockMod("Example").override(self.asset.package, export="First")
        edit.require("Ref.Id", "original")
        edit.replace("Length", expect=10, value=20)
        _, result = edit.resolve(self.asset)
        self.assertEqual(result[0]["Properties"]["Length"], 20)
        self.assertEqual(self.asset.objects[0]["Properties"]["Length"], 10)
        self.assertEqual(result[1], self.asset.objects[1])
        self.asset.objects[0]["Properties"]["Ref"]["Id"] = "other"
        with self.assertRaisesRegex(ValueError, "Ref.Id"):
            edit.resolve(self.asset)

    def test_add_uses_the_parent_field_and_preserves_both_originals(self):
        child = dict(Name="Default__Example_C", Flags="RF_Public | RF_ClassDefaultObject",
                     Template=dict(ObjectName="Parent_C'Default__Parent_C'", ObjectPath="/Game/Parent.3"))
        asset = replace(self.asset, objects=[*self.asset.objects, child])
        self.edit.add("Limit", inherited=20, value=60)
        owner, expected = self.edit.resolve(asset)
        self.assertEqual(owner, child["Name"])
        self.assertEqual(expected[-1]["Properties"], {"Limit": 60})
        self.assertNotIn("Properties", child)
        package, name = _parent_identity(child)
        self.assertEqual((package, name), ("/Game/Parent", "Default__Parent_C"))
        parent = replace(asset, package=package, objects=[dict(Name=name, Properties={"Limit": 20})])
        self.edit._check_parent(parent, name)
        base = dict(ObjectName=name, Data=[{"$type": "Example.FloatPropertyData, UAssetAPI",
                                           "Name": "Limit", "Value": 20}])
        target = dict(ObjectName=owner, Data=[])
        self.edit._add_floats(target, base, package)
        self.assertEqual(target["Data"][0]["Value"], 60)
        self.assertEqual(base["Data"][0]["Value"], 20)
        with self.assertRaisesRegex(ValueError, "already serializes"):
            self.edit._add_floats(target, base, package)
        with self.assertRaisesRegex(ValueError, "already defines"):
            self.edit.resolve(replace(asset, objects=expected))
        with self.assertRaisesRegex(ValueError, "one declaration"):
            self.edit.replace("Limit", expect=20, value=60)

    def test_add_rejects_missing_or_changed_inheritance(self):
        self.edit.add("Limit", inherited=20, value=60)
        for props in ({}, {"Limit": 21}, {"Limit": "20"}):
            parent = replace(self.asset, objects=[dict(Name="Base", Properties=props)])
            with self.subTest(props=props), self.assertRaisesRegex(ValueError, "Expected inherited"):
                self.edit._check_parent(parent, "Base")
        with self.assertRaisesRegex(ValueError, "FloatProperty"):
            self.edit._add_floats(dict(ObjectName="Child", Data=[]),
                                  dict(ObjectName="Base", Data=[
                                      {"$type": "IntPropertyData, UAssetAPI", "Name": "Limit", "Value": 20}
                                  ]), "/Game/Base")
        with self.assertRaisesRegex(ValueError, "exactly one"):
            self.edit.resolve(self.asset)

    def test_vector_requires_the_complete_original_and_unique_encoding(self):
        self.edit.replace("Offset", expect=(1, 2, 3), value=(5, 2, 3))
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
