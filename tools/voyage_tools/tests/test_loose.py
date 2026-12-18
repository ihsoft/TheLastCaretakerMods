"""Signed package indices and independent cooked readback boundaries."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .. import CookedPackage, read_cooked
from ..loose import CookedExport, CookedImport
from ..paths import REPO


class LoosePackageTests(unittest.TestCase):
    def test_local_outer_and_external_template_have_independent_indices(self):
        package = CookedPackage("/Game/Child", (), (
            CookedImport("/Game/Parent", 0),
            CookedImport("Default__Parent_C", -1),
            CookedImport("Component", -2),
        ), (
            CookedExport("Default__Child_C", 0, 0, {}),
            CookedExport("Component", 1, -3, {}),
            CookedExport("Nested", 2, 0, {}),
        ))
        self.assertEqual(package.reference(package.export("Nested").outer), ("Default__Child_C", "Component"))
        self.assertEqual(package.reference(package.export("Component").template),
                         ("/Game/Parent", "Default__Parent_C", "Component"))
        self.assertEqual(package.reference(0), ())

    def test_ambiguous_names_cycles_and_invalid_indices_fail(self):
        package = CookedPackage("/Game/A", (), (CookedImport("Parent", -1),), (
            CookedExport("Mesh", 2, 0, {}), CookedExport("Mesh", 1, 0, {})))
        for name in ("Mesh", "Missing"):
            with self.assertRaises(ValueError):
                package.export(name)
        for index in (-2, -1, 1, 3):
            with self.assertRaises(ValueError):
                package.reference(index)

    def test_no_fallback_to_another_packages_payload(self):
        with TemporaryDirectory(dir=REPO / "Tmp") as directory:
            header = Path(directory) / "Child.uasset"
            header.touch()
            header.with_name("Parent.uexp").touch()
            with self.assertRaisesRegex(FileNotFoundError, "Child.uexp"):
                read_cooked(header)
            with self.assertRaisesRegex(ValueError, "header"):
                read_cooked(header.with_suffix(".uexp"))
