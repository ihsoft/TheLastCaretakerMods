"""Compare two immutable views of AssetNav's indexed evidence."""

from collections import Counter
from dataclasses import dataclass
import json
import re

from . import compatibility, impact, properties


def build_id(value):
    if not re.fullmatch("[0-9]+", value):
        raise ValueError("Expected a numeric Steam build ID")
    return value


@dataclass(frozen=True)
class Package:
    id: int
    path: str
    name: str | None
    status: str
    exports: int | None
    readable: int | None

    def coverage(self):
        return dict(path=self.path, status=self.status, exports=self.exports, readable=self.readable)


class Catalog:
    def __init__(self, db, expected, schema):
        self.db = db
        row = db.execute("SELECT identity FROM source").fetchone()
        if not row:
            raise ValueError(f"Missing catalog identity for Steam {expected}")
        source = self.source = json.loads(row[0])
        # Schemas 8 and 9 add side tables. The operation sites and all
        # other columns used by this comparison are unchanged since 7.
        supported = range(7, schema + 1) if schema in (8, 9) else (schema,)
        if source.get("steamBuildId") != expected or source.get("schema") not in supported:
            raise ValueError(f"Expected Steam {expected}, AssetNav schema {schema}. Check catalog identity.")
        if not source.get("cueCommit") or not source.get("mapping") or not source.get("engine"):
            raise ValueError(f"Incomplete reader identity for Steam {expected}")
        self.packages, self.unknown = {}, {}
        self.unavailable = dict(db.execute("""SELECT o.src,count(*) FROM scripts s
            JOIN objects o ON o.id=s.object_id WHERE s.state='unavailable' GROUP BY o.src"""))
        rows = db.execute("SELECT id,path,name,status,exports,readable,indexed FROM packages")
        for *values, indexed in rows:
            item = Package(*values)
            if not indexed or item.status not in ("ok", "partial", "failed", "empty"):
                raise ValueError(f"Unfinished catalog for Steam {expected}. Finish indexing before comparison.")
            index = self.packages if item.name else self.unknown
            key = (item.name or item.path).casefold()
            if key in index:
                raise ValueError(f"Ambiguous package identity in Steam {expected}: {key}")
            index[key] = item
        if not self.packages and not self.unknown:
            raise ValueError(f"Empty catalog for Steam {expected}")

    def describe(self):
        counts = Counter(p.status for p in self.packages.values())
        counts.update(p.status for p in self.unknown.values())
        return dict(source=self.source, coverage=dict(counts), unnamed=len(self.unknown),
                    unavailableScripts=sum(self.unavailable.values()))

    def coverage(self, item):
        if item:
            return dict(item.coverage(), unavailableScripts=self.unavailable.get(item.id, 0))


# Compare serialized values and indexed sites, never database row IDs, scan
# timing or byte counts. Read one package at a time, even for a full build.
_TABLES = {
    "exports": (1, """SELECT ordinal,name,type,is_default,template,class_path,super_path,
                default_path,super_name FROM objects WHERE src=?"""),
    "properties": (2, """SELECT o.ordinal,p.key,p.value FROM objects o
                JOIN properties p ON p.owner=o.id WHERE o.src=?"""),
    "dependencies": (3, """SELECT ordinal,field,kind,target,selector
                FROM refs WHERE src=?"""),
    "functions": (1, """SELECT o.ordinal,s.state,s.statements FROM objects o
                JOIN scripts s ON s.object_id=o.id WHERE o.src=?"""),
    "operations": (3, """SELECT o.ordinal,a.field,a.kind,a.statement,a.token,
                a.target,a.owner,a.reference,a.handler,a.binding FROM objects o
                JOIN operations a ON a.object_id=o.id WHERE o.src=?"""),
}


def _preview(row):
    return {k: v[:240] + "..." if isinstance(v, str) and len(v) > 240 else v for k, v in row.items()}


