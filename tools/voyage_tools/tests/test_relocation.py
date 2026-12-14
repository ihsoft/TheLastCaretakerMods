"""Regression checks for owned identities and output inventory."""

from pathlib import Path
import unittest

from .. import StockAsset, StockMod


class RelocationTests(unittest.TestCase):
    def setUp(self):
        self.mod = StockMod("Example")
        self.edit = self.mod.relocate("/Game/Parts/BP_A", as_name="BP_B")

    def test_no_property_edit_required_and_external_references_stay_external(self):
        external = dict(ObjectPath="/Game/Other/BP_A.2", ObjectName="BlueprintGeneratedClass'BP_A_C'")
        component = dict(ObjectPath="/Game/Parts/BP_A.7", ObjectName="Mesh'Default__BP_A_C:Body'")
        objects = [
            dict(Name="BP_A_C", Package=self.edit.package, Type="BlueprintGeneratedClass"),
            dict(Name="Default__BP_A_C", Package=self.edit.package, Type="BP_A_C",
                 Flags="RF_ClassDefaultObject", Class="BlueprintGeneratedClass'/Game/Parts/BP_A.BP_A_C'",
                 Properties=dict(Label="BP_A", External=external, Body=component)),
        ]
        asset = StockAsset(self.edit.package, Path("a"), Path("b"), objects, Path("m"))
        owner, result = self.edit.resolve(asset)
        self.assertEqual(owner, "Default__BP_A_C")
        self.assertEqual(result[1]["Name"], "Default__BP_B_C")
        self.assertEqual(result[1]["Class"], "BlueprintGeneratedClass'/Game/Parts/BP_B.BP_B_C'")
        props = result[1]["Properties"]
        self.assertEqual(props["External"], external)
        self.assertEqual(props["Label"], "BP_A")
        self.assertEqual(props["Body"], dict(ObjectPath="/Game/Parts/BP_B.7",
                                             ObjectName="Mesh'Default__BP_B_C:Body'"))
        self.assertEqual(component["ObjectPath"], "/Game/Parts/BP_A.7")

    def test_writer_preserves_name_indices_and_similar_names(self):
        document = dict(FolderName=self.edit.package,
                        NameMap=["BP_A_C", "BP_A_C_Other", self.edit.package, "Default__BP_A_C"],
                        Exports=[dict(ObjectName=n) for n in ("BP_A_C", "Default__BP_A_C", "BP_A_C_Other")])
        self.edit.relocation.rename_document(document)
        self.assertEqual(document["NameMap"], ["BP_B_C", "BP_A_C_Other", "/Game/Parts/BP_B", "Default__BP_B_C"])
        self.assertEqual([obj["ObjectName"] for obj in document["Exports"]],
                         ["BP_B_C", "Default__BP_B_C", "BP_A_C_Other"])

    def test_rejects_ambiguous_or_occupied_names(self):
        for name in ("bp_a", "../BP_B", "/Game/BP_B", "BP_B.uasset"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                StockMod("Example").relocate(self.edit.package, as_name=name)
        with self.assertRaisesRegex(ValueError, "Duplicate output"):
            self.mod.override("/Game/Parts/bp_b")
        with self.assertRaisesRegex(ValueError, "occupied"):
            self.edit.relocation.rename_document(dict(
                FolderName=self.edit.package,
                NameMap=[self.edit.package, "BP_A_C", "Default__BP_A_C", "bp_b_c"]))
