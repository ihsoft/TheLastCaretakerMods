"""Check result ordering and provenance at the stock tool boundary."""

from datetime import UTC, datetime
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from .. import BuildRun, Game, extract_stock
from .. import assets
from ..inspection import AssetReader
from ..paths import REPO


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

    def test_retoc_preserves_duplicate_packages_and_rejects_unknown_rows(self):
        row = "Example 00112233445566778899aabb ExportBundleData ../../../Voyage/Content/A B.uasset"
        header = "Example 00112233445566778899aacc ContainerHeader -"
        with patch.object(assets.retoc, "_run", return_value="\n".join([row, header, row])) as run:
            self.assertEqual(assets.retoc.list_packages(self.root, self.root / "Example.utoc"),
                             ["Voyage/Content/A B.uasset"] * 2)
            run.return_value = row + "\nunrecognized row"
            with self.assertRaisesRegex(ValueError, "Unknown container row"):
                assets.retoc.list_packages(self.root, self.root / "Example.utoc")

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

        with patch.object(assets.retoc, "_run", extract), patch.object(Game, "open_assets") as opened:
            reader = opened.return_value.__enter__.return_value
            reader.mapping = self.root / "Example.usmap"
            reader.steam_build_id = "42"
            reader.containers = assets.stock_containers(self.game)
            reader.load.side_effect = lambda package: SimpleNamespace(objects=[dict(Package=package)])
            result = extract_stock(self.game, self.run, packages)
            self.assertEqual([result[p].read_export() for p in packages], [b"A", b"B"])
            for p in packages:
                self.assertEqual(result[p].objects, [dict(Package=p)])
                record = json.loads((result[p].header.parents[2] / "extraction-manifest.json").read_text())
                self.assertEqual(record["steamBuildId"], "42")
                self.assertEqual(record["virtualPath"], assets.virtual_path(p))

    def test_only_selected_mounts_can_supply_a_package(self):
        class Files(dict):
            ContainsKey = dict.__contains__

            @property
            def Values(self):
                return self.values()

        path = assets.virtual_path("/Game/A")
        other = assets.virtual_path("/Game/B")
        stock = SimpleNamespace(Files=Files({path: SimpleNamespace(Path=path, IsUePackage=True)}))
        mod = SimpleNamespace(Files=Files({other: SimpleNamespace(Path=other, IsUePackage=True)}))
        # A provider-wide lookup would silently verify the stock copy instead.
        reader = AssetReader(self.game, stock, [mod], self.root / "Example.usmap", ["Example.utoc"])
        self.assertEqual(reader.inventory(), {other})
        with self.assertRaisesRegex(ValueError, "exactly"):
            reader.load("/Game/A")
        with self.assertRaisesRegex(ValueError, "exactly"):
            reader.inspect(path)
        duplicate = AssetReader(self.game, stock, [stock, stock], reader.mapping, ["A", "B"])
        with self.assertRaisesRegex(ValueError, "exactly"):
            duplicate.load("/Game/A")
