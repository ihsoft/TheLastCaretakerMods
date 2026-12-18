"""Installation safety and recovery without an installed game."""

from hashlib import sha256
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from .. import DmlMod, Game, InstallOptions, UPluginMod, ValidatedRelease, installation, installation_status
from .. import archive, recover_installation, retain_release
from ..archive import Layout, publish_candidate
from ..build import BuildRun
from ..paths import REPO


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
        self.mod = DmlMod("Example", ini="Assets/Example.ini", ini_schema="Example.json")
        self.options = InstallOptions(self.manifest, game_root=self.game, allow_dirty_source=True)
        self.closed = self.enterContext(patch.object(installation, "_require_closed"))
        self.enterContext(patch.object(installation, "REPO", root))

    def test_retain_exact_pair_without_installation_or_rebuilding(self):
        root = installation.REPO
        self.enterContext(patch.object(archive, "REPO", root))
        mod = root / "mods/Example"
        mod.mkdir(parents=True)
        version = mod / "version.txt"
        version.write_text("1")
        with self.assertRaisesRegex(ValueError, "version.txt"):
            retain_release(self.manifest, allow_dirty_source=True)
        self.assertFalse((root / "artifacts").exists())
        version.write_text("2")
        data = json.loads(self.manifest.read_bytes())
        self.manifest.write_text(json.dumps(dict(data, dirtySource=True)), encoding="utf-8-sig")
        with self.assertRaisesRegex(ValueError, "dirty"):
            retain_release(self.manifest)
        result = retain_release(self.manifest, allow_dirty_source=True)
        self.assertEqual(result["status"], "retained")
        folder = root / "artifacts/installations/Example-V2"
        pair = {p.name: p.read_bytes() for p in folder.iterdir()}
        self.assertEqual(set(pair), {"Example-V2.zip", "release-manifest.json"})
        for name, content in pair.items():
            self.assertEqual(content, (self.manifest.parent / name).read_bytes())
        self.assertEqual(retain_release(self.manifest, allow_dirty_source=True)["status"], "reused")
        self.manifest.write_bytes(self.manifest.read_bytes() + b"\n")
        with self.assertRaises(FileExistsError):
            retain_release(self.manifest, allow_dirty_source=True)
        self.assertEqual(pair, {p.name: p.read_bytes() for p in folder.iterdir()})
        self.closed.assert_not_called()
        self.assertFalse(list(self.target.iterdir()))

    def _interrupt(self):
        ini = self.target / "Example.ini"
        ini.write_bytes(b"custom")
        release = ValidatedRelease.from_manifest(self.options)
        original = installation._contents

        def fail_after_install(path):
            if path.name == "Example.pak" and ini.read_bytes() == b"Example.ini":
                raise OSError("readback failed")
            return original(path)

        with (patch.object(installation, "_contents", fail_after_install),
              patch.object(installation, "_restore", side_effect=OSError("busy")),
              self.assertRaisesRegex(RuntimeError, "Recovery incomplete")):
            release.install()
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            release.install()
        self.manifest.unlink()
        return next(installation.REPO.glob("Tmp/Example/installations/*/pending-install.json"))

    def test_resume_interrupted_recovery_without_candidate(self):
        transaction = self._interrupt()
        ini = self.target / "Example.ini"
        preview = recover_installation(transaction, game_root=self.game)
        self.assertEqual(preview["restore"], [str(ini)])
        self.assertEqual(len(preview["remove"]), 3)
        self.assertEqual(ini.read_bytes(), b"Example.ini")
        self.closed.side_effect = RuntimeError("game running")
        with self.assertRaisesRegex(RuntimeError, "game running"):
            recover_installation(transaction, game_root=self.game, apply=True)
        self.closed.side_effect = None
        self.assertEqual(ini.read_bytes(), b"Example.ini")
        original = installation._restore

        def interrupt_after_first(*args):
            original(*args)
            raise OSError("second interruption")

        with patch.object(installation, "_restore", interrupt_after_first), self.assertRaisesRegex(OSError, "second"):
            recover_installation(transaction, game_root=self.game, apply=True)
        self.assertEqual(ini.read_bytes(), b"custom")
        self.assertTrue(transaction.is_file())
        recover_installation(transaction, game_root=self.game, apply=True)
        self.assertEqual(list(self.target.iterdir()), [ini])
        self.assertEqual(ini.read_bytes(), b"custom")
        self.assertFalse(transaction.parent.exists())

    def test_recovery_refuses_a_different_build_or_edited_settings(self):
        transaction = self._interrupt()
        manifest = self.game.parents[1] / "appmanifest_1783560.acf"
        original = manifest.read_text()
        manifest.write_text(original.replace('"42"', '"43"'))
        with self.assertRaisesRegex(ValueError, "Steam build"):
            recover_installation(transaction, game_root=self.game, apply=True)
        manifest.write_text(original)
        ini = self.target / "Example.ini"
        ini.write_bytes(b"new personal settings")
        with self.assertRaisesRegex(RuntimeError, "outside"):
            recover_installation(transaction, game_root=self.game, apply=True)
        self.assertEqual(ini.read_bytes(), b"new personal settings")
        self.assertEqual(len(list(self.target.iterdir())), 4)

    def test_check_all_backups_and_ownership_before_any_recovery_writes(self):
        transaction = self._interrupt()
        backup = transaction.parent / "previous-files/Example.ini"
        backup.write_bytes(b"broken")
        with self.assertRaisesRegex(ValueError, "Damaged"):
            recover_installation(transaction, game_root=self.game, apply=True)
        backup.write_bytes(b"custom")
        (self.target / "Example.pak").write_bytes(b"new deployment")
        with self.assertRaisesRegex(RuntimeError, "outside"):
            recover_installation(transaction, game_root=self.game, apply=True)
        self.assertEqual((self.target / "Example.ini").read_bytes(), b"Example.ini")
        self.assertEqual(len(list(self.target.iterdir())), 4)
        self.assertTrue(transaction.is_file())

    def test_candidate_comparison_uses_install_destinations_without_writing(self):
        self.enterContext(patch("tools.voyage_tools.status.game_processes", return_value=[]))
        release = ValidatedRelease.from_manifest(self.options)
        self.assertFalse(release.installation_status()["installation"]["filesMatch"])
        self.closed.assert_not_called()
        self.assertFalse(list(self.target.iterdir()))
        release.install()
        self.assertTrue(release.installation_status()["installation"]["filesMatch"])
        ini = self.target / "Example.ini"
        ini.write_bytes(b"custom")
        result = release.installation_status(summary=True)
        self.assertEqual(result["installation"]["mismatchCount"], 1)
        self.assertNotIn("files", result["installation"])
        self.assertEqual(ini.read_bytes(), b"custom")

    def test_inventory_and_legacy_installation(self):
        game = Game.open(game_root=self.game)
        self.enterContext(patch("tools.voyage_tools.status.game_processes", return_value=[
            dict(pid=123, name="Voyage.exe", executablePath=None)]))
        paks = self.target.parent
        (paks / "pakchunk0-Windows_s1.ucas").touch()
        mod = paks / "Example_P.utoc"
        plugin = self.game / "Voyage/Mods/Catalogue/Catalogue.uplugin"
        plugin.parent.mkdir(parents=True)
        mod.write_bytes(b"example")
        plugin.write_bytes(b"plugin")
        full = installation_status(game)
        self.assertEqual(full["processes"][0]["id"], 123)
        self.assertEqual(full["unscannedSubdirectories"], [str(self.target)])
        self.assertIsNone(full["installation"])
        brief = installation_status(game, summary=True)
        self.assertEqual(brief["topLevelFileCount"], 2)
        self.assertEqual([f["name"] for f in brief["additionalFiles"]], [mod.name])
        self.assertNotIn("files", brief)

        def record(path, kind):
            return dict(kind=kind, name=path.name, destinationPath=str(path), size=path.stat().st_size,
                        installedSha256=sha256(path.read_bytes()).hexdigest().upper())

        descriptor = record(plugin, "content-plugin-descriptor")
        descriptor["installRelativePath"] = plugin.relative_to(self.game).as_posix()
        data = dict(schemaVersion=1, kind="Voyage release installation", status="installed",
                    mod="Example", artifactVersion="test", steamBuildId="42", gameRoot=str(self.game),
                    paksDirectory=str(paks), files=[record(mod, "container"), descriptor])
        manifest = self.manifest.parent / "installed.json"

        def compare(summary=False):
            manifest.write_text(json.dumps(data))
            return installation_status(game, install_manifest=manifest, summary=summary)["installation"]

        stamp = mod.stat().st_mtime_ns
        self.assertTrue(compare()["filesMatch"])
        self.assertEqual(compare(True)["mismatchCount"], 0)
        data["steamBuildId"] = "41"
        result = compare()
        self.assertFalse(result["gameFingerprintMatches"])
        self.assertTrue(result["filesMatch"])
        self.assertEqual(mod.stat().st_mtime_ns, stamp)
        mod.write_bytes(b"changed")
        self.assertEqual(compare()["files"][0]["state"], "different")
        mod.unlink()
        self.assertEqual(compare()["files"][0]["state"], "missing")
        mod.mkdir()
        self.assertEqual(compare()["files"][0]["state"], "unsupported-path")
        for row, key, invalid in [(descriptor, "destinationPath", str(mod)),
                                  (descriptor, "installRelativePath", "../Other"),
                                  (data["files"][0], "name", r"..\outside.utoc"),
                                  (data, "gameRoot", str(self.game.parent))]:
            original = row[key]
            row[key] = invalid
            with self.subTest(key=key), patch("tools.voyage_tools.status._file") as read_file:
                with self.assertRaises(ValueError):
                    compare()
                read_file.assert_not_called()
            row[key] = original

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
        release = installation.ValidatedRelease(Layout.from_manifest(self.manifest), self.options)
        self.assertEqual(release.summary()["status"], "validated")
        self.assertFalse(list(self.target.iterdir()))
        self.closed.assert_not_called()
        legacy = installation.REPO / "Tmp/Example/installations/V1-01234567/install-transaction.json"
        legacy.parent.mkdir(parents=True)
        legacy.write_text(json.dumps(dict(status="rolled-back", gameRoot=str(self.game))))
        (self.target / "Example.ini").write_bytes(b"custom")
        release.install()
        for name in self.layout.files:
            self.assertEqual((self.target / name).read_bytes(), name.encode())

    def test_legacy_layout_and_rejection_of_nonstandard_install_destination(self):
        data = json.loads(self.manifest.read_bytes())
        plan = data.pop("installation")
        self.manifest.write_text(json.dumps(data))
        self.assertEqual(Layout.from_manifest(self.manifest), self.layout)
        plan[0]["installRelativePath"] = "../Other.pak"
        self.manifest.write_text(json.dumps(dict(data, installation=plan)))
        with self.assertRaisesRegex(ValueError, "installation layout"):
            Layout.from_manifest(self.manifest)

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

    def test_plugin_install_and_rollback_span_paks_ini_and_descriptor(self):
        mod = UPluginMod("Example", ini="Assets/Example.ini")
        root = self.manifest.parent.parent / "plugin-candidate"
        root.mkdir()
        run = BuildRun(root / "Example", "V2", root)
        run.output.mkdir()
        for name in mod.layout.files:
            (run.output / name).write_bytes(name.encode())
        descriptor = mod.layout.descriptor
        (run.output / descriptor).write_text('{"CanContainContent":true,"EnabledByDefault":true,'
                                             '"ExplicitlyLoaded":false,"Modules":[]}')
        publish_candidate(run, mod.layout, [REPO / "tools/voyage_tools"], "42", True)
        release = mod.validate_release(InstallOptions(run.output / "release-manifest.json",
                                                      game_root=self.game, allow_dirty_source=True))
        paks = self.target.parent
        ini = paks / "Example.ini"
        ini.write_bytes(b"previous")
        desc = self.game / "Voyage/Mods/ExampleCatalogue" / descriptor
        original = installation._contents

        def fail_on_readback(path):
            if path == paks / "Example.pak" and desc.exists():
                raise OSError("post-descriptor readback")
            return original(path)

        with patch.object(installation, "_contents", fail_on_readback), self.assertRaisesRegex(OSError, "readback"):
            release.install()
        self.assertEqual(ini.read_bytes(), b"previous")
        self.assertFalse(desc.parent.exists())
        self.assertFalse((paks / "Example.pak").exists())
        release.install()
        self.assertEqual(desc.read_bytes(), (run.output / descriptor).read_bytes())
        self.assertEqual(ini.read_bytes(), b"Example.ini")

    def test_shared_patch_installer_recognizes_ini_from_the_archive(self):
        layout = Layout("Example", settings=True)
        root = self.manifest.parent.parent / "patch-candidate"
        run = BuildRun(root / "Example", "V2", root)
        run.output.mkdir(parents=True)
        for name in layout.files:
            (run.output / name).write_bytes(name.encode())
        publish_candidate(run, layout, [REPO / "tools/voyage_tools"], "42", True)
        release = installation.ValidatedRelease.for_patch(
            "Example", InstallOptions(run.output / "release-manifest.json", self.game, True))
        release.install()
        self.assertEqual((self.target.parent / "Example.ini").read_bytes(), b"Example.ini")
