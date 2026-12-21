"""Check identity across extraction and the manifest's independent Steam read."""

from datetime import UTC, datetime
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from .. import BuildCheck, BuildRun, Game, verify_container
from ..paths import REPO
from ..release import package_release, pack_stage


class ReleaseTests(unittest.TestCase):
    def test_producer_requires_exact_reader_inventory_without_retoc(self):
        from .. import container

        with tempfile.TemporaryDirectory(dir=REPO / "Tmp") as folder:
            run = BuildRun(Path(folder) / "Example", "V1", Path(folder))
            source = run.stage / "Voyage/Content/A.uasset"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"header")
            source.with_suffix(".uexp").write_bytes(b"body")

            def encode(engine, game, stage, output, work, *args):
                work.mkdir()
                output.write_bytes(b"toc")
                output.with_suffix(".ucas").write_bytes(b"data")
                return dict(chunks=2, bytesRead=7)

            with (patch.object(container, "engine_slot"),
                  patch.object(container.iostore, "encode", side_effect=encode),
                  patch.object(container, "inventory", return_value={"Voyage/Content/B.uasset"}),
                  patch("tools.voyage_tools.retoc._run", side_effect=AssertionError("unexpected retoc")),
                  self.assertRaisesRegex(ValueError, "1 missing, 1 unexpected")):
                container.pack(run, object(), ["/Game/A"], engine=Path(folder))

    def test_exact_container_expectation_does_not_hide_duplicates(self):
        with tempfile.TemporaryDirectory(dir=REPO / "Tmp") as folder:
            path = Path(folder) / "Mod.utoc"
            path.write_bytes(b"toc")
            path.with_suffix(".ucas").write_bytes(b"data")
            entries = ["Voyage/Content/A.uasset", "Voyage/Content/B.umap"]
            with (patch("tools.voyage_tools.retoc.verified_packages", return_value=entries),
                  patch("tools.voyage_tools.cli.inspection_output", return_value=path.parent / "report")):
                report = verify_container(path)
                self.assertIsNone(report["packageSetMatches"])
                self.assertTrue(Path(report["reportPath"]).is_file())
                self.assertTrue(verify_container(path, ["/Game/A", "../../../" + entries[1]])["packageSetMatches"])
                with self.assertRaisesRegex(ValueError, "mismatch"):
                    verify_container(path, ["/Game/A"])
                with self.assertRaisesRegex(ValueError, "unique"):
                    verify_container(path, ["/Game/A", *entries])
                entries.append(entries[0])
                with self.assertRaisesRegex(ValueError, "duplicate"):
                    verify_container(path)

    def test_container_inventory_cannot_hide_an_unrelated_property_change(self):
        parent = REPO / "Tmp" / "VoyageTools"
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent, prefix="test-readback-") as folder:
            run = BuildRun(Path(folder) / "Example", "V1", Path(folder))
            game = Game(Path(folder) / "Game", "42", datetime.now(UTC))
            container = str(run.output / "Example_P.utoc")
            expected = {"/Game/Example": [dict(Properties=dict(Length=20, Keep=2))]}
            with patch("tools.voyage_tools.release.pack", return_value=({}, Path(container))), \
                    patch.object(Game, "open_assets") as opened:
                reader = opened.return_value.__enter__.return_value
                reader.load.return_value.objects = [dict(Properties=dict(Length=20, Keep=3))]
                with self.assertRaisesRegex(ValueError, "Packed properties differ"):
                    pack_stage(run, game, list(expected), expected=expected, engine=Path(folder))

    def test_new_steam_build_cannot_relabel_an_older_stage_even_with_pin_override(self):
        parent = REPO / "Tmp" / "VoyageTools"
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent, prefix="test-release-") as folder:
            run = BuildRun(Path(folder) / "Example", "V1", Path(folder))
            game = Game(Path(folder) / "Alternate Game", "42", datetime.now(UTC))
            check = BuildCheck("41", "42", True)
            run.output.mkdir()
            updated = Game(game.root, "43", game.captured_at_utc)
            with patch.object(Game, "open", return_value=updated) as opened:
                with self.assertRaisesRegex(ValueError, "Steam build 42"):
                    package_release(run, game, check, [],
                                      producer=None, allow_dirty_source=False, validation={})
            self.assertEqual(opened.call_args.kwargs["game_root"], game.root)
            self.assertFalse((run.output / "build-evidence.json").exists())
