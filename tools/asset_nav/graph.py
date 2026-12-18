"""Package links backed by field-level evidence in inspected Voyage exports."""

import base64
from collections import deque
import gzip
import json
from pathlib import Path
import re
import tempfile

from .selection import PackagePage


TYPED_PATH = re.compile(r"[\w.]+\'(/[^']+)\'")
KINDS = ("object", "soft", "typed", "table", "import", "soft-path")


def _fields(value, pointer=""):
    # RFC 6901 pointers are relative to one export. Keep array indices even
    # when several fields or elements point to the same target.
    if isinstance(value, list):
        for i, child in enumerate(value):
            if isinstance(child, (dict, list)):
                yield from _fields(child, f"{pointer}/{i}")
            elif isinstance(child, str) and "'" in child and (m := TYPED_PATH.fullmatch(child)):
                yield f"{pointer}/{i}", "typed", m[1]
    elif isinstance(value, dict):
        for key, child in value.items():
            if isinstance(child, (dict, list)):
                yield from _fields(child, pointer + "/" + key.replace("~", "~0").replace("/", "~1"))
            elif isinstance(child, str):
                if key == "ObjectPath" and "ObjectName" in value:
                    yield pointer + "/ObjectPath", "object", child
                elif key == "AssetPathName":
                    sub = value.get("SubPathString")
                    yield pointer + "/AssetPathName", "soft", child + (":" + sub if sub else "")
                elif key == "TableId":
                    yield pointer + "/TableId", "table", child
                elif "'" in child and (m := TYPED_PATH.fullmatch(child)):
                    yield pointer + "/" + key.replace("~", "~0").replace("/", "~1"), "typed", m[1]


def references(package):
    """Yield only cross-package paths. Resolution waits for all headers."""
    if not package.name:
        return
    source = package.name.casefold()
    for ordinal, obj in package.exports.items():
        for pointer, kind, path in _fields(obj):
            if not path.startswith("/") or path.startswith("/Script/"):
                continue
            target = path.partition(".")[0].partition(":")[0]
            if target.casefold() != source:
                yield ordinal, pointer, kind, target, path[len(target):]


def create_graph(db):
    db.execute("CREATE UNIQUE INDEX package_name ON packages(name COLLATE NOCASE)")
    db.execute("""CREATE TABLE refs(
        src INTEGER NOT NULL, ordinal INTEGER NOT NULL, field TEXT NOT NULL,
        kind TEXT NOT NULL, target TEXT COLLATE NOCASE NOT NULL, selector TEXT NOT NULL)""")
    db.execute("CREATE INDEX outgoing ON refs(src,target)")
    db.execute("CREATE INDEX incoming ON refs(target,src)")
    db.execute("""CREATE VIEW edges AS
        SELECT r.src, p.id AS dst, count(*) AS occurrences
        FROM refs r JOIN packages p ON p.name=r.target COLLATE NOCASE
        GROUP BY r.src,r.target""")


def graph_counts(db):
    counts = dict(db.execute("SELECT kind,count(*) FROM refs GROUP BY kind"))
    links, matched = db.execute("SELECT count(*),coalesce(sum(occurrences),0) FROM edges").fetchone()
    return dict(links=links, resolved=matched, unresolved=sum(counts.values()) - matched,
                occurrencesByKind=counts)


def package_key(db, name):
    if name.startswith("/"):
        rows = db.execute("SELECT id,name,status FROM packages WHERE name=?", (name,)).fetchall()
    else:
        rows = db.execute("""SELECT id,name,status FROM packages
                             WHERE substr(name,-length(?))=? COLLATE NOCASE ORDER BY name""",
                          ("/" + name, "/" + name)).fetchall()
    if not rows:
        raise ValueError(f"Unknown package {name!r}. Use find to search for a fragment.")
    if len(rows) != 1:
        raise ValueError(f"Ambiguous package {name!r}: {len(rows)} matches. Use a full package path. "
                         + ", ".join(row[1] for row in rows[:5])
                         + (f" (+{len(rows) - 5} more, use find)" if len(rows) > 5 else ""))
    return rows[0]


def _neighbors(db, node, reverse, kind):
    # Both directions group indexed occurrences into one hop per neighbor.
    join, where, key = ("p.id=r.src", "r.target=?", node[1]) if reverse else (
        "p.name=r.target", "r.src=?", node[0])
    if kind:
        where += " AND r.kind=?"
    return db.execute(f"""SELECT p.id,p.name,p.status,count(*),min(r.rowid)
                          FROM refs r JOIN packages p ON {join}
                          WHERE {where} GROUP BY p.id ORDER BY p.name""",
                      (key, kind) if kind else (key,))


