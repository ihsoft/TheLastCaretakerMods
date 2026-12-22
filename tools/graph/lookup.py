"""Read a single tools snapshot. No implicit refresh, graph discovery or query logging."""

from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
import re

from graphify import analyze, terse
from graphify.affected import affected_nodes, resolve_seed
from graphify.paths import load_node_link_graph, read_graph_json, write_text_atomic
from graphify.security import check_graph_file_size_cap
import networkx as nx


@dataclass(frozen=True)
class Consumer:
    file: str
    lines: tuple[int, ...]
    label: str
    depth: int
    relation: str


class _Symbols(terse.TerseGraph):
    """Never follow a cached path outside the current Git selection."""

    def __init__(self, raw, root, files):
        super().__init__(raw, root)
        self.files = files

    def source_line(self, source_file, line):
        if source_file not in self.files:
            return ""
        return super().source_line(source_file, line)


class ToolsGraph:
    def __init__(self, raw, root, inputs):
        self._raw = raw
        self.stale = False
        self._files = {file.removeprefix("tools/"): Path(file).relative_to("tools") for file in inputs}
        self.symbols = _Symbols(raw, root, self._files)

    @classmethod
    def load(cls, path, root, inputs):
        check_graph_file_size_cap(path)
        raw = read_graph_json(path)
        if not raw.get("nodes") or not ("edges" in raw or "links" in raw):
            raise ValueError(f"Invalid tools graph: {path}")
        return cls(raw, root, inputs)

    @cached_property
    def network(self):
        return load_node_link_graph(dict(self._raw, directed=True, multigraph=True))

    def scoped(self, *names):
        """Apply directory qualifiers before Graphify's basename-only lookups."""
        files = {name.partition(":")[0] for name in names if "/" in name}
        if not files:
            return self.symbols
        basenames = {Path(f).name for f in files}
        nodes = [n for n in self.symbols.nodes.values()
                 if n.get("source_file") in files or Path(n.get("source_file") or "").name not in basenames]
        return _Symbols({"nodes": nodes, "links": self.symbols.links}, self.symbols.root, self._files)

    def unconfirmed(self, name, hits):
        """Supplement graph callers with lexical hints from selected sources only."""
        target = self.network.nodes[self._id(name)]
        suffix = Path(target.get("source_file") or "").suffix
        symbol = target.get("label", "").removesuffix("()").split(".")[-1]
        if not suffix or not symbol.isidentifier():
            return []
        pattern = re.compile(r"\b" + re.escape(symbol) + r"\s*\(")
        known = {(h.file, line) for h in hits if h.depth == 1 for line in h.lines}
        hints = []
        root = self.symbols.root
        for file, path in self._files.items():
            if path.suffix != suffix:
                continue
            text = (root / path).read_text(encoding="utf-8", errors="replace")
            if symbol not in text:
                continue
            for line, content in enumerate(text.splitlines(), 1):
                if ((file, line) not in known and pattern.search(content)
                        and not content.lstrip().startswith(("def ", "async def ", "#", "//"))):
                    hints.append((file, line, content.strip()[:180]))
        return hints

    def definitions(self, name):
        matches = terse.resolve(self.symbols, name)
        # Graphify matches FILE:NAME by basename, even for a qualified path.
        file, _, _ = name.partition(":")
        if "/" in file:
            matches = [n for n in matches if n.get("source_file") == file]
        return matches

    def _id(self, name, *, exact=False):
        matches = self.definitions(name)
        if len(matches) == 1:
            return matches[0]["id"]
        if matches:
            choices = ", ".join(f"{n['source_file']}:{n.get('source_location', '')}" for n in matches)
            raise ValueError(f"Ambiguous symbol {name}. Use file:Name or file:Class.method. Matches: {choices}")
        if name in self.symbols.nodes:
            return name
        if not exact and ":" not in name:
            node = resolve_seed(self.network, name, self.symbols.root)
            if node is not None:
                return node
        raise LookupError(f"No matching symbol or file: {name}")

    def affected(self, name, *, depth=2, calls_only=False):
        """Direct and transitive consumers, one row per reachable node at its nearest depth."""
        if depth < 1:
            raise ValueError("Expected depth >= 1")
        options = {"relations": terse.CALL_RELATIONS} if calls_only else {}
        hits = affected_nodes(self.network, self._id(name, exact=calls_only), depth=depth, **options)
        result = []
        for hit in hits:
            node = self.network.nodes[hit.node_id]
            result.append(Consumer(hit.via_file or node.get("source_file", ""), hit.via_lines,
                                   node.get("label", hit.node_id), hit.depth, hit.via_relation))
        return sorted(result, key=lambda h: (h.depth, h.file, h.lines, h.label))

    def callers(self, name, *, depth=1):
        return self.affected(name, depth=depth, calls_only=True)

    def path(self, source, target, *, directed=True):
        graph = self.network if directed else self.network.to_undirected(as_view=True)
        try:
            return nx.shortest_path(graph, self._id(source), self._id(target))
        except nx.NetworkXNoPath:
            return []

    def explain(self, name):
        node = self._id(name)
        return {"id": node, **self.network.nodes[node],
                "incoming": sorted(self.network.predecessors(node)),
                "outgoing": sorted(self.network.successors(node))}

    def search(self, question, *, depth=2, budget=2000, dfs=False, seeds=None, context=None,
               exclude=(), no_tests=False, demote_docs=True):
        # The pinned release exposes free-text traversal only through its shared
        # renderer. Do not invoke CLI dispatch or the MCP server with its query log.
        from graphify.serve import _query_graph_text

        graph = self.network.to_undirected(as_view=True)
        if exclude or no_tests:
            patterns = [re.compile(pattern) for pattern in exclude]
            def included(node):
                file = self.network.nodes[node].get("source_file") or ""
                return not ((no_tests and "tests" in Path(file).parts) or any(p.search(file) for p in patterns))
            graph = nx.subgraph_view(graph, filter_node=included)
        text = _query_graph_text(graph, question, mode="dfs" if dfs else "bfs", depth=depth, token_budget=budget,
                                 context_filters=context, seeds=seeds, seed_root=self.symbols.root,
                                 demote_docs=demote_docs)
        if text.startswith(("No matching nodes found.", "No unique node match for --seed:", "Ambiguous:")):
            raise LookupError(text)
        return text

    def report(self, folder):
        from graphify.cluster import cluster, label_communities_by_hub, score_all
        from graphify.detect import classify_file, count_words, FileType
        from graphify.export import to_html
        from graphify.report import generate

        files = [self.symbols.root / path for path in self._files.values()]
        words = sum(count_words(p) for p in files if classify_file(p) == FileType.CODE)
        graph = self.network.to_undirected()
        groups = cluster(graph)
        labels = label_communities_by_hub(graph, groups)
        text = generate(graph, groups, score_all(graph, groups), labels, analyze.god_nodes(graph),
                        analyze.surprising_connections(graph, groups),
                        {"total_files": self._raw["sourceCount"], "total_words": words}, {}, str(self.symbols.root),
                        suggested_questions=analyze.suggest_questions(graph, groups, labels))
        path = folder / "GRAPH_REPORT.md"
        write_text_atomic(path, text)
        if not to_html(graph, groups, str(folder / "graph.html"), community_labels=labels,
                       node_limit=len(graph)):
            raise RuntimeError(f"Graphify skipped HTML export. Markdown report: {path}")
        return path
