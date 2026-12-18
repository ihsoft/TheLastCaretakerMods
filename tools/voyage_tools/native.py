"""Launch native tools directly and retain per-operation diagnostics."""

from contextlib import nullcontext
import json
import math
import os
from pathlib import Path
import subprocess
import time
from uuid import uuid4

from tools.processes import process_api

from .build import _check_path
from .paths import REPO
from .process_limits import limited_tree

BIN = REPO / ".tools/bin"


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _stop_tree(process, psutil):
    # Descendants can exit while we enumerate them. Always reap the direct child.
    try:
        try:
            children = process.children(recursive=True)
        except psutil.NoSuchProcess:
            return
        for child in reversed(children):
            try:
                child.kill()
            except psutil.NoSuchProcess:
                pass
    finally:
        if process.poll() is None:
            try:
                process.kill()
            except psutil.NoSuchProcess:
                pass
        process.wait()


def _launch(psutil, command, **kwargs):
    return psutil.Popen(command, **kwargs)


def _execute(folder, exe, args, *, timeout, cwd, memory_bytes=None):
    if timeout is not None and (not math.isfinite(timeout) or timeout <= 0):
        raise ValueError("Expected a positive finite timeout")
    psutil = process_api()
    folder.mkdir(parents=True, exist_ok=False)
    stdout, stderr = folder / "stdout.log", folder / "stderr.log"
    command = [str(exe), *map(str, args)]
    report = dict(command=command, timeoutSeconds=timeout, status="launch-failed",
                  workingDirectory=str(cwd), stdoutPath=str(stdout), stderrPath=str(stderr),
                  reportPath=str(folder / "result.json"))
    started = time.monotonic()
    try:
        with stdout.open("xb") as out, stderr.open("xb") as err:
            if not exe.is_file():
                raise FileNotFoundError(exe)
            guard = nullcontext(_launch)
            if memory_bytes is not None:
                report["memoryLimitBytes"] = memory_bytes
                guard = limited_tree(memory_bytes, report)
            with guard as launch:
                stdin = subprocess.DEVNULL if memory_bytes is not None else None
                process = launch(psutil, command, cwd=cwd, stdin=stdin, stdout=out, stderr=err)
                try:
                    code = process.wait(timeout=timeout)
                except psutil.TimeoutExpired:
                    report["status"] = "timeout"
                    _stop_tree(process, psutil)
                except BaseException:
                    report["status"] = "interrupted"
                    _stop_tree(process, psutil)
                    raise
                else:
                    report.update(exitCode=code, status="passed" if code == 0 else "exit-failed")
    except (OSError, RuntimeError, ValueError) as error:
        if report["status"] == "passed":
            report["status"] = "cleanup-failed"
        report["error"] = str(error)
        error.add_note(f"Report: {folder / 'result.json'}")
        raise
    finally:
        report["elapsedMilliseconds"] = round((time.monotonic() - started) * 1000)
        write(folder / "result.json", report)
    return report


def run_tool(folder: Path, exe: Path, *args, timeout=60) -> str:
    """Return stdout or raise with a short diagnostic. Pass timeout=None for long exports."""
    report = _execute(folder, exe, args, timeout=timeout, cwd=REPO)
    if report["status"] != "passed":
        with (folder / "stderr.log").open("rb") as log:
            log.seek(max(0, log.seek(0, os.SEEK_END) - 2400))
            detail = log.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{exe.name} {report['status']}: {folder}\n{detail[-600:]}")
    return (folder / "stdout.log").read_text(encoding="utf-8-sig", errors="replace")


def diagnose_tool(exe: Path, *args, timeout=60, memory_mib=1024, cwd=REPO) -> dict:
    """Run a suspect executable under a tree limit. Return status and log paths even on native failure."""
    if timeout is None:
        raise ValueError("Expected a positive finite timeout")
    if type(memory_mib) is not int or not 64 <= memory_mib <= 65536:
        raise ValueError("Expected a tree memory limit of 64 to 65536 MiB")
    exe = Path(exe).absolute()
    if os.name == "nt" and exe.suffix.lower() != ".exe":
        raise ValueError("Provide a literal executable .exe path")
    folder = REPO / "Tmp/tool-runs" / uuid4().hex
    _check_path(REPO, folder)
    report = _execute(folder, exe, args, timeout=timeout, cwd=Path(cwd).absolute(), memory_bytes=memory_mib << 20)
    return {k: v for k, v in report.items() if k != "command"}


def executable_name(name: str) -> str:
    return f"{name}.exe" if os.name == "nt" else name


def published_binary(name: str, *, folder=BIN) -> Path:
    exe = folder / executable_name(name)
    manifest = folder / f"{name}.manifest.json"
    if not exe.is_file() or not manifest.is_file():
        hint = ". Run python -m tools.voyage_tools.prepare" if name == "retoc" else ""
        raise FileNotFoundError(f"Expected a published host executable and manifest: {exe}, {manifest}{hint}")
    meta = read(manifest)
    if (meta.get("kind") != f"Voyage canonical {name} binary"
            or (name == "retoc" and meta.get("executableFile") != exe.name)
            or meta.get("executableLength") != exe.stat().st_size):
        raise ValueError(f"Invalid published binary: {exe}")
    return exe


EXPORTERS = {"model": "VoyageModelExporter", "material": "VoyageMaterialLibrary"}


def published_exporter(name: str, *, folder=BIN) -> Path:
    """Resolve a complete, exporter bundle without starting any builds."""
    project = EXPORTERS[name]
    bundle = folder / project
    exe = bundle / executable_name(project)
    manifest = bundle / "publish-manifest.json"
    hint = f"Run python -m tools.voyage_tools.prepare {name} --rebuild"
    if not manifest.is_file():
        raise FileNotFoundError(f"Missing {manifest}. {hint}")
    try:
        meta = read(manifest)
        files = {f["path"].replace("\\", "/"): f["length"] for f in meta["files"]}
        actual = {p.relative_to(bundle).as_posix(): p.stat().st_size for p in bundle.rglob("*")
                  if p.is_file() and p != manifest}
        required = {exe.name, project + ".dll", project + ".runtimeconfig.json", "CUE4Parse.dll"}
        if (meta["kind"] == project and required <= files.keys() and
                len(files) == len(meta["files"]) and actual == files):
            return exe
    except (ValueError, AttributeError, KeyError, TypeError) as error:
        raise ValueError(f"Invalid {manifest}. {hint}") from error
    raise ValueError(f"Incomplete or incompatible {bundle}. {hint}")
