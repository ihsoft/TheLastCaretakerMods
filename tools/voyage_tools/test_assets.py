"""Check result ordering and provenance at the stock tool boundary."""

from datetime import UTC, datetime
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import BuildRun, Game, extract_stock
from . import assets
from .paths import REPO


class StockTests(unittest.TestCase):
    def setUp(self):
        parent = REPO / "Tmp" / "VoyageTools"
        parent.mkdir(parents=True, exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=parent, prefix="test-stock-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.game = Game(self.root / "Game Files", "42", datetime.now(UTC))
        self.run = BuildRun(self.root / "mod", "V1", self.root)
        self.run.scratch.mkdir()

    def test_two_packages_are_paired_with_their_own_folder_and_build(self):
        packages = ["/Game/A", "/Game/B"]
        paks = self.game.root / "Voyage/Content/Paks"
        paks.mkdir(parents=True)
        for name in ("global", "pakchunk0-Windows", "Other_P"):
            (paks / f"{name}.utoc").touch()

        def extract(folder, *args):
            self.assertNotIn(paks / "Other_P.utoc", args)
            self.assertIn(paks / "global.utoc", args)
            self.assertIn(paks / "pakchunk0-Windows.utoc", args)
            name = args[args.index("--filter") + 1]
            header = args[-1] / f"Voyage/Content/{name}.uasset"
            header.parent.mkdir(parents=True)
            header.write_bytes(b"header")
            header.with_suffix(".uexp").write_bytes(name.encode())

        with patch.object(assets, "retoc", extract), patch.object(assets, "inspect_asset", return_value=[{}]), \
                patch.object(assets, "mappings", return_value=self.root / "Example.usmap") as mapping:
            result = extract_stock(self.game, self.run, packages)
            mapping.assert_called_once_with("42")
            self.assertEqual([result[p].read_export() for p in packages], [b"A", b"B"])
            for p in packages:
                record = json.loads((result[p].header.parents[2] / "extraction-manifest.json").read_text())
                self.assertEqual(record["steamBuildId"], "42")
                self.assertEqual(record["virtualPath"], assets.virtual_path(p))

    def test_ambiguous_stock_result_fails_before_reading_exports(self):
        with patch.object(assets, "_query", return_value=["Voyage/Content/A.uasset"] * 2):
            with self.assertRaisesRegex(ValueError, "exactly"):
                assets.inspect_asset(self.game, self.root, "/Game/A", self.root / "Example.usmap")
