"""Native tool diagnostics and process guards shared by builds and installs."""

import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.unreal_coordination import running_editors
from ..installation import _require_closed
from ..native import read, run_tool
from ..paths import REPO


class ProcessTests(unittest.TestCase):
    def test_game_and_editor_guards_refresh_and_reject_incomplete_snapshots(self):
        current = SimpleNamespace(pid=os.getpid(), info={"name": "python"})
        game = SimpleNamespace(pid=42, info={"name": "VOYAGEsteam-Win64-Shipping.exe"})
        editor = SimpleNamespace(pid=43, info={"name": "UnrealEditor-Cmd"})
        unknown = SimpleNamespace(pid=44, info={"name": None})
        with patch("tools.processes.process_api") as api:
            api.return_value.process_iter.side_effect = [
                [current, editor], [current, game], [current, editor], [], [current, unknown]]
            _require_closed()
            with self.assertRaisesRegex(RuntimeError, "Close Voyage"):
                _require_closed()
            self.assertEqual(running_editors(), [{"name": "UnrealEditor-Cmd", "pid": 43}])
            with self.assertRaisesRegex(RuntimeError, "enumerate"):
                _require_closed()
            with self.assertRaisesRegex(RuntimeError, "identify"):
                _require_closed()

    def test_exit_code_124_is_distinct_from_timeout(self):
        with tempfile.TemporaryDirectory(dir=REPO / "Tmp") as tmp:
            failed, hung = Path(tmp) / "failed", Path(tmp) / "hung"
            with self.assertRaisesRegex(RuntimeError, "native diagnostic"):
                run_tool(failed, Path(sys.executable), "-c",
                         "import sys; print('native diagnostic', file=sys.stderr); sys.exit(124)")
            report = read(failed / "result.json")
            self.assertEqual((report["status"], report["exitCode"]), ("exit-failed", 124))
            with self.assertRaisesRegex(RuntimeError, "timeout"):
                run_tool(hung, Path(sys.executable), "-c", "import time; time.sleep(10)", timeout=0.1)
            self.assertEqual(read(hung / "result.json")["status"], "timeout")
