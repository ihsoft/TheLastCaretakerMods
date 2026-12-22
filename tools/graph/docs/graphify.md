# Graphify for shared tools

Graphify is an optional local map of relationships in the `tools/` source tree. Before removing or replacing a shared tool API, or changing a mechanism used by several modules, check its direct and indirect consumers in the current graph when available. It also helps when tracing callers and dependencies through several steps. For an exact name, path, literal string, or one-file question, start with `rg` and the source instead. The tool's own public guides and repository rules remain the authority for supported operations.

The graph is a navigation aid, never a gate. Before relying on it, refresh it after relevant source changes and check the cited source lines. If the graph is absent, stale, incomplete, ambiguous, or returns no useful path, continue with `rg`, the relevant public guide, and focused source inspection. A missing edge does not prove that two components are unrelated. This matters especially for generated code, dynamic calls, Unreal C++ and links across languages.

## Setup and queries

Run `python -B -m tools.graph prepare` once from the repository root with
the interpreter used for lookups. It installs the pinned library and its
dependencies in a separate local package group. The standalone executable
installed by uv has its own interpreter and can stay installed. Mod builds
do not need Graphify. Do not install Graphify's Git hooks.

For analysis with no source changes, ordinary queries maintain only local
cache data. When the task forbids writes, use an existing snapshot instead.

```text
python -B -m tools.graph --read-only callers coordination/locks.py:mutex --depth 2
```

All lookups support `--read-only`. This skips refresh, locks and query
logging. The CLI warns about stale data. Check current sources for additions
and removals. If the library or snapshot is missing during read-only work,
continue with focused search.

```powershell
python -B -m tools.graph callers runtime/commands.py:run_tool --depth 2
python -B -m tools.graph affected runtime/commands.py:run_tool --depth 2
python -B -m tools.graph importers runtime/commands.py
python -B -m tools.graph query "run_tool" --no-tests --budget 500
python -B -m tools.graph god-nodes --top 10
```

Use paths relative to `tools/` to distinguish files with the same name.
`callers` follows call edges. Its separate `graph-miss` section lists
unconfirmed source matches, including possible unrelated names and repeated
calls in a single function. Use `--limit N` for more hints or `--limit 0`
to skip the text scan. `affected` also follows imports and other dependencies.
The first column gives the distance from the selected symbol.

## Python API

Open once for a series of lookups. Reopen after changing sources.

```python
from tools.graph import open_graph

graph = open_graph()
symbol = "runtime/commands.py:run_tool"
for hit in graph.callers(symbol, depth=2):
    print(hit.file, hit.lines, hit.label, hit.depth)
consumers = graph.affected(symbol, depth=2)
```

These methods return one record per reachable node at its nearest depth.
Use `graph.definitions(name)` to disambiguate names and
`graph.unconfirmed(symbol, hits)` for a separate text check of direct
callers. `graph.path(source, target)` returns node IDs and
`graph.explain(name)` gives a node's immediate connections.
`graph.search(question)` returns the Graphify text report.
For strictly read-only work use `open_graph(read_only=True)` and check
`graph.stale`. This API replaces the old console-only `tools.graph.query`.

## Cache and reports

The first query initializes the local cache. Later queries check file names,
sizes and modification times in `tools/`, including uncommitted changes and
new files visible to Git. Ordinary documentation changes skip extraction.
When sources change, Graphify updates the code graph using its incremental
AST cache without clustering. A concurrent edit during extraction stops the
query and preserves the previous graph. Retry after the edit or inspect the
relevant source directly. See `Tmp/tools/graphify-research/extraction.log`
for cache reuse and parser warnings.

Use `python -B -m tools.graph report` to refresh clustering, the Markdown
report and HTML separately. The outputs stay under ignored `Tmp/`.

Open `Tmp/tools/graphify-research/graphify-out/graph.html` to browse the graph. Graphify can miss symbols when parsing Unreal C++.
