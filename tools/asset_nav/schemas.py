"""Compare local USMAP layouts and trace inheritance and embedded struct types."""

from collections import Counter, defaultdict, deque

from tools.voyage_tools.assets import mappings
from tools.voyage_tools.paths import REPO
from tools.voyage_tools.reflection import Mappings
from . import native


def _fields(schema):
    return {p.name: p for p in schema.properties} if schema else {}


def _slot(prop):
    if prop:
        return dict(slot=prop.index, extent=prop.array_size, type=str(prop.type))


def _layout(schema):
    if schema:
        return dict(parent=schema.parent, slots=schema.slots)


def _difference(old, new):
    # EATR metadata can differ or be absent without changing the serialized layout.
    left, right = _fields(old), _fields(new)
    fields = []
    for name in dict.fromkeys([*right, *left]):
        a, b = left.get(name), right.get(name)
        change = "added" if not a else "removed" if not b else "changed"
        if a and b and a.type == b.type and a.array_size == b.array_size:
            if a.index == b.index:
                continue
            change = "shifted"
        fields.append(dict(field=name, change=change, before=_slot(a), after=_slot(b)))
    if not fields and _layout(old) == _layout(new):
        return
    return dict(change="added" if not old else "removed" if not new else "changed",
                before=_layout(old), after=_layout(new), fields=fields)


def _structs(prop_type):
    if prop_type.kind == "Struct":
        yield prop_type.name
    for arg in prop_type.arguments:
        yield from _structs(arg)


class Routes:
    """One witness per changed schema and outer field, without crossing builds."""

    def __init__(self, mapping, targets):
        self.types = mapping.types
        self.targets = targets & self.types.keys()
        self.cache = {}
        self.edges = defaultdict(list)
        reverse = defaultdict(set)
        for name, schema in self.types.items():
            if schema.parent:
                self.edges[name].append((None, schema.parent))
            for prop in schema.properties:
                for item in _structs(prop.type):
                    self.edges[name].append((prop.name, item))
            for _, item in self.edges[name]:
                reverse[item].add(name)
        self.reachable = set(self.targets)
        queue = deque(sorted(self.targets))
        while queue:
            for owner in reverse[queue.popleft()] - self.reachable:
                self.reachable.add(owner)
                queue.append(owner)

    def paths(self, root):
        if root not in self.reachable:
            return ()
        if root in self.cache:
            return self.cache[root]
        results = []
        queue = deque([(root, None, [root])])
        seen = set()
        while queue:
            name, field, path = queue.popleft()
            if (name, field) in seen:
                continue
            seen.add((name, field))
            if name in self.targets:
                results.append(dict(schema=name, path=path, field=field))
            for prop, target in self.edges[name]:
                if target in self.reachable and target not in path:
                    step = [f"{name}.{prop}", target] if prop else [target]
                    queue.append((target, field or prop, path + step))
        self.cache[root] = results
        return results

    def lineage(self, name):
        # USMAP slots for inherited declarations start after the child's
        # entire local span, including gaps and static array elements.
        rows, seen, offset = [], set(), 0
        while name:
            if name in seen or name not in self.types:
                if rows:
                    rows.append(dict(type=name, stop="cycle" if name in seen else "missing"))
                break
            seen.add(name)
            schema = self.types[name]
            rows.append(dict(type=name, offset=offset, slots=schema.slots))
            offset += schema.slots
            name = schema.parent
        return rows

    def exports(self, db, limit, package=None):
        sql = """SELECT p.name,o.id,o.ordinal,o.name,o.type
                 FROM packages p JOIN objects o ON p.id=o.src"""
        params = ()
        if package:
            sql += " WHERE p.name=? COLLATE NOCASE"
            params = (package,)
        sql += " ORDER BY p.name,o.ordinal"
        matches, packages, missing = [], set(), Counter()
        scanned = affected = 0
        for pkg, key, ordinal, obj, kind in db.execute(sql, params):
            scanned += 1
            if kind not in self.types:
                missing[kind or "<unknown>"] += 1
                continue
            routes = self.paths(kind)
            if not routes:
                continue
            fields = {s.casefold() for s, in db.execute(
                "SELECT key FROM properties WHERE owner=?", (key,))} if any(r["field"] for r in routes) else set()
            # A declared nested type alone is too weak. Require a serialized
            # top-level property. A container can still be empty.
            visible = [r for r in routes if not r["field"] or r["field"].casefold() in fields]
            if not visible:
                continue
            affected += 1
            packages.add(pkg)
            if len(matches) < limit:
                matches.append(dict(package=pkg, ordinal=ordinal, object=obj, type=kind,
                                    routes=visible[:limit], truncated=len(visible) > limit))
        return dict(match="type-name", readable=scanned, unmapped=missing.total(),
                    unmappedTypes=dict(missing.most_common(limit)), unmappedTypesTruncated=len(missing) > limit,
                    packages=len(packages), exports=affected, examples=matches, truncated=affected > limit)


class Comparison:
    def __init__(self, left, right, selected=None):
        names = sorted(left.types.keys() | right.types.keys())
        if selected and selected not in names:
            raise ValueError(f"Unknown USMAP type {selected!r} in both builds")
        self.changes = {}
        for name in names:
            diff = _difference(left.types.get(name), right.types.get(name))
            if diff:
                self.changes[name] = diff
        self.selected = selected
        targets = {selected} if selected else self.changes.keys()
        self.before = Routes(left, targets)
        self.after = Routes(right, targets)

    def summary(self):
        return dict(Counter(v["change"] for v in self.changes.values()))

    def report(self, limit):
        rows = []
        names = [self.selected] if self.selected else list(self.changes)
        for name in names[:limit]:
            item = self.changes.get(name)
            if item is None:
                item = dict(change="unchanged", before=_layout(self.before.types[name]),
                            after=_layout(self.after.types[name]), fields=[])
            fields = item["fields"]
            rows.append(dict(item, type=name, fields=fields[:limit], truncated=len(fields) > limit))
        result = dict(summary=self.summary(), results=rows, truncated=len(names) > limit)
        if self.selected:
            result["summary"] = {rows[0]["change"]: 1}
            result["lineage"] = dict(before=self.before.lineage(self.selected),
                                     after=self.after.lineage(self.selected))
        return result


def load(before, after, selected=None, catalogs=()):
    paths = [mappings(build) for build in (before, after)]
    for catalog, path in zip(catalogs, paths):
        if REPO / catalog.source["mapping"] != path:
            raise ValueError(f"Reviewed mapping differs from catalog for {catalog.source['steamBuildId']}")
        native.check_mapping(catalog.db, catalog.source)
    left = Mappings.read(paths[0])
    right = left if paths[0] == paths[1] else Mappings.read(paths[1])
    return Comparison(left, right, selected)
