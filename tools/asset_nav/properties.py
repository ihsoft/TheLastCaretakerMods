"""Serialized property values and their export-level template chains."""

from decimal import Decimal
import json
import re

from .graph import package_key
from .selection import PackagePage


def create(db):
    db.execute("ALTER TABLE packages ADD COLUMN indexed INTEGER NOT NULL DEFAULT 0")
    db.execute("""CREATE TABLE objects(
        id INTEGER PRIMARY KEY, src INTEGER NOT NULL, ordinal INTEGER NOT NULL,
        name TEXT, type TEXT, is_default INTEGER, template TEXT, class_path TEXT,
        super_path TEXT, default_path TEXT, super_name TEXT, UNIQUE(src,ordinal))""")
    db.execute("""CREATE TABLE properties(
        owner INTEGER NOT NULL, key TEXT COLLATE NOCASE NOT NULL, value TEXT NOT NULL,
        PRIMARY KEY(owner,key)) WITHOUT ROWID""")
    db.execute("CREATE INDEX by_property ON properties(key,owner)")
    db.execute("""CREATE TABLE bases(
        child INTEGER PRIMARY KEY, parent INTEGER, via TEXT NOT NULL, reference TEXT)""")
    db.execute("CREATE INDEX descendants ON bases(parent)")


def _path(ref):
    if ref is None:
        return None
    if isinstance(ref, dict):
        return ref.get("ObjectPath") or ""
    return ""


def _class_path(value):
    match = re.fullmatch(r"[^']+'(/[^']+)'", value or "")
    return match[1] if match else None


