"""Checkpoint and export coverage contracts for the stock catalog."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sqlite3
import tempfile
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.asset_nav import catalog, cli, execute, graph, native
from tools.voyage_tools.inspection import ExportIssue, PackageInspection


def complete(name, *objects):
    objects = objects or ({},)
    return PackageInspection("/Game/" + name, len(objects), dict(enumerate(objects)), (), 10)


class CommandTests(unittest.TestCase):
    def test_default_build_and_leading_options(self):
        self.assertEqual(cli.arguments([]).action, "build")
        retry = cli.arguments(["--retry", "--limit", "1"])
        self.assertEqual((retry.action, retry.retry, retry.limit), ("build", True, 1))
        users = cli.arguments(["--run", "demo", "users", "A", "--depth", "2"])
        self.assertEqual((users.action, users.run, users.names, users.depth), ("users", "demo", ["A"], 2))

    def test_rejects_options_that_would_be_ignored(self):
        for argv in (["search", "Field", "--cdo"], ["get", "A", "Field", "--limit", "1"],
                     ["build", "--retry", "--rebuild"], ["users", "A", "--depth", "0"]):
            with self.subTest(argv=argv), redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
                cli.arguments(argv)
            self.assertEqual(error.exception.code, 2)


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.paths = {"a", "b", "c", "d"}
        self.source = {"build": "42"}
        self.calls = []
        self.packages = {p: complete(p.upper()) for p in self.paths}
        catalog.prepare(self.db, self.source, self.paths)

    def inspect(self, path):
        self.calls.append(path)
        return self.packages[path]

    @patch.object(catalog, "BATCH", 2)
    def test_interrupt_rolls_back_only_uncommitted_batch(self):
        self.packages["c"] = complete("C", {"AssetPathName": "/Game/A.A"})
        responses = [self.packages[k] for k in "abc"] + [KeyboardInterrupt]
        with patch.object(self, "inspect", side_effect=responses):
            with self.assertRaises(KeyboardInterrupt):
                catalog.scan(self.db, self)
        self.assertEqual(catalog.summary(self.db)["counts"], {"ok": 2, "pending": 2})
        self.assertEqual(graph.graph_counts(self.db)["links"], 0)
        catalog.prepare(self.db, self.source, self.paths)
        catalog.scan(self.db, self)
        self.assertEqual(self.calls, ["c", "d"])
        self.assertEqual(catalog.summary(self.db)["state"], "complete")
        self.assertEqual(graph.graph_counts(self.db)["resolved"], 1)

    def test_retry_replaces_diagnostics_and_preserves_export_ordinals(self):
        self.packages["a"] = PackageInspection("/Game/A", 3, {0: {}, 2: {"AssetPathName": "/Game/B.B"}},
                                               (ExportIssue(1, "ParserException", "bad export"),), 8)
        self.packages["b"] = PackageInspection("/Game/B", 1, {},
                                               (ExportIssue(0, "ParserException", "bad export"),), 0)
        catalog.scan(self.db, self, limit=2)
        self.assertEqual(catalog.summary(self.db)["state"], "incomplete")
        catalog.scan(self.db, self)
        result = catalog.summary(self.db)
        self.assertEqual(result["state"], "partial")
        self.assertEqual(result["counts"], {"partial": 1, "failed": 1, "ok": 2})
        self.assertEqual((result["declaredExports"], result["readableExports"]), (6, 4))
        self.assertEqual(self.db.execute("SELECT path,ordinal FROM issues ORDER BY path").fetchall(),
                         [("a", 1), ("b", 0)])
        self.assertEqual(result["graph"]["links"], 1)
        self.packages["a"] = complete("A", {}, {}, {})
        self.calls.clear()
        catalog.scan(self.db, self, retry=True)
        self.assertEqual(self.calls, ["a", "b"])
        self.assertEqual(graph.graph_counts(self.db)["resolved"], 0)
        self.assertEqual(self.db.execute("SELECT path,ordinal FROM issues").fetchall(), [("b", 0)])

    def test_bounded_retries_finish_pending_work_and_rotate_persistent_errors(self):
        for name in ("a", "b"):
            self.packages[name] = PackageInspection("/Game/" + name, 1, {},
                                                    (ExportIssue(0, "Error", "broken"),), 0)
        for _ in range(6):
            catalog.scan(self.db, self, limit=1, retry=True)
        self.assertEqual(self.calls, list("abcdab"))
        self.assertEqual(catalog.summary(self.db)["counts"], {"ok": 2, "failed": 2})

    def test_refs_use_mount_identity_preserve_evidence_and_ignore_incidental_text(self):
        self.packages["a"] = complete("A", {
            "Properties": {"A/B~": [{"ObjectName": "B", "ObjectPath": "/Game/B.2"},
                                     {"AssetPathName": "/game/b.B_C", "SubPathString": "Component"}]},
            "Class": "BlueprintGeneratedClass'/Game/A.A_C'",
            "Label": "/Game/C.C", "Native": {"ObjectName": "Type", "ObjectPath": "/Script/Engine"},
            "Other": {"AssetPathName": "/Plugin/B.B"}, "Unknown": {"AssetPathName": "/Missing/B.B"},
        })
        self.packages["c"] = PackageInspection("/Plugin/B", 1, {0: {}}, (), 4)
        catalog.scan(self.db, self)
        stats = graph.graph_counts(self.db)
        self.assertEqual((stats["links"], stats["resolved"], stats["unresolved"]), (2, 3, 1))
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            graph.query(self.db, "users", ["B"])
        evidence = graph.query(self.db, "evidence", ["A", "/Game/B"])["results"]
        self.assertEqual(evidence[0]["field"], "/Properties/A~1B~0/0/ObjectPath")
        self.assertEqual(evidence[1]["reference"], "/game/b.B_C:Component")
        self.assertEqual(graph.query(self.db, "unresolved", ["A"])["total"], 1)

    def test_traversal_is_directed_cycle_safe_and_keeps_the_shortest_path(self):
        self.packages["a"] = complete("A", {"Class": "Example'/Game/B.B_C'"})
        self.packages["b"] = complete("B", {"TableId": "/Game/C.C", "AssetPathName": "/Game/A.A"})
        self.packages["c"] = complete("C", {"AssetPathName": "/Game/D.D"})
        catalog.scan(self.db, self)
        users = graph.query(self.db, "users", ["C"], depth=5)
        self.assertEqual([h["source"] for h in users["results"]], ["/Game/B", "/Game/A"])
        self.assertEqual(graph.query(self.db, "refs", ["A"], depth=5, limit=1)["total"], 3)
        self.assertFalse(graph.query(self.db, "path", ["A", "D"], depth=2)["found"])
        self.assertFalse(graph.query(self.db, "path", ["D", "A"], depth=4)["found"])
        self.assertFalse(graph.query(self.db, "path", ["A", "D"], depth=4, kind="soft")["found"])
        chain = graph.query(self.db, "path", ["A", "D"], depth=4)
        self.assertEqual([h["example"]["kind"] for h in chain["hops"]], ["typed", "table", "soft"])

    def test_resume_rejects_different_source_or_inventory_without_wiping_progress(self):
        catalog.scan(self.db, self, limit=1)
        with self.assertRaises(ValueError):
            catalog.prepare(self.db, {"build": "43"}, self.paths)
        with self.assertRaises(ValueError):
            catalog.prepare(self.db, self.source, {"a", "b", "c", "e"})
        self.assertEqual(catalog.summary(self.db)["counts"], {"ok": 1, "pending": 3})


class PublicationTests(unittest.TestCase):
    def setUp(self):
        root = catalog.REPO / "Tmp/tools/AssetNav"
        root.mkdir(parents=True, exist_ok=True)
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(dir=root)))
        self.reader = SimpleNamespace(steam_build_id="42", mapping=self.folder / "example.usmap",
                                      containers=[], cue_commit="original", acl=False, inventory=lambda: {"a", "b"},
                                      inspect=lambda path: complete(path.upper()))
        self.reader.mapping.touch()
        self.game = SimpleNamespace(steam_build_id="42", open_assets=lambda: nullcontext(self.reader))
        self.enterContext(patch.object(catalog.Game, "open", return_value=self.game))
        self.enterContext(patch.object(catalog, "stock_source", return_value=self.reader))
        self.enterContext(patch.object(catalog, "location", return_value=self.folder))
        self.enterContext(patch.object(native, "index", return_value=({"status": "indexed"}, False)))
        self.build()

    def build(self, limit=None, rebuild=False):
        return catalog.build_catalog(self.game, self.folder, limit, False, rebuild=rebuild)

    def names(self):
        return [r["name"] for r in cli.query(cli.arguments(["find", "Game"]))["results"]]

    def test_registration_refresh_without_package_work_updates_the_report(self):
        with patch.object(native, "index", return_value=({"status": "mapping-only"}, True)):
            self.assertEqual(self.build()["invocation"]["processed"], 0)
        report = json.loads((self.folder / "report.json").read_text())
        self.assertEqual(report["state"], "partial")
        self.assertEqual(report["reflection"]["status"], "mapping-only")

    def test_executable_change_only_refreshes_native_evidence(self):
        self.game.root = self.folder
        exe = self.folder / native.EXECUTABLE
        exe.parent.mkdir(parents=True)
        exe.touch()
        self.reader.inspect = lambda path: self.fail("package unexpectedly decoded")

        def register(db, game, source):
            result = dict(source=native._identity(game, source), status="mapping-only", reason="unsupported")
            with db:
                db.execute("CREATE TABLE IF NOT EXISTS reflection(report TEXT)")
                db.execute("DELETE FROM reflection")
                db.execute("INSERT INTO reflection VALUES (?)", (json.dumps(result),))
            return result, True

        with patch.object(native, "index", side_effect=register) as index:
            self.build()
            index.reset_mock()
            self.names()
            index.assert_not_called()
            exe.write_bytes(b"updated")
            self.names()
            self.names()
            index.assert_called_once()

    def test_rebuild_only_replaces_the_live_database_after_validation(self):
        self.reader.inspect = lambda path: complete("New" + path)
        self.assertEqual(self.build(limit=1, rebuild=True)["state"], "incomplete")
        self.assertEqual(self.names(), ["/Game/A", "/Game/B"])
        with patch.object(catalog, "_validate_replacement", side_effect=ValueError("rejected")):
            with self.assertRaisesRegex(ValueError, "rejected"):
                self.build()
        self.assertEqual(self.names(), ["/Game/A", "/Game/B"])
        self.assertEqual(self.build()["invocation"]["processed"], 0)
        self.assertEqual(self.names(), ["/Game/Newa", "/Game/Newb"])
        report = json.loads((self.folder / "report.json").read_text())
        self.assertEqual(Path(report["database"]), self.folder / "catalog.sqlite")

    def test_changed_parser_refreshes_on_query(self):
        self.reader.cue_commit = "new"
        with self.assertRaisesRegex(ValueError, "--rebuild"):
            self.build()
        self.assertEqual(self.names(), ["/Game/A", "/Game/B"])
        self.assertEqual(self.build()["invocation"]["processed"], 0)

    def test_changing_acl_in_either_direction_invalidates_the_catalog(self):
        self.reader.acl = True
        self.names()
        self.assertTrue(json.loads((self.folder / "report.json").read_text())["source"]["acl"])
        self.reader.acl = False
        self.names()
        self.assertNotIn("acl", json.loads((self.folder / "report.json").read_text())["source"])

    def test_first_query_builds_once_and_concurrent_query_waits(self):
        (self.folder / "catalog.sqlite").unlink()
        started, waiting = Event(), Event()
        calls = []

        def inspect(path):
            calls.append(path)
            started.set()
            self.assertTrue(waiting.wait(10))
            return complete(path.upper())

        self.reader.inspect = inspect
        request = dict(op="find", fragment="Game")
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output), ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(execute, request)
            self.assertTrue(started.wait(10))
            second = pool.submit(execute, request, progress=lambda message: waiting.set())
            self.assertEqual(first.result()["total"], 2)
            self.assertEqual(second.result(), execute(request))
        self.assertEqual(calls, ["a", "b"])
        self.assertEqual(output.getvalue(), "")

    def test_resume_only_batches_with_matching_mapping(self):
        for replace in (False, True):
            with self.subTest(replace=replace):
                self.reader.mapping.write_bytes(b"changed")
                self.build(limit=1, rebuild=True)
                if replace:
                    self.reader.mapping.write_bytes(b"changed again")
                self.names()
                report = json.loads((self.folder / "report.json").read_text())
                self.assertEqual(report["invocation"]["processed"], 2 if replace else 1)

    def test_mapping_changes_mid_scan_keep_previous_catalog_without_serving_it(self):
        active = self.folder / "catalog.sqlite"
        previous = active.stat().st_mtime_ns
        self.reader.mapping.write_bytes(b"new")

        def inspect(path):
            self.reader.mapping.write_bytes(b"changed again")
            return complete(path)

        self.reader.inspect = inspect
        with self.assertRaisesRegex(ValueError, "mapping changed"):
            self.names()
        self.assertEqual(previous, active.stat().st_mtime_ns)
        with self.assertRaisesRegex(ValueError, "mapping changed"):
            cli.query(cli.arguments(["find", "Game", "--run", "sample"]))
        self.reader.inspect = lambda path: complete("Fresh" + path)
        self.assertEqual(self.names(), ["/Game/Fresha", "/Game/Freshb"])

    def test_partial_is_a_finished_pass_and_only_explicit_retry_revisits_issues(self):
        self.reader.mapping.write_bytes(b"new")
        self.reader.inspect = lambda path: PackageInspection(
            "/Game/" + path, 2, {0: {}}, (ExportIssue(1, "error", "missing"),), 10)
        self.names()
        report = json.loads((self.folder / "report.json").read_text())
        self.assertEqual(report["state"], "partial")
        self.reader.inspect = lambda path: self.fail("unexpected retry")
        self.assertEqual(self.names(), ["/Game/a", "/Game/b"])

    def test_views_have_independent_start_packages_and_do_not_overwrite(self):
        output = self.enterContext(tempfile.TemporaryDirectory(dir=self.folder))
        with sqlite3.connect(self.folder / "catalog.sqlite") as db:
            self.addCleanup(db.close)
            first = graph.export_view(db, "A", {"steamBuildId": "42"}, {}, Path(output))
            saved = first.read_bytes()
            other = graph.export_view(db, "B", {"steamBuildId": "42"}, {}, Path(output))
            again = graph.export_view(db, "A", {"steamBuildId": "42"}, {}, Path(output))
        self.assertEqual(len({first, other, again}), 3)
        self.assertEqual(first.read_bytes(), saved)
        self.assertNotEqual(other.read_bytes(), saved)
