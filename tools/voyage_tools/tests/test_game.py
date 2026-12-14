"""Offline checks for Steam installation identity and the pin policy."""

from contextlib import redirect_stderr
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from .. import BuildCheck, BuildMismatch, BuildOptions, Game, ToolPaths
from ..paths import CONFIG, REPO


class GameTests(unittest.TestCase):
    def setUp(self):
        parent = REPO / "Tmp" / "VoyageTools"
        parent.mkdir(parents=True, exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=parent, prefix="test-game-")
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        (self.repo / CONFIG).write_text("[paths]\ngame_root = 'common/Game Files'", encoding="utf-8")
        self.paths = ToolPaths.load(self.repo)
        self.root = self.repo / "common/Game Files"
        self.paks = self.root / "Voyage/Content/Paks"
        self.paks.mkdir(parents=True)
        exe = self.root / "Voyage/Binaries/Win64/VoyageSteam-Win64-Shipping.exe"
        exe.parent.mkdir(parents=True)
        exe.touch()
        self.acf = self.repo / "appmanifest_1783560.acf"
        self.state = ('"AppState" { "appid" "1783560" "installdir" "Game Files" '
                      '"nested" { "sub" { "buildid" "10" } } "TargetBuildID" "50" "buildid" "42" }')
        self.acf.write_text(self.state, encoding="utf-8-sig")
        self.manifest = self.repo / "game-build.json"
        self.pin = dict(schemaVersion=1, pinnedSteamBuildId="42")
        self.manifest.write_text(json.dumps(self.pin), encoding="utf-8")

    def test_only_installed_build_counts(self):
        self.assertEqual(Game.open(self.paths).steam_build_id, "42")
        for invalid in (self.state.replace('"buildid" "42"', ''), self.state.replace("42", "42x"),
                        self.state.replace("1783560", "1"), self.state.replace("Game Files", "Other"),
                        self.state[:-1], self.state[:-1] + '"buildid" "30" }'):
            self.acf.write_text(invalid, encoding="utf-8")
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                Game.open(self.paths)

    def test_missing_inputs_do_not_fall_back_to_default_installation(self):
        with self.assertRaises(FileNotFoundError):
            Game.open(self.paths, game_root=Path("other"))
        self.assertEqual(Game.open(self.paths).root, self.root)
        self.paks.rmdir()
        with self.assertRaises(FileNotFoundError):
            Game.open(self.paths)
        self.paks.mkdir()
        self.acf.unlink()
        with self.assertRaises(FileNotFoundError):
            Game.open(self.paths)

    def test_bypass_applies_only_to_a_real_mismatch(self):
        game = Game.open(self.paths)
        self.assertEqual(game.check_version(self.repo, ignore_pinned_game_version=True),
                         BuildCheck("42", "42", False))
        self.manifest.write_text(json.dumps(self.pin | {"pinnedSteamBuildId": "41"}), encoding="utf-8")
        with self.assertRaises(BuildMismatch) as error:
            game.check_version(self.repo)
        self.assertEqual((error.exception.pinned, error.exception.actual), ("41", "42"))
        with redirect_stderr(StringIO()) as warning:
            check = game.check_version(self.repo, ignore_pinned_game_version=BuildOptions().ignore_pinned_game_version)
        self.assertEqual(check, BuildCheck("41", "42", True))
        self.assertIn("41", warning.getvalue())
        self.assertIn("42", warning.getvalue())
        for invalid in (None, {}, self.pin | {"extra": 1}, self.pin | {"schemaVersion": True},
                        self.pin | {"pinnedSteamBuildId": "42x"}):
            self.manifest.write_text(json.dumps(invalid), encoding="utf-8")
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                game.check_version(self.repo, ignore_pinned_game_version=True)
        self.manifest.unlink()
        with self.assertRaises(FileNotFoundError):
            game.check_version(self.repo, ignore_pinned_game_version=True)