def _evidence(db, rowid):
    ordinal, field, kind, target, selector = db.execute(
        "SELECT ordinal,field,kind,target,selector FROM refs WHERE rowid=?", (rowid,)).fetchone()
    return dict(ordinal=ordinal, field=field, kind=kind, reference=target + selector)


def _hop(db, source, target, count, witness):
    return dict(source=source[1], target=target[1], sourceStatus=source[2], targetStatus=target[2],
                occurrences=count, example=_evidence(db, witness))


def _walk(db, start, reverse, goal, depth, kind, limit, owners):
    queue = deque([(start, 0)])
    seen = {start[0]}
    previous = {}
    hits = PackagePage(limit, owners)
    while queue:
        node, distance = queue.popleft()
        if goal and node == goal:
            chain = []
            while node != start:
                parent, count, witness = previous[node]
                chain.append(_hop(db, parent, node, count, witness))
                node = parent
            return dict(found=True, distance=len(chain), hops=chain[::-1])
        if distance == depth:
            continue
        for key, name, status, count, witness in _neighbors(db, node, reverse, kind):
            if key in seen:
                continue
            seen.add(key)
            other = (key, name, status)
            queue.append((other, distance + 1))
            if goal:
                previous[other] = node, count, witness
            else:
                source, target = (other, node) if reverse else (node, other)
                hits.add(name, (distance + 1, source, target, count, witness))
    if goal:
        return dict(found=False, hops=[])
    result = hits.result()
    result["results"] = [dict(depth=d, **_hop(db, src, dst, count, witness))
                         for d, src, dst, count, witness in result["results"]]
    return result


def query(db, action, names, *, depth=1, kind=None, limit=20, owners=None):
    if action == "find":
        hits = PackagePage(limit, owners)
        for name, status in db.execute("""SELECT name,status FROM packages
                WHERE instr(lower(name),lower(?))>0 ORDER BY name""", names):
            hits.add(name, dict(name=name, status=status))
        return hits.result()
    start = package_key(db, names[0])
    goal = package_key(db, names[1]) if len(names) == 2 else None
    info = dict(package=start[1], status=start[2])
    if goal:
        info.update(destination=goal[1], destinationStatus=goal[2])
    if action in ("refs", "users", "path"):
        return dict(**info, depth=depth, **_walk(db, start, action == "users", goal, depth, kind, limit, owners))
    if goal:
        rows = db.execute("SELECT rowid FROM refs WHERE src=? AND target=? ORDER BY ordinal,field",
                          (start[0], goal[1]))
    else:
        rows = db.execute("""SELECT rowid FROM refs r WHERE src=? AND NOT EXISTS
                             (SELECT 1 FROM packages p WHERE p.name=r.target)
                             ORDER BY ordinal,field""", (start[0],))
    ids = [row[0] for row in rows]
    return dict(**info, total=len(ids), truncated=len(ids) > limit,
                results=[_evidence(db, key) for key in ids[:limit]])


def export_view(db, name, source, coverage, folder):
    """Create an offline snapshot. Only resolved links appear in the browser."""
    start, package, _ = package_key(db, name)
    nodes = db.execute("SELECT id,name,status FROM packages WHERE name IS NOT NULL ORDER BY name").fetchall()
    rows = db.execute("""SELECT r.src,p.id,r.ordinal,r.field,r.kind,r.selector
                         FROM refs r JOIN packages p ON p.name=r.target
                         ORDER BY r.src,p.id,r.ordinal,r.field""")
    links = []
    for src, dst, ordinal, field, kind, selector in rows:
        if not links or links[-1][0] != src or links[-1][1] != dst:
            links.append([src, dst, []])
        links[-1][2].append([ordinal, field, kind, selector])
    data = dict(build=source["steamBuildId"], coverage=coverage, start=start, nodes=nodes, links=links)
    if "modOwners" in source:
        owners = source["modOwners"]
        prefix = "Project · " if source.get("editorProjects") else ""
        data["mods"] = {key: prefix + owners[path.casefold()] for key, path, _ in nodes if path.casefold() in owners}
    payload = json.dumps(data, separators=(",", ":")).encode()
    encoded = base64.b64encode(gzip.compress(payload, compresslevel=3, mtime=0)).decode()
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    folder.mkdir(parents=True, exist_ok=True)
    leaf = re.sub(r"[^A-Za-z0-9_-]", "_", package.rsplit("/", 1)[-1])[:60]
    prefix = f"steam-{source['steamBuildId']}-{leaf}-"
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=folder, prefix=prefix,
                                     suffix=".html", delete=False) as out:
        try:
            out.write(template.replace("__GRAPH_DATA__", encoded))
            out.flush()
        except OSError:
            out.close()
            Path(out.name).unlink(missing_ok=True)
            raise
    return Path(out.name)
