"""Exercise real process boundaries without invoking the engine or a compiler."""

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from ..commands import run_tool, install_wheels


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def test_working_directory_environment_and_arguments_belong_to_child(self):
        script = ("import json, os, sys; print(json.dumps([os.getcwd(), os.environ['STEP'], "
                  "os.environ['PARENT'], sys.argv[1:]]))")
        env = dict(os.environ, PARENT="inherited", STEP="old")
        args = ["", "two words", "Ю", "&", "UnrealPak.exe"]
        with patch.object(os, "environ", env):
            result = run_tool(self.root / "logs", sys.executable, "-I", "-c", script, *args,
                              cwd=self.root, environment={"STEP": "new"}, timeout=None)
            self.assertEqual(os.environ["STEP"], "old")
        self.assertEqual(json.loads(result.stdout), [str(self.root), "new", "inherited", args])
        self.assertIsNone(json.loads(result.report_path.read_bytes())["timeoutSeconds"])

    def test_exit_code_124_is_distinct_from_timeout(self):
        failed, hung = self.root / "failed", self.root / "hung"
        with self.assertRaisesRegex(RuntimeError, "native diagnostic"):
            run_tool(failed, sys.executable, "-c",
                     "import sys; print('native diagnostic', file=sys.stderr); sys.exit(124)")
        report = json.loads((failed / "result.json").read_bytes())
        self.assertEqual((report["status"], report["exitCode"]), ("exit-failed", 124))
        with self.assertRaisesRegex(RuntimeError, "timeout"):
            run_tool(hung, sys.executable, "-c", "import time; time.sleep(10)", timeout=0.1)
        self.assertEqual(json.loads((hung / "result.json").read_bytes())["status"], "timeout")
        for invalid in (0, -1, float("inf"), float("nan")):
            with self.assertRaisesRegex(ValueError, "timeout"):
                run_tool(self.root / "unused", sys.executable, "-c", "pass", timeout=invalid)

    def test_build_failure_on_stdout_is_visible_without_loading_the_full_log(self):
        log = self.root / "publish"
        with self.assertRaisesRegex(RuntimeError, "compiler error") as error:
            run_tool(log, sys.executable, "-c", "print('x' * 100000); print('compiler error'); exit(1)")
        self.assertLess(len(str(error.exception)), 1200)
        self.assertGreater((log / "stdout.log").stat().st_size, 100000)

    def test_pip_bootstrap_passes_all_inputs_before_psutil_is_available(self):
        with (patch("tools.runtime._process.process_api", side_effect=AssertionError("requires psutil")),
              patch("subprocess.Popen") as launch):
            launch.return_value.wait.return_value = 0
            inputs = [self.root / "base.txt", self.root / "extra.txt"]
            install_wheels(self.root / "pip", self.root / "target", inputs)
            command = launch.call_args.args[0]
            self.assertEqual([command[i+1] for i, arg in enumerate(command) if arg == "-r"], list(map(str, inputs)))
