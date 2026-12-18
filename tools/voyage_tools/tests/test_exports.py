"""Exercise path ownership and lossy format boundaries without Blender or a game."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from .. import export_materials, export_model, exporters
from ..paths import REPO, ToolPaths


class ExportTests(unittest.TestCase):
    def setUp(self):
        base = REPO / "Tmp/VoyageTools"
        base.mkdir(parents=True, exist_ok=True)
        self.root = Path(self.enterContext(TemporaryDirectory(dir=base)))
        self.enterContext(patch.object(exporters, "REPO", self.root))
        paths = ToolPaths(self.root, {"blender": Path(__file__)})
        self.enterContext(patch.object(ToolPaths, "load", return_value=paths))
        self.enterContext(patch.object(exporters, "published_exporter",
                                       side_effect=AssertionError("unexpected native setup")))

    def test_every_format_protects_existing_results_and_sibling_evidence(self):
        for name in ("MI.glb", "MI.png", "MI.materialpack.zip", "Set.materialbundle.zip"):
            for suffix in ("", ".evidence"):
                with self.subTest(output=name, existing=suffix):
                    target = self.root / "Tmp" / ("existing" + suffix) / name
                    sentinel = target.with_name(name + suffix)
                    sentinel.parent.mkdir(parents=True, exist_ok=True)
                    sentinel.write_text("original")
                    with self.assertRaises(FileExistsError):
                        export_materials("/Game/MI", target, "BakeReconstructed")
                    self.assertEqual(sentinel.read_text(), "original")

    def test_normalized_destination_cannot_escape_export_roots(self):
        for export in (export_model, export_materials):
            with self.assertRaisesRegex(ValueError, "Tmp"):
                export("/Game/A", self.root / "Tmp/../mods/A.glb", "PbrApproximation")
        self.assertFalse((self.root / "mods").exists())

    def test_package_identity_and_archive_name_are_distinct_constraints(self):
        for packages, name in ((["/Game/A", "/game/a"], "samples.glb"),
                               (["/Game/A", "/Plugin/a"], "set.materialbundle.zip"),
                               (["/Game/A", "/Game/B"], "A.materialpack.zip"),
                               (["/Game/A"], "B.materialpack.zip"),
                               (["/Game/A.A"], "samples.png")):
            with self.subTest(packages=packages, name=name), self.assertRaises(ValueError):
                export_materials(packages, self.root / "Tmp" / name, "PbrApproximation")

    def test_bundle_cannot_silently_discard_requested_source_textures(self):
        with self.assertRaisesRegex(ValueError, "profile"):
            export_materials("/Game/A", self.root / "Tmp/set.materialbundle.zip", "BakeReconstructed",
                             profile="Reconstructable")