def _changes(db1, db2, a, b, category, limit, parent_gaps):
    size, sql = _TABLES[category]
    left, right = db1.execute(sql, (a.id,)), db2.execute(sql, (b.id,))
    columns = [col[0] for col in left.description]
    before, after = left.fetchall(), right.fetchall()
    if before == after:
        return
    # An expression may emit several operations at one site. Preserve
    # multiplicity, pairing only the remaining rows at the same location.
    def group(rows):
        groups = {}
        for row in rows:
            groups.setdefault(row[:size], []).append(row[size:])
        return groups
    old, new = group(before), group(after)
    samples, counts = [], Counter()
    for location in sorted(old.keys() | new.keys()):
        x, y = old.get(location, []), new.get(location, [])
        if x == y:
            continue
        # The schema 6 upgrade populated super_name only for generated
        # classes with native parents. A retry can fill other names later.
        if category == "exports" and x and y and x[0][:-1] == y[0][:-1] and None in (x[0][-1], y[0][-1]):
            parent_gaps["after" if y[0][-1] is None else "before"] += 1
            continue
        if category == "properties" and x and y and properties._equals(
                properties._literal(x[0][0]), properties._literal(y[0][0])):
            continue
        removed, added = Counter(x), Counter(y)
        x, y = list((removed - added).elements()), list((added - removed).elements())
        for i in range(max(len(x), len(y))):
            action = "added" if i >= len(x) else "removed" if i >= len(y) else "changed"
            counts[action] += 1
            if len(samples) < limit:
                sample = dict(zip(columns[:size], location), change=action)
                if i < len(x):
                    sample["before"] = _preview(dict(zip(columns[size:], x[i])))
                if i < len(y):
                    sample["after"] = _preview(dict(zip(columns[size:], y[i])))
                samples.append(sample)
    if counts:
        return dict(counts=dict(counts), examples=samples, truncated=counts.total() > limit)


def _pair_packages(before, after):
    # Failed headers may have only a container path. Do not treat a lost
    # package name as an addition or removal.
    left, right = before.unknown.copy(), after.unknown.copy()
    for key in sorted(before.packages.keys() | after.packages.keys()):
        a, b = before.packages.get(key), after.packages.get(key)
        if not a:
            a = left.pop(b.path.casefold(), None)
        if not b:
            b = right.pop(a.path.casefold(), None)
        yield (b and b.name) or a.name, a, b
    for path in sorted(left.keys() | right.keys()):
        yield None, left.get(path), right.get(path)


def compare(before, after, mods, args, snapshots=()):
    limit = args.limit or 20
    reader = [key for key in ("engine", "cueCommit", "acl", "strict")
              if before.source.get(key) != after.source.get(key)]
    pairs = _pair_packages(before, after)
    if args.package:
        term = args.package.casefold()
        pairs = [(n, a, b) for n, a, b in pairs if n and
                 (n.casefold() if term.startswith("/") else n.rsplit("/", 1)[-1].casefold()) == term]
        if len(pairs) != 1:
            raise ValueError(f"Expected one package in the combined inventory for {args.package!r}, found {len(pairs)}")
    results, excluded, changed, states = [], [], set(), {}
    summary, categories, parent_gaps = Counter(), Counter(), Counter()
    for name, a, b in pairs:
        if not name or any(p and (not p.name or p.status not in ("ok", "empty") or p.id in source.unavailable)
                           for p, source in ((a, before), (b, after))):
            summary["inconclusive"] += 1
            if name:
                states[name.casefold()] = "inconclusive"
            left, right = before.coverage(a), after.coverage(b)
            excluded.append(dict(package=name, before=left, after=right, coverageChanged=left != right))
            continue
        details = {}
        if a and b:
            for category in _TABLES:
                diff = _changes(before.db, after.db, a, b, category, limit if len(results) < limit else 0,
                                parent_gaps)
                if diff:
                    details[category] = diff
            if not details:
                summary["unchanged"] += 1
                states[name.casefold()] = "unchanged"
                continue
            categories.update(details.keys())
            action = "changed"
        else:
            action = "added" if b else "removed"
        summary[action] += 1
        states[name.casefold()] = action
        changed.add(name.casefold())
        if len(results) < limit:
            results.append(dict(package=name, change=action, before=a and a.coverage(),
                                after=b and b.coverage(), differences=details))
    excluded.sort(key=lambda item: not item["coverageChanged"])
    return dict(action="compare", before=before.describe(), after=after.describe(),
                mappingPathChanged=before.source["mapping"] != after.source["mapping"],
                missingParentNames=dict(parent_gaps),
                readerChanges=reader, evidence="reader-dependent" if reader else "indexed",
                summary=dict(summary), packagesByCategory=dict(categories),
                results=results, truncated=len(changed) > limit,
                coverageChanges=sum(item["coverageChanged"] for item in excluded),
                inconclusive=excluded[:limit], inconclusiveTruncated=len(excluded) > limit,
                compatibility=compatibility.review(before, after, snapshots, states, limit,
                                                    focused=bool(args.package)),
                modReview=impact.review(before, after, mods, changed, args.depth, limit))
