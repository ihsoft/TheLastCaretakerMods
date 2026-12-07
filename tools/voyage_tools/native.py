"""Run published native tools under the repository's Windows job limits."""

import json
import os
from pathlib import Path
import subprocess

from .paths import REPO

BIN = REPO / ".tools/bin"


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def run_tool(folder: Path, exe: Path, *args, memory=1024, timeout=60) -> str:
    folder.mkdir(parents=True, exist_ok=False)
    if not exe.is_file() or exe.suffix.lower() != ".exe":
        raise FileNotFoundError(exe)
    runner = folder.parent / "RunTool.exe"
    if not runner.exists():
        source = REPO / "tools/BoundedProcess"
        compiler = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        build = subprocess.run([compiler, "/nologo", "/platform:x64", f"/out:{runner}",
                                source / "WindowsJobRunner.cs", source / "RunTool.cs"],
                               capture_output=True, cwd=REPO)
        if build.returncode:
            raise RuntimeError((build.stdout + build.stderr).decode(errors="replace"))
    stdout, stderr = folder / "stdout.log", folder / "stderr.log"
    command = [str(exe), *map(str, args)]
    result = subprocess.run([runner, stdout, stderr, str(memory), str(timeout), *command],
                            cwd=REPO, capture_output=True, text=True, errors="replace")
    report = dict(command=command, memoryLimitMB=memory, timeoutSeconds=timeout,
                  status={0: "passed", 124: "timeout", 1: "exit-failed"}.get(result.returncode, "launch-failed"))
    if result.returncode in (0, 1, 124):
        code, elapsed, peak = map(int, result.stdout.split())
        report.update(exitCode=code, elapsedMilliseconds=elapsed, peakJobMemoryBytes=peak)
    write(folder / "result.json", report)
    if result.returncode:
        detail = result.stderr or (stderr.read_text(errors="replace") if stderr.exists() else "")
        raise RuntimeError(f"{exe.name} {report['status']}: {folder}\n{detail[-600:]}")
    return stdout.read_text(encoding="utf-8-sig", errors="replace")


def published_binary(name: str) -> Path:
    exe = BIN / f"{name}.exe"
    meta = read(BIN / f"{name}.manifest.json")
    if (meta.get("kind") != f"Voyage canonical {name} binary"
            or meta.get("executableLength") != exe.stat().st_size):
        raise ValueError(f"Invalid published binary: {exe}")
    return exe


def retoc(folder: Path, *args) -> str:
    return run_tool(folder, published_binary("retoc"), *args)
