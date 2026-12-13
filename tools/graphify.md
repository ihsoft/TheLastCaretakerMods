# Graphify for shared tools

Graphify is an optional local map of relationships in the `tools/` source tree. Before removing or replacing a shared tool API, or changing a mechanism used by several modules, check its direct and indirect consumers in the current graph when available. It also helps when tracing callers and dependencies through several steps. For an exact name, path, literal string, or one-file question, start with `rg` and the source instead. The tool's own public guides and repository rules remain the authority for supported operations.

The graph is a navigation aid, never a gate. Before relying on it, refresh it after relevant source changes and check the cited source lines. If the graph is absent, stale, incomplete, ambiguous, or returns no useful path, continue with `rg`, the relevant public guide, and focused source inspection. A missing edge does not prove that two components are unrelated. This matters especially for generated code, dynamic calls, Unreal C++, PowerShell, and links across languages.

Install the `graphifyy` package with `uv tool install graphifyy`. The generic `$graphify` skill looks for `graphify-out/` beside the current directory; for this repository, use the explicit commands below so output stays in the shared tool's ignored `Tmp/` directory. Run them from the repository root. Do not install Graphify's Git hooks.

```powershell
graphify extract tools --code-only --out Tmp/tools/graphify-research
graphify cluster-only Tmp/tools/graphify-research --no-label
```

`--code-only` parses source locally and skips documentation and media. Re-run `extract` after source changes; unchanged files use its AST cache. Run `cluster-only` again when the report or HTML view needs refreshing.

```powershell
graphify query "BlueprintText" --graph Tmp/tools/graphify-research/graphify-out/graph.json
graphify god-nodes --top 10 --graph Tmp/tools/graphify-research/graphify-out/graph.json
```

Open `Tmp/tools/graphify-research/graphify-out/graph.html` to browse the graph. Graphify can partially parse Unreal C++ and omit symbols in some PowerShell scripts.
