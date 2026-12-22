"""Native tool diagnostics and process guards shared by builds and installs."""

import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.runtime.processes import process_api
from tools.coordination.unreal import running_editors
from tools.UnrealEditorSupport.host import EditorHost
from ..installation import _require_closed
from ..native import diagnose_tool, read, run_tool
from ..paths import REPO
from ..process_limits import _delegated_parent


class ProcessTests(unittest.TestCase):
    def test_run_tool_rejects_unreal_before_launch_on_both_hosts(self):
        engine = Path("Unreal Engine")
        commands = [
            [Path(r"C:\UE\UnrealEditor-Cmd.EXE")],
            [Path("UnrealBuildTool")],
            [Path("AutomationTool.exe")],
            [Path("dotnet"), "exec", "Engine/Binaries/DotNET/UnrealBuildTool/UnrealBuildTool.dll"],
            [Path("dotnet.exe"), "AutomationTool.dll"],
            [Path("cmd.exe"), "/C", r'call "C:\UE 5.8\Engine\Build\BatchFiles\Build.bat" ExampleEditor'],
            [Path("/bin/bash"), "-c", '"/opt/UE 5.8/Engine/Build/BatchFiles/RunUAT.sh" BuildPlugin'],
        ]
        for host in EditorHost:
            commands.extend([[host.editor(engine)], [host.editor(engine, commandlet=False)],
                             [host.unreal_pak(engine)], host.build_editor(engine, "ExampleEditor", "Example.uproject"),
                             host.build_plugin(engine, "Example.uplugin", "out")])
        with patch("tools.voyage_tools.native.execute") as execute:
            for command in commands:
                with self.subTest(command=command), self.assertRaisesRegex(ValueError, "UnrealEditorSupport.launch"):
                    run_tool(Path("unused"), *command)
            execute.assert_not_called()

    def test_run_tool_allows_unrelated_commands_and_unreal_paths_as_data(self):
        with tempfile.TemporaryDirectory(dir=REPO / "Tmp") as tmp:
            output = Path(tmp)
            (output / "stdout.log").write_text("ok")
            with patch("tools.voyage_tools.native.execute", return_value={"status": "passed"}):
                for command in ([Path("cmd.exe"), "/d", "/c", "other/Build.bat"],
                                [Path("cmd.exe"), "/c", r"echo C:\UE\Engine\Build\BatchFiles\Build.bat"],
                                [Path("/bin/bash"), "other/build.sh"],
                                [Path("bash"), "-c", "echo /opt/ue/RunUAT.sh"],
                                [Path("dotnet"), "Example.dll", "UnrealBuildTool.dll"],
                                [Path("retoc"), "UnrealPak.exe"]):
                    with self.subTest(command=command):
                        self.assertEqual(run_tool(output, *command), "ok")

    def test_game_and_editor_guards_refresh_and_reject_incomplete_snapshots(self):
        current = SimpleNamespace(pid=os.getpid(), info={"name": "python"})
        game = SimpleNamespace(pid=42, info={"name": "VOYAGEsteam-Win64-Shipping.exe"})
        editor = SimpleNamespace(pid=43, info={"name": "UnrealEditor-Cmd"})
        unknown = SimpleNamespace(pid=44, info={"name": None})
        with patch("tools.runtime.processes.process_api") as api:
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

    def diagnostic(self, script, *args, **options):
        tmp = self.enterContext(tempfile.TemporaryDirectory(dir=REPO / "Tmp"))
        with patch("tools.voyage_tools.native.REPO", Path(tmp)):
            return diagnose_tool(Path(sys.executable), "-I", "-S", "-c", script, *args, cwd=Path(tmp), **options)

    @unittest.skipUnless(sys.platform == "win32", "Needs Windows job objects")
    def test_diagnostic_preserves_arguments_and_captures_failures(self):
        args = ["", 'two words', 'trailing slash \\', 'a"b', '--timeout', 'Ю']
        report = self.diagnostic("import json,sys; print(json.dumps(sys.argv[1:])); "
                                 "print('failed',file=sys.stderr);sys.exit(7)", *args)
        self.assertEqual((report["status"], report["exitCode"]), ("exit-failed", 7))
        self.assertEqual(json.loads(Path(report["stdoutPath"]).read_bytes()), args)
        self.assertEqual(Path(report["stderrPath"]).read_text().strip(), "failed")
        self.assertGreater(report["peakMemoryBytes"], 0)

    @unittest.skipUnless(sys.platform == "win32", "Needs Windows job objects")
    def test_diagnostic_limits_aggregate_memory_and_reaps_orphans(self):
        child = "import time; hold=bytearray(65<<20); print('ready',flush=True); time.sleep(15)"
        script = f"""import subprocess, sys
p = subprocess.Popen([sys.executable, '-I', '-S', '-c', {child!r}], stdout=subprocess.PIPE)
assert p.stdout.readline().strip() == b'ready'
print(p.pid, flush=True)
try:
    hold = bytearray(65<<20)
except MemoryError:
    sys.exit(91)
"""
        report = self.diagnostic(script, memory_mib=128, timeout=8)
        self.assertEqual(report.get("exitCode"), 91, report)
        self.assert_child_stopped(report)
        # The same parent allocation must succeed when it is the only process.
        alone = self.diagnostic("hold = bytearray(65<<20)", memory_mib=128)
        self.assertEqual(alone["status"], "passed")
        self.assertLessEqual(alone["peakMemoryBytes"], 128 << 20)

    def assert_child_stopped(self, report):
        psutil = process_api()
        pid = int(Path(report["stdoutPath"]).read_text().strip())
        try:
            process = psutil.Process(pid)
            process.wait(timeout=4)
        except psutil.NoSuchProcess:
            pass

    @unittest.skipUnless(sys.platform == "win32", "Needs Windows job objects")
    def test_diagnostic_timeout_reaps_descendants(self):
        report = self.diagnostic("import subprocess, sys, time; "
                                 "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(15)']); "
                                 "print(p.pid,flush=True); time.sleep(15)", timeout=1.5)
        self.assertEqual(report["status"], "timeout")
        self.assert_child_stopped(report)

    @unittest.skipUnless(sys.platform == "win32", "Needs Windows job objects")
    def test_diagnostic_success_cannot_leave_a_running_child(self):
        report = self.diagnostic("import subprocess, sys; "
                                 "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(15)']); "
                                 "print(p.pid,flush=True)")
        self.assertEqual(report["status"], "passed")
        self.assert_child_stopped(report)

    def test_cgroup_requires_memory_delegation_above_the_process_leaf(self):
        with tempfile.TemporaryDirectory(dir=REPO / "Tmp") as tmp:
            root = Path(tmp)
            delegated = root / "session"
            leaf = delegated / "workers"
            leaf.mkdir(parents=True)
            membership = root / "membership"
            membership.write_text("0::/session/workers")
            (root / "cgroup.controllers").write_text("memory cpu")
            for folder in (delegated, leaf):
                (folder / "cgroup.procs").touch()
                (folder / "cgroup.subtree_control").write_text("cpu")
            with self.assertRaisesRegex(RuntimeError, "memory"):
                _delegated_parent(root, membership)
            (delegated / "cgroup.subtree_control").write_text("cpu memory")
            self.assertEqual(_delegated_parent(root, membership), delegated)
            membership.write_text("0::/../another-group")
            with self.assertRaisesRegex(RuntimeError, "delegated"):
                _delegated_parent(root, membership)

    def test_missing_memory_controller_never_launches_the_tool(self):
        with patch("tools.voyage_tools.native.limited_tree", side_effect=RuntimeError("unavailable")), \
                patch("tools.runtime.commands.process_api") as api:
            with self.assertRaisesRegex(RuntimeError, "unavailable"):
                self.diagnostic("raise AssertionError()")
            api.return_value.Popen.assert_not_called()

    def test_only_producers_can_opt_out_of_timeout(self):
        with tempfile.TemporaryDirectory(dir=REPO / "Tmp") as tmp:
            log = Path(tmp) / "export"
            stdout = run_tool(log, Path(sys.executable), "-c", "print('done')", timeout=None)
            self.assertEqual(stdout.strip(), "done")
            self.assertIsNone(read(log / "result.json")["timeoutSeconds"])
            with self.assertRaisesRegex(ValueError, "timeout"):
                diagnose_tool(Path(sys.executable), "-c", "pass", timeout=None)
            for invalid in (0, -1, float("inf"), float("nan")):
                with self.assertRaisesRegex(ValueError, "timeout"):
                    run_tool(log, Path(sys.executable), "-c", "pass", timeout=invalid)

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
