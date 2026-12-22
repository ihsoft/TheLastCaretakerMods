"""Process lifecycle and per-operation evidence shared by native and Unreal tools."""

from contextlib import ExitStack, nullcontext
import json
import math
import os
from pathlib import Path
import subprocess
import time

from .processes import process_api


def _stop_tree(process, api):
    # Descendants can exit while we enumerate them. Always reap the direct child.
    if api is subprocess:
        # Wheel-only pip runs before psutil exists. There is no source build.
        process.kill()
        process.wait()
        return
    try:
        try:
            children = process.children(recursive=True)
        except api.NoSuchProcess:
            return
        for child in reversed(children):
            try:
                child.kill()
            except api.NoSuchProcess:
                pass
    finally:
        if process.poll() is None:
            try:
                process.kill()
            except api.NoSuchProcess:
                pass
        process.wait()


def _launch(api, command, **kwargs):
    return api.Popen(command, **kwargs)


def execute(folder, command, *, cwd, timeout=None, environment=None, name=None,
            capture=True, guard_factory=None, bootstrap=False):
    """Record a process in a fresh folder or a named step of an existing run."""
    if name is not None and (not name or Path(name).name != name or name in (".", "..")):
        raise ValueError("Expected a step name, not a path")
    if timeout is not None and (not math.isfinite(timeout) or timeout <= 0):
        raise ValueError("Expected a positive finite timeout")
    api = subprocess if bootstrap else process_api()
    folder.mkdir(parents=True, exist_ok=name is not None)
    stdout = folder / (f"{name}.log" if name else "stdout.log")
    stderr = stdout if name else folder / "stderr.log"
    result = folder / (f"{name}-result.json" if name else "result.json")
    command = list(map(str, command))
    report = dict(command=command, timeoutSeconds=timeout, status="launch-failed",
                  workingDirectory=str(cwd), stdoutPath=str(stdout) if capture else None,
                  stderrPath=str(stderr) if capture else None,
                  reportPath=str(result))
    started = time.monotonic()
    try:
        with ExitStack() as stack:
            out = err = subprocess.DEVNULL
            if capture:
                out = stack.enter_context(stdout.open("wb" if name else "xb"))
                err = subprocess.STDOUT if name else stack.enter_context(stderr.open("xb"))
            guard = guard_factory(report) if guard_factory else nullcontext(_launch)
            with guard as launch:
                stdin = subprocess.DEVNULL if guard_factory else None
                options = {"env": {**os.environ, **environment}} if environment else {}
                process = launch(api, command, cwd=cwd, stdin=stdin, stdout=out, stderr=err, **options)
                try:
                    code = process.wait(timeout=timeout)
                except api.TimeoutExpired:
                    report["status"] = "timeout"
                    _stop_tree(process, api)
                except BaseException:
                    report["status"] = "interrupted"
                    _stop_tree(process, api)
                    raise
                else:
                    report.update(exitCode=code, status="passed" if code == 0 else "exit-failed")
    except (OSError, RuntimeError, ValueError) as error:
        if report["status"] == "passed":
            report["status"] = "cleanup-failed"
        report["error"] = str(error)
        error.add_note(f"Report: {result}")
        raise
    finally:
        report["elapsedMilliseconds"] = round((time.monotonic() - started) * 1000)
        result.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return report
