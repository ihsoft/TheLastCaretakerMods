"""Bounded Blueprint call traversal, keeping receiver, implementation and event entry distinct."""

from collections import Counter, defaultdict, deque
from dataclasses import dataclass
import json

from tools import asset_call_sites, asset_native
from tools.asset_graph import package_key


@dataclass(frozen=True)
class Function:
    key: int
    package: str
    ordinal: int
    name: str
    state: str
    receiver: str
    entry: int | None

    def describe(self):
        result = dict(package=self.package, ordinal=self.ordinal, function=self.name)
        if self.receiver != self.package:
            result["receiverPackage"] = self.receiver
        if self.entry is not None:
            result["entry"] = self.entry
        return result


class Graph:
    def __init__(self, db):
        self.db = db
        self.classes = {}
        self.flows = {}
        self.spellings = None

    def hints(self, name):
        # Same-name exports are useful leads, never traversal edges.
        if self.spellings is None:
            self.spellings = defaultdict(list)
            for package, ordinal, function in self.db.execute("""SELECT p.name,o.ordinal,o.name
                    FROM scripts s JOIN objects o ON s.object_id=o.id JOIN packages p ON o.src=p.id
                    WHERE o.name IS NOT NULL ORDER BY p.name,o.ordinal"""):
                self.spellings[function.casefold()].append(dict(package=package, ordinal=ordinal))
        matches = self.spellings[name.casefold()]
        return dict(total=len(matches), examples=matches[:3])

    def hierarchy(self, package):
        if package not in self.classes:
            chain, _ = asset_native._lineage(self.db, package)
            self.classes[package] = [c for c in chain if c["source"] == "Blueprint"]
        return self.classes[package]

    def lookup(self, receiver, name, entry=None):
        for owner in self.hierarchy(receiver):
            rows = self.db.execute("""SELECT o.id,o.ordinal,o.name,s.state FROM packages p
                JOIN objects o ON o.src=p.id JOIN scripts s ON s.object_id=o.id
                WHERE p.name=? AND o.name=? COLLATE NOCASE""", (owner["package"], name)).fetchall()
            if len(rows) > 1:
                return None, "ambiguous-function"
            if rows:
                key, ordinal, actual, state = rows[0]
                return Function(key, owner["package"], ordinal, actual, state, receiver, entry), None
        return None, "no-blueprint-implementation"

    def resolve(self, caller, token, name, reference, receiver, entry):
        if not name:
            return None, "missing-name"
        if reference and reference.startswith("/Script/"):
            return None, "native"
        if receiver is None:
            return None, "missing-call-info"
        if reference:
            # Explicit function identity wins over a same-name override.
            package, _, selector = reference.rpartition(".")
            if not selector.isdecimal():
                return None, "invalid-reference"
            row = self.db.execute("""SELECT o.id,p.name,o.ordinal,o.name,s.state FROM packages p
                JOIN objects o ON o.src=p.id JOIN scripts s ON s.object_id=o.id
                WHERE p.name=? AND o.ordinal=? AND o.name=? COLLATE NOCASE""",
                                  (package, selector, name)).fetchone()
            if not row:
                return None, "unmatched-reference"
            same = receiver == "self" and any(c["package"] == row[1] for c in self.hierarchy(caller.receiver))
            return Function(*row, caller.receiver if same else row[1], entry), "direct"
        if token not in ("EX_LocalVirtualFunction", "EX_VirtualFunction"):
            return None, "missing-reference"
        if receiver == "self":
            package = caller.receiver
        else:
            package, _, selector = receiver.rpartition(".")
            if not package.startswith("/") or not selector:
                return None, "unknown-receiver"
            found = self.db.execute("""SELECT p.name FROM packages p JOIN objects o ON p.id=o.src
                WHERE p.name=? AND o.default_path IS NOT NULL AND (o.ordinal=? OR o.name=?)""",
                                    (package, selector, selector)).fetchall()
            if len(found) != 1:
                return None, "unknown-receiver"
            package = found[0][0]
            selected = self.hierarchy(package)[0]
            if selector not in (str(selected["ordinal"]), selected["name"]):
                return None, "ambiguous-receiver"
        target, reason = self.lookup(package, name, entry)
        if not target:
            return None, reason
        return target, "virtual" if target.package == package else "inherited-virtual"

    def scope(self, fn):
        if fn.state != "decoded":
            return set(), {fn.state}
        if not fn.name.startswith("ExecuteUbergraph_"):
            return None, set()
        if fn.entry is None:
            return set(), {"missing-entry"}
        if fn.key not in self.flows:
            row = self.db.execute("SELECT instructions FROM ubergraphs WHERE object_id=?", (fn.key,)).fetchone()
            self.flows[fn.key] = json.loads(row[0]) if row else []
        return asset_call_sites.reachable(self.flows[fn.key], fn.entry)

    def edges(self, fn, scope):
        rows = self.db.execute("""SELECT a.statement,a.field,a.token,a.target,a.owner,a.reference,i.receiver,i.entry
            FROM operations a LEFT JOIN call_info i USING(object_id,field)
            WHERE a.object_id=? AND a.kind='call' ORDER BY a.rowid""", (fn.key,))
        for pc, field, token, name, owner, ref, receiver, entry in rows:
            if scope is not None and pc not in scope:
                continue
            dest, match = self.resolve(fn, token, name, ref, receiver, entry)
            site = dict(statement=pc, field=field, token=token)
            if ref:
                site["reference"] = ref
            if receiver and receiver != "self":
                site["receiver"] = receiver
            target = dest.describe() if dest else dict(function=name, owner=owner)
            yield dict(source=fn.describe(), site=site, target=target, match=match), dest


