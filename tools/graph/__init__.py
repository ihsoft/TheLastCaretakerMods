"""Run Graphify queries against the current tools working tree."""

import json
import os
from pathlib import Path
import subprocess
import sys

from tools.coordination.locks import mutex


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "Tmp/tools/graphify-research"
QUERIES = ("query", "path", "explain", "def", "callers", "callees", "chain", "importers",
           "tests", "outline", "god-nodes", "cycles")


def sources(root):
    """Include uncommitted sources, excluding ignored caches and generated trees."""
    paths = subprocess.check_output(
        ["git", "ls-files", "-co", "--exclude-standard", "-z", "--", "tools", ":(exclude)tools/keys/**"], cwd=root)
    result = {}
    for raw in paths.split(b"\0"):
        if not raw:
            continue
        name = os.fsdecode(raw)
        path = root / name
        if path.suffix.lower() in {".md", ".txt", ".png", ".jpg", ".svg", ".uasset", ".uexp"}:
            continue
        try:
            info = path.stat()
        except FileNotFoundError:
            continue  # Unstaged deletion of a tracked file.
        result[name] = [info.st_mtime_ns, info.st_size]
    if not result:
        raise RuntimeError("No tools sources found")
    return result


def refresh(root, output):
    graph = output / "graphify-out/graph.json"
    stamp = output / "query-inputs.json"
    before = sources(root)
    if graph.is_file() and graph.stat().st_size and stamp.is_file():
        try:
            if json.loads(stamp.read_text(encoding="utf-8")) == before:
                return graph
        except ValueError:
            pass  # Rebuild an interrupted cache record.
    stamp.unlink(missing_ok=True)
    command = ["graphify", "extract", "tools", "--code-only", "--no-cluster",
               "--allow-dedup-shrink", "--out", str(output)]
    run = subprocess.run(command, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if run.returncode or not graph.is_file() or not graph.stat().st_size:
        raise RuntimeError(run.stdout.decode("utf-8", errors="replace") or "Graphify produced no graph")
    if before != sources(root):
        raise RuntimeError("Sources changed during extraction. Retry the query.")
    stamp.write_text(json.dumps(before), encoding="utf-8")
    print("Updated tools graph.", file=sys.stderr)
    return graph


LOOKUPS = ("def", "callers", "callees", "chain", "importers", "tests", "outline")


def snapshot(root=ROOT, output=OUTPUT):
    """Find the existing graph without creating a lock, directory or stamp."""
    graph = output / "graphify-out/graph.json"
    if not graph.is_file() or not graph.stat().st_size:
        raise RuntimeError("No cached graph. Use source search or run a regular query to create it.")
    try:
        state = json.loads((output / "query-inputs.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        state = None
    if state != sources(root):
        print("Stale tools graph. Confirm matches and omissions in current sources.", file=sys.stderr)
    return graph


def query(operation, *args, read_only=False):
    """Run a Graphify lookup. Read-only mode uses only non-writing structural commands."""
    if operation not in QUERIES or any(arg.split("=")[0] == "--graph" for arg in args):
        raise ValueError("Expected a tools query without a custom graph path")
    command = ["graphify", operation, *args, "--graph"]
    if read_only:
        if operation not in LOOKUPS:
            raise ValueError("Read-only lookups: " + ", ".join(LOOKUPS))
        return subprocess.run([*command, str(snapshot())], cwd=ROOT,
                              env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
                                       GRAPHIFY_QUERY_LOG_DISABLE="1")).returncode
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with mutex(OUTPUT / "query.lock"):
        return subprocess.run([*command, str(refresh(ROOT, OUTPUT))], cwd=ROOT).returncode


def report():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with mutex(OUTPUT / "query.lock"):
        refresh(ROOT, OUTPUT)
        return subprocess.run(["graphify", "cluster-only", str(OUTPUT), "--no-label"], cwd=ROOT).returncode
