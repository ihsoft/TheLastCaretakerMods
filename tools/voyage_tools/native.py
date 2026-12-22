"""Launch native tools directly and retain per-operation diagnostics."""

import json
import math
import os
from pathlib import Path
from uuid import uuid4

from tools.runtime.commands import execute
from tools.UnrealEditorSupport.host import is_unreal_command

from .build import _check_path
from .paths import REPO
from .process_limits import limited_tree

BIN = REPO / ".tools/bin"


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def run_tool(folder: Path, exe: Path, *args, timeout=60) -> str:
    """Run non-Unreal binaries only. Use tools.UnrealEditorSupport.launch for all UE tools.

    Pass timeout=None for long exports.
    """
    if is_unreal_command(exe, args):
        raise ValueError("Unreal tools must be launched through tools.UnrealEditorSupport.launch. "
                         "Use run_editor_python(), run_commandlet(), build_editor(), build_plugin() "
                         "or run_unreal_pak().")
    report = execute(folder, [Path(exe).absolute(), *args], timeout=timeout, cwd=REPO)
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

    def guard(report):
        report["memoryLimitBytes"] = memory_mib << 20
        return limited_tree(report["memoryLimitBytes"], report)

    report = execute(folder, [exe, *args], timeout=timeout, cwd=Path(cwd).absolute(), guard_factory=guard)
    return {k: v for k, v in report.items() if k != "command"}


def executable_name(name: str) -> str:
    return f"{name}.exe" if os.name == "nt" else name


def published_binary(name: str, *, folder=BIN) -> Path:
    exe = folder / executable_name(name)
    manifest = folder / f"{name}.manifest.json"
    if not exe.is_file() or not manifest.is_file():
        hint = ". Run python -m tools.voyage_tools.prepare retoc-cli" if name == "retoc" else ""
        raise FileNotFoundError(f"Expected a published host executable and manifest: {exe}, {manifest}{hint}")
    meta = read(manifest)
    if (meta.get("kind") != f"Voyage canonical {name} binary"
            or (name == "retoc" and meta.get("executableFile") != exe.name)
            or meta.get("executableLength") != exe.stat().st_size):
        raise ValueError(f"Invalid published binary: {exe}")
    return exe