def query(db, args):
    if args.depth < 1:
        raise ValueError("Call depth must be positive")
    graph = Graph(db)
    _, package, _ = package_key(db, args.names[0])
    root, reason = graph.lookup(package, args.names[1], args.entry)
    if not root:
        raise ValueError(f"Cannot start Blueprint traversal: {reason} in {package}")
    if root.name.startswith("ExecuteUbergraph_") != (args.entry is not None):
        raise ValueError("Use --entry only for ExecuteUbergraph, where an event offset is required")
    path = args.action == "callpath"
    goal = args.names[2].casefold() if path else None
    owner = package_key(db, args.target_package)[1] if path and args.target_package else None
    result = dict(root=root.describe(), evidence="static", depth=args.depth, results=[], truncated=False)
    queue = deque([(root, [])])
    visited, stops = {root}, Counter()
    while queue:
        current, route = queue.popleft()
        scope, gaps = graph.scope(current)
        if current == root and gaps and not scope:
            raise ValueError("Cannot trace entry: " + ", ".join(sorted(gaps)))
        if route and gaps:
            route[-1]["gaps"] = sorted(gaps)
        stops.update(gaps)
        for edge, dest in graph.edges(current, scope):
            edge["depth"] = len(route) + 1
            match = edge["match"]
            if not dest and match != "native":
                stops[match] += 1
            if path:
                target = edge["target"]
                if ((dest or match == "native") and target["function"].casefold() == goal
                        and (not owner or target.get("package") == owner)):
                    return dict(result, found=True, results=route + [edge], stops=dict(stops))
            else:
                if args.hide_native and match == "native":
                    continue
                if len(result["results"]) == (args.limit or 20):
                    return dict(result, truncated=True, stops=dict(stops))
                if match in ("unknown-receiver", "ambiguous-receiver", "ambiguous-function"):
                    edge["nameOnly"] = graph.hints(edge["target"]["function"])
                result["results"].append(edge)
            if not dest:
                continue
            if dest in visited:
                edge["stop"] = "already-visited"
            elif edge["depth"] == args.depth:
                edge["stop"] = "depth"
                stops["depth"] += 1
            else:
                visited.add(dest)
                queue.append((dest, route + [edge]))
    if path:
        result["found"] = False
    return dict(result, stops=dict(stops))
