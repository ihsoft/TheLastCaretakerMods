"""Offline checks for the stock-session boundary and native argument contract."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from .. import mapping_verification as capture
from ..native import write
from ..paths import REPO


class MappingCaptureTests(unittest.TestCase):
    def setUp(self):
        parent = REPO / "Tmp/VoyageTools"
        parent.mkdir(parents=True, exist_ok=True)
        self.root = Path(self.enterContext(TemporaryDirectory(dir=parent)))
        self.game = Mock(root=self.root, steam_build_id="123")
        self.game.captured_at_utc.isoformat.return_value = "2026-12-17T00:00:00Z"
        self.paks = self.root / "Voyage/Content/Paks"
        self.paks.mkdir(parents=True)

    def test_stock_boundary_before_attach(self):
        for name in ("global.utoc", "pakchunk0-Windows_s1.ucas", "pakchunk2optional-Windows.pak"):
            (self.paks / name).touch()
        self.assertFalse(list(capture.deployed_files(self.root)))
        for name in ("Content/Paks/~mods/extra.pak", "Mods/Example/Example.uplugin",
                     "Binaries/Win64/ue4ss/UE4SS.dll"):
            path = self.root / "Voyage" / name
            path.parent.mkdir(parents=True)
            path.touch()
            with self.assertRaisesRegex(ValueError, "deployed mods"):
                capture.stock_process(self.game)
            path.unlink()

    def test_automatic_resolution_and_changed_session_reject_candidate(self):
        dumper = self.root / "jmap_dumper.exe"
        dumper.touch()
        reader = self.root / "voyage_primary_assets.exe"
        reader.touch()
        proc = Mock(pid=123)
        proc.create_time.return_value = 1

        def run(command, folder, stdout, *args):
            if command[0] == reader:
                self.assertEqual(command[1:], [123, "123", "5.8", 3, 3, 180])
                write(folder / stdout, dict(steamBuildId="123", engineVersion="5.8",
                      reflection=dict(stableSampleCount=3, numElements=10001)))
            else:
                self.assertEqual(command, [dumper, "--pid", 123, "--engine-version", "5.8",
                                           "--all", folder / "Mappings.usmap"])
                proc.is_running.return_value = False

        with (patch.object(capture, "stock_process", return_value=proc),
              patch.object(capture.Game, "open", return_value=self.game),
              patch.object(capture.subprocess, "check_output", return_value="voyage_primary_assets 2"),
              patch.object(capture, "run_native", side_effect=run) as runner,
              self.assertRaisesRegex(ValueError, "session changed")):
            capture.capture(self.game, dumper, self.root)
        self.assertEqual(runner.call_count, 2)
        self.assertFalse(list(self.root.rglob("mapping-manifest.json")))
