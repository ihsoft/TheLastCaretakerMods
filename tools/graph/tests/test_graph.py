"""Exercise Graphify on temporary tools trees without changing the shared graph."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import graph as query_graph


class GraphRefreshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            query_graph._require_library()
        except RuntimeError as exc:
            raise unittest.SkipTest(str(exc)) from exc

    def setUp(self):
        parent = query_graph.ROOT / "Tmp/tools"
        parent.mkdir(parents=True, exist_ok=True)
        self.root = Path(self.enterContext(TemporaryDirectory(dir=parent)))
        (self.root / "tools").mkdir()
        self.source = self.root / "tools/current.py"
        self.source.write_text("original")
        self.output = self.root / "output"
        self.graph = self.output / "graphify-out/graph.json"
        self.graph.parent.mkdir(parents=True)
        repo = self.enterContext(patch.object(query_graph, "Repository")).return_value
        self.paths = repo.list_files
        self.paths.return_value = ["tools/current.py", "tools/readme.md"]
        self.run = self.enterContext(patch.object(query_graph, "_extract", wraps=query_graph._extract))
        self.enterContext(patch.object(query_graph, "ROOT", self.root))
        self.enterContext(patch.object(query_graph, "OUTPUT", self.output))

    def refresh(self):
        return query_graph.refresh(self.root, self.output)

    def test_skip_warm_and_docs_but_refresh_edits_additions_deletions_and_missing_graph(self):
        self.assertEqual(self.refresh(), self.graph)
        self.paths.assert_called_with("tools", include_untracked=True, exclude="tools/keys")
        (self.root / "tools/readme.md").write_text("documentation")
        self.refresh()
        self.assertEqual(self.run.call_count, 1)
        self.source.write_text("changed source")
        self.refresh()
        self.assertEqual(self.run.call_count, 2)
        added = self.source.with_name("new.py")
        added.touch()
        self.paths.return_value.append("tools/new.py")
        self.refresh()
        self.assertEqual(self.run.call_count, 3)
        self.source.unlink()
        self.refresh()
        self.assertEqual(self.run.call_count, 4)
        self.graph.unlink()
        self.refresh()
        self.assertEqual(self.run.call_count, 5)

    def test_absolute_imports_qualified_names_and_repeated_reads(self):
        for file, code in {
            "tools/a/common.py": "def launch(): pass",
            "tools/b/common.py": "def launch(): pass",
            "tools/client.py": "from tools.a.common import launch\ndef build(): launch()\ndef top(): build()",
        }.items():
            path = self.root / file
            path.parent.mkdir(exist_ok=True)
            path.write_text(code)
            self.paths.return_value.append(file)
        graph = query_graph.open_graph()
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            graph.callers("common.py:launch")
        with self.assertRaises(LookupError):
            graph.callers("wrong/common.py:launch")
        hits = graph.callers("a/common.py:launch", depth=2)
        self.assertEqual([(h.file, h.lines, h.depth) for h in hits],
                         [("client.py", (2,), 1), ("client.py", (3,), 2)])
        self.assertEqual(graph.callers("b/common.py:launch"), [])
        self.assertIn("build", graph.search("build", budget=500))
        self.assertEqual(self.run.call_count, 1)
        self.assertEqual(self.paths.call_count, 2)  # before and after the single extraction
        with patch.object(query_graph, "mutex", side_effect=AssertionError("read-only lock")):
            cached = query_graph.open_graph(read_only=True)
            self.assertEqual(cached.callers("a/common.py:launch", depth=2), hits)
        self.assertEqual(self.run.call_count, 1)

    def test_snapshot_neither_refreshes_stale_data_nor_creates_missing_output(self):
        with patch.object(query_graph, "OUTPUT", self.root / "absent"), self.assertRaisesRegex(RuntimeError, "No cached graph"):
            query_graph.open_graph(read_only=True)
        self.assertFalse((self.root / "absent").exists())
        self.refresh()
        self.source.write_text("edited after indexing")
        self.assertTrue(query_graph.open_graph(read_only=True).stale)
        self.assertEqual(self.run.call_count, 1)

    def test_never_mark_interrupted_or_racing_extract_current(self):
        previous = self.refresh().read_bytes()
        self.source.write_text("new version")

        def edit(*args, **kwargs):
            self.source.write_text("concurrent edit")
            return {"nodes": []}

        self.run.side_effect = edit
        with self.assertRaisesRegex(RuntimeError, "changed"):
            self.refresh()
        self.run.side_effect = RuntimeError("failed")
        with self.assertRaisesRegex(RuntimeError, "failed"):
            self.refresh()
        self.assertEqual(previous, self.graph.read_bytes())
        self.run.side_effect = None
        self.refresh()
        self.assertEqual(self.run.call_count, 4)
