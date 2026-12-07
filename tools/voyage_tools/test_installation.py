"""Installation safety and recovery without an installed game."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import DmlMod, InstallOptions, installation
from .archive import Layout, publish_candidate
from .build import BuildRun
from .paths import REPO


class InstallationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=REPO / "Tmp")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.game = root / "common/Game"
        self.target = self.game / "Voyage/Content/Paks/LogicMods"
        self.target.mkdir(parents=True)
        exe = self.game / "Voyage/Binaries/Win64/VoyageSteam-Win64-Shipping.exe"
        exe.parent.mkdir(parents=True)
        exe.touch()
        (root / "appmanifest_1783560.acf").write_text(
            '"AppState" { "appid" "1783560" "installdir" "Game" "buildid" "42" }')
        self.layout = Layout("Example", True, True)
        run = BuildRun(root / "Example", "V2", root)
        run.output.mkdir()
        for name in self.layout.files:
            (run.output / name).write_bytes(name.encode())
        publish_candidate(run, self.layout, [REPO / "tools/voyage_tools"], "42", True)
        self.manifest = run.output / "release-manifest.json"
        self.mod = DmlMod("Example", ini_schema="Example.json")
        self.options = InstallOptions(self.manifest, game_root=self.game, allow_dirty_source=True)
        self.closed = self.enterContext(patch.object(installation, "_require_closed"))
        self.enterContext(patch.object(installation, "REPO", root))

    def test_recovery_includes_ini_and_removes_new_targets(self):
        ini = self.target / "Example.ini"
        ini.write_bytes(b"custom")
        original = installation._contents

        def fail_after_install(path):
            if path.name == "Example.pak" and ini.read_bytes() == b"Example.ini":
                raise OSError("readback failed")
            return original(path)

        with patch.object(installation, "_contents", fail_after_install), self.assertRaisesRegex(OSError, "readback"):
            self.mod.validate_release(self.options).install()
        self.assertEqual(list(self.target.iterdir()), [ini])
        self.assertEqual(ini.read_bytes(), b"custom")

    def test_retained_pair_and_complete_ini_replacement(self):
        for name in self.layout.files:
            (self.manifest.parent / name).unlink()
        release = self.mod.validate_release(self.options)
        self.assertEqual(release.summary()["status"], "validated")
        self.assertFalse(list(self.target.iterdir()))
        self.closed.assert_not_called()
        (self.target / "Example.ini").write_bytes(b"custom")
        release.install()
        for name in self.layout.files:
            self.assertEqual((self.target / name).read_bytes(), name.encode())

    def test_game_rechecked_after_backup_and_corrupt_zip_rejected(self):
        self.closed.side_effect = [None, RuntimeError("game running")]
        with self.assertRaisesRegex(RuntimeError, "game running"):
            self.mod.validate_release(self.options).install()
        (self.manifest.parent / "Example-V2.zip").write_bytes(b"broken")
        with self.assertRaisesRegex(ValueError, "ZIP identity"):
            self.mod.validate_release(self.options).install()
        self.assertFalse(list(self.target.iterdir()))

    def test_build_change_between_validation_and_install_stops_before_writes(self):
        release = self.mod.validate_release(self.options)
        acf = self.game.parents[1] / "appmanifest_1783560.acf"
        acf.write_text(acf.read_text().replace('"42"', '"43"'))
        with self.assertRaisesRegex(ValueError, "Steam build changed"):
            release.install()
        self.assertFalse(list(self.target.iterdir()))
