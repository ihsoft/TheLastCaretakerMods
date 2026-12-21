# Graphify for shared tools

Graphify is an optional local map of relationships in the `tools/` source tree. Before removing or replacing a shared tool API, or changing a mechanism used by several modules, check its direct and indirect consumers in the current graph when available. It also helps when tracing callers and dependencies through several steps. For an exact name, path, literal string, or one-file question, start with `rg` and the source instead. The tool's own public guides and repository rules remain the authority for supported operations.

The graph is a navigation aid, never a gate. Before relying on it, refresh it after relevant source changes and check the cited source lines. If the graph is absent, stale, incomplete, ambiguous, or returns no useful path, continue with `rg`, the relevant public guide, and focused source inspection. A missing edge does not prove that two components are unrelated. This matters especially for generated code, dynamic calls, Unreal C++ and links across languages.

Install `graphifyy` with `uv tool install graphifyy`. Run queries from the
repository root through the Python entry point. It owns the graph path and
refreshes it before ordinary queries. Direct Graphify calls bypass that check.
Do not install Graphify's Git hooks.

For analysis with no source changes, ordinary queries maintain only local
cache data. When the task forbids writes, use an existing snapshot instead.

```text
python -B -m tools.graph --read-only callers coordination/locks.py:mutex --depth 2
```

This mode skips refresh, locks and query logging. It supports `def`, `callers`,
`callees`, `chain`, `importers`, `tests` and `outline`. A stale snapshot emits
a warning. Check current sources for additions and removals. If the snapshot
is missing, continue with focused search. From Python use
`tools.graph.query("callers", "coordination/locks.py:mutex", read_only=True)`
for the same console report and exit status.

```powershell
python -B -m tools.graph callers voyage_tools/inspection.py:_inspect --depth 2
python -B -m tools.graph importers voyage_tools/inspection.py
python -B -m tools.graph query "BlueprintText"
python -B -m tools.graph god-nodes --top 10
```

The first query initializes the local cache. Later queries check file names,
sizes and modification times in `tools/`, including uncommitted changes and
new files visible to Git. Ordinary documentation changes skip extraction.
When sources change, Graphify updates the code graph using its incremental
AST cache without clustering. A concurrent edit during extraction stops the
query. Retry after the edit or inspect the relevant source directly.

Use `python -B -m tools.graph report` to refresh clustering, the Markdown
report and HTML separately. The outputs stay under ignored `Tmp/`.

Open `Tmp/tools/graphify-research/graphify-out/graph.html` to browse the graph. Graphify can miss symbols when parsing Unreal C++.
