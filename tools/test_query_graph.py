"""Exercise freshness decisions without running Graphify or changing the shared graph."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import query_graph


class GraphRefreshTests(unittest.TestCase):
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
        self.paths = self.enterContext(patch.object(query_graph.subprocess, "check_output",
                                                   return_value=b"tools/current.py\0tools/readme.md\0"))
        self.run = self.enterContext(patch.object(query_graph.subprocess, "run"))
        self.run.return_value.returncode = 0
        self.run.side_effect = lambda *a, **kw: self.extract()

    def extract(self):
        self.graph.write_text("{}")
        return self.run.return_value

    def refresh(self):
        return query_graph.refresh(self.root, self.output)

    def test_skip_warm_and_docs_but_refresh_edits_additions_deletions_and_missing_graph(self):
        self.assertEqual(self.refresh(), self.graph)
        (self.root / "tools/readme.md").write_text("documentation")
        self.refresh()
        self.assertEqual(self.run.call_count, 1)
        self.source.write_text("changed source")
        self.refresh()
        self.assertEqual(self.run.call_count, 2)
        added = self.source.with_name("new.py")
        added.touch()
        self.paths.return_value += b"tools/new.py\0"
        self.refresh()
        self.assertEqual(self.run.call_count, 3)
        self.source.unlink()
        self.refresh()
        self.assertEqual(self.run.call_count, 4)
        self.graph.unlink()
        self.refresh()
        self.assertEqual(self.run.call_count, 5)
        self.assertIn("--no-cluster", self.run.call_args.args[0])

    def test_never_mark_interrupted_or_racing_extract_current(self):
        def edit(*args, **kwargs):
            self.source.write_text("concurrent edit")
            return self.extract()

        self.run.side_effect = edit
        with self.assertRaisesRegex(RuntimeError, "changed"):
            self.refresh()
        self.run.side_effect = None
        self.run.return_value.returncode = 1
        self.run.return_value.stdout = b"failed"
        with self.assertRaisesRegex(RuntimeError, "failed"):
            self.refresh()
        self.run.return_value.returncode = 0
        self.refresh()
        self.assertEqual(self.run.call_count, 3)
