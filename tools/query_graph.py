"""Run Graphify queries against the current tools working tree."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

if __package__:
    from .unreal_coordination import mutex
else:
    from unreal_coordination import mutex


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "Tmp/tools/graphify-research"
QUERIES = ("query", "path", "explain", "def", "callers", "callees", "chain", "importers",
           "tests", "outline", "god-nodes", "cycles")


def sources(root):
    """Include uncommitted sources, excluding ignored caches and generated trees."""
    paths = subprocess.check_output(
        ["git", "ls-files", "-co", "--exclude-standard", "-z", "--", "tools"], cwd=root)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=(*QUERIES, "report"))
    parser.add_argument("args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if any(arg.split("=")[0] == "--graph" for arg in args.args):
        parser.error("The tools graph path is selected automatically")
    if args.operation == "report" and args.args:
        parser.error("report takes no arguments")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with mutex(OUTPUT / "query.lock"):
        graph = refresh(ROOT, OUTPUT)
        if args.operation == "report":
            command = ["graphify", "cluster-only", str(OUTPUT), "--no-label"]
        else:
            command = ["graphify", args.operation, *args.args, "--graph", str(graph)]
        return subprocess.run(command, cwd=ROOT).returncode


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Tools graph unavailable: {exc}")
