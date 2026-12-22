"""Index the tools working tree and open a reusable Graphify snapshot."""

from contextlib import contextmanager, nullcontext, redirect_stderr, redirect_stdout
from itertools import chain
import json
from pathlib import Path
import shutil
import stat
from tempfile import TemporaryDirectory, mkdtemp

from tools.coordination.locks import mutex
from tools.repository import Repository
from tools.runtime.packages import local_packages, use_local_packages


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "Tmp/tools/graphify-research"
REQUIREMENTS = Path(__file__).with_name("requirements.txt")
VERSION = REQUIREMENTS.read_text(encoding="utf-8").strip().split("==")[1]
GROUP = "graphify-" + VERSION


def prepare():
    """Install this optional dependency separately from the mod build environment."""
    from tools.runtime.commands import install_wheels

    target = local_packages(GROUP)
    target.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with mutex(OUTPUT / "prepare.lock"):
        if not target.exists():
            with TemporaryDirectory(dir=target.parent) as tmp:
                candidate = Path(tmp) / "packages"
                log = Path(mkdtemp(prefix="prepare-", dir=OUTPUT))
                install_wheels(log / "pip", candidate, REQUIREMENTS)
                candidate.rename(target)
                shutil.rmtree(log)
    _require_library()
    return target


def _require_library():
    from importlib.metadata import PackageNotFoundError, version

    use_local_packages(GROUP)
    try:
        if version("graphifyy") == VERSION:
            return
    except PackageNotFoundError:
        pass
    raise RuntimeError(f"Graphify {VERSION} required. Run python -B -m tools.graph prepare")


def sources(root):
    """Include uncommitted sources, excluding ignored caches and generated trees."""
    paths = Repository(root).list_files("tools", include_untracked=True, exclude="tools/keys")
    result = {}
    for name in paths:
        path = root / name
        if path.suffix.lower() in {".md", ".txt", ".png", ".jpg", ".svg", ".uasset", ".uexp"}:
            continue
        try:
            info = path.stat(follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode):
                continue
        except FileNotFoundError:
            continue  # Unstaged deletion of a tracked file.
        result[name] = [info.st_mtime_ns, info.st_size]
    if not result:
        raise RuntimeError("No tools sources found")
    return result


def _extract(root, output, inputs):
    from graphify.build import finalize_raw_graph_endpoints
    from graphify.detect import FileType, classify_file
    from graphify.extract import extract

    files = [root / name for name in inputs if classify_file(root / name) == FileType.CODE]
    log = output / "extraction.log"
    with log.open("w", encoding="utf-8") as stream, redirect_stdout(stream), redirect_stderr(stream):
        # Absolute imports start at tools.*, so the Python import root is the
        # checkout. Only pass the Git-selected files, never scan that whole root.
        data = extract(files, root=root, cache_root=output, parallel=False)
        if data.get("failed_sources") or not data.get("nodes"):
            raise RuntimeError(f"Incomplete Graphify extraction. See {log}")
        finalize_raw_graph_endpoints(data)
    # Keep the established tools-relative query names and source locations.
    for row in chain(data["nodes"], data["edges"]):
        if row.get("source_file"):
            row["source_file"] = row["source_file"].removeprefix("tools/")
    return dict(nodes=data["nodes"], edges=data["edges"], directed=True, multigraph=True,
                sourceCount=len(files))


def _current(stamp, inputs):
    try:
        return json.loads(stamp.read_text(encoding="utf-8")) == {"version": VERSION, "files": inputs}
    except (FileNotFoundError, ValueError):
        return False


def refresh(root, output, *, inputs=None):
    """Run under the output mutex. Publish only a successful, stable extraction."""
    from graphify.paths import write_json_atomic

    graph = output / "graphify-out/graph.json"
    stamp = output / "query-inputs.json"
    before = inputs if inputs is not None else sources(root)
    if graph.is_file() and graph.stat().st_size and _current(stamp, before):
        return graph
    data = _extract(root, output, before)
    if before != sources(root):
        raise RuntimeError("Sources changed during extraction. Retry the query.")
    graph.parent.mkdir(parents=True, exist_ok=True)
    stamp.unlink(missing_ok=True)
    write_json_atomic(graph, data, compact=True)
    write_json_atomic(stamp, {"version": VERSION, "files": before}, compact=True)
    return graph


@contextmanager
def _snapshot(read_only):
    _require_library()
    from .lookup import ToolsGraph

    if not read_only:
        OUTPUT.mkdir(parents=True, exist_ok=True)
    with nullcontext() if read_only else mutex(OUTPUT / "query.lock"):
        inputs = sources(ROOT)
        if read_only:
            path = OUTPUT / "graphify-out/graph.json"
            if not path.is_file() or not path.stat().st_size:
                raise RuntimeError("No cached graph. Use source search or run a regular query to create it.")
        else:
            path = refresh(ROOT, OUTPUT, inputs=inputs)
        graph = ToolsGraph.load(path, ROOT / "tools", inputs)
        graph.stale = read_only and not _current(OUTPUT / "query-inputs.json", inputs)
        yield graph


def open_graph(*, read_only=False):
    """Open once for a series of lookups. Check stale on read-only snapshots."""
    with _snapshot(read_only) as graph:
        return graph


def report():
    """Produce a separate clustered report without changing the query graph."""
    with _snapshot(False) as graph:
        return graph.report(OUTPUT / "graphify-out")
