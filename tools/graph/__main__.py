"""Explore dependencies among repository tools using Graphify."""

import argparse
import json
import re
import sys

from . import open_graph, prepare, report


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--read-only", action="store_true", help="Use the current snapshot without updating it")
    commands = cli.add_subparsers(dest="operation", required=True)
    for name in ("prepare", "report"):
        commands.add_parser(name)
    for name in ("def", "callers", "affected", "callees", "chain", "importers", "tests", "outline",
                 "path", "explain", "query"):
        cmd = commands.add_parser(name)
        cmd.add_argument("name")
        if name in ("path", "chain"):
            cmd.add_argument("target")
        if name in ("callers", "affected", "query"):
            cmd.add_argument("--depth", type=int, default=1 if name == "callers" else 2)
        if name == "callers":
            cmd.add_argument("--limit", type=int, default=8, help="Maximum additional source hints")
        if name == "path":
            mode = cmd.add_mutually_exclusive_group()
            mode.add_argument("--directed", dest="directed", action="store_true", default=True)
            mode.add_argument("--undirected", dest="directed", action="store_false")
        if name == "explain":
            cmd.add_argument("--all", action="store_true")
        if name == "query":
            cmd.add_argument("--budget", type=int, default=2000)
            cmd.add_argument("--dfs", action="store_true")
            cmd.add_argument("--no-tests", action="store_true")
            cmd.add_argument("--no-doc-demotion", action="store_true")
            for key in ("context", "seed", "exclude"):
                cmd.add_argument("--" + key, action="append", default=[])
    for name in ("god-nodes", "cycles"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--json", action="store_true")
        cmd.add_argument("--top", type=int, default=10 if name == "god-nodes" else 20)
        if name == "cycles":
            cmd.add_argument("--max-length", type=int, default=5)
        else:
            cmd.add_argument("--exclude-hubs", type=float)
    return cli


def _consumers(graph, args):
    calls = args.operation == "callers"
    hits = graph.affected(args.name, depth=args.depth, calls_only=calls)
    for hit in hits:
        location = ",".join(map(str, hit.lines))
        print(f"{hit.depth}  {hit.file}:{location}  {hit.label}  {hit.relation}")
    if not hits:
        print(f"No {args.operation} recorded for {args.name}")
    if calls and args.limit:
        if args.limit < 0:
            raise ValueError("Expected a non-negative hint limit")
        hints = graph.unconfirmed(args.name, hits)
        if hints:
            print(f"{len(hints)} possible extra call sites by name only (graph-miss), showing {min(args.limit, len(hints))}:")
            for file, line, text in hints[:args.limit]:
                print(f"  {file}:{line}  {text}")


def display(graph, args):
    from graphify import analyze, terse

    op = args.operation
    if op in ("callers", "affected"):
        _consumers(graph, args)
    elif op in ("def", "callees", "chain", "importers", "tests", "outline"):
        names = [args.name, args.target] if op == "chain" else [args.name]
        return getattr(terse, "cmd_" + op)(graph.scoped(*names), *names, sys.stdout, sys.stderr)
    elif op == "query":
        print(graph.search(args.name, depth=args.depth, budget=args.budget, dfs=args.dfs,
                           seeds=args.seed, context=args.context, exclude=args.exclude,
                           no_tests=args.no_tests, demote_docs=not args.no_doc_demotion))
    elif op == "path":
        path = graph.path(args.name, args.target, directed=args.directed)
        for node in path:
            data = graph.network.nodes[node]
            print(f"{data.get('source_file', '')}:{data.get('source_location', '')}  {data.get('label', node)}")
        if not path:
            print("No path found")
    elif op == "explain":
        node = graph.explain(args.name)
        print(f"{node.get('label')}  {node.get('source_file')}:{node.get('source_location')}")
        for field in ("incoming", "outgoing"):
            links = node[field]
            print(f"{field} ({len(links)})")
            for link in links if args.all else links[:20]:
                print(f"  {link}")
    elif op == "god-nodes":
        rows = analyze.god_nodes(graph.network, args.top, args.exclude_hubs)
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            for row in rows:
                print(f"{row['degree']}  {row['label']}  {row['id']}")
    elif op == "cycles":
        rows = analyze.find_import_cycles(graph.network, args.max_length, args.top)
        print(json.dumps(rows, indent=2) if args.json else analyze.format_import_cycles_text(rows))
    return 0


def main(argv=None):
    cli = parser()
    args = cli.parse_args(argv)
    if args.operation in ("prepare", "report"):
        if args.read_only:
            cli.error(f"{args.operation} writes output")
        print(prepare() if args.operation == "prepare" else report())
        return 0
    graph = open_graph(read_only=args.read_only)
    if graph.stale:
        print("Stale tools graph. Confirm matches and omissions in current sources.", file=sys.stderr)
    return display(graph, args)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, ImportError, LookupError, re.error) as exc:
        sys.exit(f"Tools graph unavailable: {exc}")