def store(db, src, package):
    for ordinal, obj in package.exports.items():
        fields = obj.get("Properties")
        if fields is None:
            fields = {}
        if not isinstance(fields, dict):
            raise ValueError(f"Unexpected Properties in {package.name} export {ordinal}")
        parent = obj.get("Super") or obj.get("SuperStruct")
        key = db.execute("""INSERT INTO objects(src,ordinal,name,type,is_default,template,
                            class_path,super_path,default_path,super_name) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                         (src, ordinal, obj.get("Name"), obj.get("Type"),
                          "RF_ClassDefaultObject" in (obj.get("Flags") or ""),
                          _path(obj.get("Template")), _class_path(obj.get("Class")),
                          _path(parent), _path(obj.get("ClassDefaultObject")),
                          parent.get("ObjectName") if isinstance(parent, dict) else None)).lastrowid
        if fields:
            db.executemany("INSERT INTO properties VALUES (?,?,?)",
                           ((key, field, json.dumps(value, separators=(",", ":")))
                            for field, value in fields.items()))


def remove(db, src):
    db.execute("DELETE FROM properties WHERE owner IN (SELECT id FROM objects WHERE src=?)", (src,))
    db.execute("DELETE FROM objects WHERE src=?", (src,))


def _parents(db):
    # Resolve only explicit indices or an exact generated class path. Never
    # match by a component name or use a CDO in place of a missing template.
    packages = {i: name for i, name in db.execute("SELECT id,name FROM packages WHERE name IS NOT NULL")}
    by_path = {}
    defaults = set()
    for key, src, ordinal, default in db.execute("SELECT id,src,ordinal,is_default FROM objects"):
        by_path[f"{packages[src]}.{ordinal}".casefold()] = key
        if default:
            defaults.add(key)

    classes = {}
    for src, ordinal, name, parent, cdo in db.execute(
            "SELECT src,ordinal,name,super_path,default_path FROM objects WHERE default_path IS NOT NULL"):
        classes[f"{packages[src]}.{ordinal}".casefold()] = (parent, cdo)
        if name:
            path = f"{packages[src]}.{name}".casefold()
            classes[path] = None if path in classes else (parent, cdo)

    for key, template, cls in db.execute("SELECT id,template,class_path FROM objects"):
        if template is not None:
            parent = by_path.get(template.casefold())
            yield key, parent, "template" if parent else "missing-template", template
            continue
        if not cls or cls.startswith("/Script/"):
            yield key, None, "native" if cls else "end", cls
            continue
        entry = classes.get(cls.casefold())
        if not entry:
            yield key, None, "missing-class", cls
            continue
        parent_class, cdo = entry
        via = "class-default"
        if key in defaults:
            if not parent_class or parent_class.startswith("/Script/"):
                yield key, None, "native" if parent_class else "end", parent_class
                continue
            base = classes.get(parent_class.casefold())
            if not base:
                yield key, None, "missing-super", parent_class
                continue
            via, cdo = "super-default", base[1]
        parent = by_path.get(cdo.casefold())
        if parent not in defaults:
            yield key, None, "missing-default", cdo
        else:
            yield key, parent, via, cdo


def resolve(db):
    with db:
        db.execute("DELETE FROM bases")
        db.executemany("INSERT INTO bases VALUES (?,?,?,?)", _parents(db))


def counts(db):
    return dict(objects=db.execute("SELECT count(*) FROM objects").fetchone()[0],
                localFields=db.execute("SELECT count(*) FROM properties").fetchone()[0],
                pending=db.execute("SELECT count(*) FROM packages WHERE indexed=0").fetchone()[0],
                ancestry=dict(db.execute("SELECT via,count(*) FROM bases GROUP BY via")))


def _describe(row):
    package, ordinal, name, typ, default = row
    return dict(package=package, ordinal=ordinal, name=name, type=typ, cdo=bool(default))


def _chain(db, start):
    nodes = []
    seen = set()
    key = start
    while key is not None:
        if key in seen:
            return nodes, "cycle"
        seen.add(key)
        row = db.execute("""SELECT p.name,o.ordinal,o.name,o.type,o.is_default,b.parent,b.via,b.reference
                            FROM objects o JOIN packages p ON p.id=o.src JOIN bases b ON b.child=o.id
                            WHERE o.id=?""", (key,)).fetchone()
        if not row:
            raise ValueError("Incomplete template index. Resume the AssetNav build.")
        node = _describe(row[:5])
        node.update(via=row[6], reference=row[7])
        nodes.append((key, node))
        key = row[5]
    return nodes, nodes[-1][1]["via"]


def _split(field):
    if not field.startswith("/Properties/"):
        return field, ()
    parts = [p.replace("~1", "/").replace("~0", "~") for p in field.split("/")[2:]]
    return parts[0], tuple(parts[1:])


def _nested(value, parts):
    if not parts:
        return value
    item = json.loads(value)
    for part in parts:
        if isinstance(item, dict) and part in item:
            item = item[part]
        elif isinstance(item, list) and re.fullmatch(r"0|[1-9][0-9]*", part) and int(part) < len(item):
            item = item[int(part)]
        else:
            return None
    return json.dumps(item, separators=(",", ":"))


def _display(value, full):
    if value is None:
        return dict(missingMember=True)
    if not full and len(value) > 800:
        return dict(preview=value[:800], truncated=True)
    return dict(value=json.loads(value))


def _origin(inherited, shadows):
    if inherited:
        return "inherited"
    return "override" if shadows else "local"


def _lookup(db, start, field, limit, full):
    chain, stop = _chain(db, start)
    root, parts = _split(field) if field is not None else (None, ())
    declarations = {}
    for depth, (owner, node) in enumerate(chain):
        if field is None:
            rows = db.execute("SELECT key,value FROM properties WHERE owner=?", (owner,))
        else:
            rows = db.execute("SELECT key,value FROM properties WHERE owner=? AND key=?", (owner, root))
        for key, value in rows:
            declarations.setdefault(key.casefold(), []).append((key, depth, _nested(value, parts)))
    result = dict(chain=[node for _, node in chain], stoppedAt=stop)
    if field is not None:
        matches = next(iter(declarations.values()), [])
        result.update(field=field, found=bool(matches and matches[0][2] is not None))
        if matches:
            result.update(origin=_origin(matches[0][1] > 0, len(matches) > 1),
                          declarations=[dict(depth=d, **_display(v, full)) for _, d, v in matches])
        return result
    fields = []
    for _, matches in sorted(declarations.items()):
        name, depth, value = matches[0]
        fields.append(dict(field=name, depth=depth, origin=_origin(depth > 0, len(matches) > 1),
                           shadows=len(matches) - 1, **_display(value, full)))
        if len(fields) == limit:
            break
    return dict(**result, total=len(declarations), truncated=len(declarations) > limit, results=fields)


def _equals(left, right):
    # Decimal removes spelling differences without rounding large integers.
    # Check types recursively because Python otherwise treats False as 0.
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_equals(left[k], right[k]) for k in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(_equals(a, b) for a, b in zip(left, right))
    return left == right


def _literal(value):
    return json.loads(value, parse_int=Decimal, parse_float=Decimal)


def _search(db, field, typ, value, local, overrides, limit, full, owners):
    # Propagate each declaration through descendants until another local
    # value shadows it. UNION also bounds cycles. Filter values afterwards
    # so a non-matching override cannot expose a matching ancestor.
    root, parts = _split(field)
    filters, parameters = [], [root, root]
    if typ:
        filters.append("o.type=? COLLATE NOCASE")
        parameters.append(typ)
    if local or overrides:
        filters.append("h.child=h.origin")
    if overrides:
        filters.append("shadow.origin IS NOT NULL AND shadow.origin<>h.child")
    if value is not None:
        try:
            literal = _literal(value)
        except ValueError:
            literal = value
    if parts or value is not None:
        # Test each declaring object once, even for widely inherited values.
        def matches(raw):
            member = _nested(raw, parts)
            return member is not None and (value is None or _equals(_literal(member), literal))
        db.create_function("matches_property", 1, matches)
        filters.append("h.origin IN (SELECT owner FROM properties WHERE key=? AND matches_property(value))")
        parameters.append(root)
    where = " AND ".join(filters) or "1"
    rows = db.execute(f"""WITH RECURSIVE hits(child,origin) AS (
        SELECT owner,owner FROM properties WHERE key=?
        UNION
        SELECT b.child,h.origin FROM hits h JOIN bases b ON b.parent=h.child
        WHERE NOT EXISTS(SELECT 1 FROM properties q WHERE q.owner=b.child AND q.key=?)
    )
    SELECT p.name,o.ordinal,o.name,o.type,o.is_default,base.name,d.ordinal,
           h.child=h.origin,shadow.origin IS NOT NULL AND shadow.origin<>h.child,h.origin
    FROM hits h JOIN objects o ON o.id=h.child JOIN packages p ON p.id=o.src
    JOIN objects d ON d.id=h.origin JOIN packages base ON base.id=d.src
    JOIN bases b ON b.child=h.child LEFT JOIN hits shadow ON shadow.child=b.parent
    WHERE {where} ORDER BY p.name,o.ordinal""", parameters)
    hits = PackagePage(limit, owners)
    for row in rows:
        hits.add(row[0], row)
    result = hits.result()
    results = []
    for row in result["results"]:
        raw, = db.execute("SELECT value FROM properties WHERE owner=? AND key=?", (row[9], root)).fetchone()
        results.append(dict(**_describe(row[:5]), source=row[5], sourceOrdinal=row[6],
                            origin=_origin(not row[7], row[8]), **_display(_nested(raw, parts), full)))
    return dict(result, field=field, results=results)


def _export_hint(db, row):
    key, _, ordinal, name, typ, default = row
    label = f"#{ordinal} {name} ({typ})" + (" CDO" if default else "")
    # Saved UMG assets can have identically named slots in two widget trees.
    content = db.execute("""SELECT json_extract(value,'$.ObjectName') FROM properties
                            WHERE owner=? AND key='Content'""", (key,)).fetchone()
    if content and isinstance(content[0], str):
        label += f" Content={content[0][:160]}"
    return label


def query(db, args, *, owners=None):
    limit = args.limit or 20
    if db.execute("SELECT 1 FROM packages WHERE indexed=0 LIMIT 1").fetchone() or not db.execute(
            "SELECT 1 FROM bases LIMIT 1").fetchone():
        raise ValueError("Property indexing is unfinished. Resume the build or inspect the asset directly.")
    if args.action == "search":
        return _search(db, args.names[0], args.type, args.value, args.local, args.overrides, limit, args.full, owners)
    src, package, status = package_key(db, args.names[0])
    rows = db.execute("""SELECT o.id,p.name,o.ordinal,o.name,o.type,o.is_default
                         FROM objects o JOIN packages p ON o.src=p.id
                         WHERE o.src=? ORDER BY ordinal""", (src,))
    matches = [r for r in rows if (args.export is None or r[2] == args.export)
               and (args.object is None or r[3] == args.object) and (not args.cdo or r[5])
               and (args.type is None or (r[4] or "").casefold() == args.type.casefold())]
    info = dict(package=package, status=status)
    if args.action == "objects":
        return dict(**info, total=len(matches), truncated=len(matches) > limit,
                    results=[_describe(r[1:]) for r in matches[:limit]])
    if len(matches) != 1:
        examples = "; ".join(_export_hint(db, row) for row in matches[:5])
        if len(matches) > 5:
            examples += f" (+{len(matches) - 5} more)"
        raise ValueError(f"{len(matches)} matching readable exports in {package} ({status}). "
                         + (f"{examples}. Choose --export N (MCP: export=N), or narrow with objects."
                            if matches else "Use objects to check names, types and export numbers."))
    field = args.names[1] if args.action == "get" else None
    return dict(**info, **_lookup(db, matches[0][0], field, limit, args.full))
