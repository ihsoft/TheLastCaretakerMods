"""Link exported Blueprint superclasses, USMAP declarations and UE registrations."""

import json
import re

from . import behavior as asset_behavior
from .graph import package_key
from .registration import UnsupportedRegistration, registrations
from tools.voyage_tools.paths import REPO


BEHAVIOR = ("native", "native-sites", "native-field")
ACTIONS = ("lineage", "fields", "methods", "method", "field-usage", "function-usage", "event-usage", *BEHAVIOR)
EXECUTABLE = "Voyage/Binaries/Win64/VoyageSteam-Win64-Shipping.exe"


def upgrade(db):
    if not any(row[1] == "super_name" for row in db.execute("PRAGMA table_info(objects)")):
        # A native ObjectPath identifies only the module. Its ObjectName
        # supplies the actual class. Reuse exact export links for BP parents.
        db.execute("ALTER TABLE objects ADD COLUMN super_name TEXT")
        db.execute("""UPDATE packages SET indexed=0 WHERE id IN (
            SELECT src FROM objects WHERE default_path IS NOT NULL AND super_path LIKE '/Script/%')""")


def _stamp(path):
    stat = path.stat()
    return dict(path=str(path), bytes=stat.st_size, modifiedNs=stat.st_mtime_ns)


def _identity(game, source):
    return dict(mapping=_stamp(REPO / source["mapping"]), executable=_stamp(game.root / EXECUTABLE))


def _metadata(db):
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='reflection'").fetchone():
        row = db.execute("SELECT report FROM reflection").fetchone()
        if row:
            return json.loads(row[0])


class MappingChanged(ValueError):
    pass


def check_mapping(db, source):
    # A replaced USMAP also affects previously decoded package exports.
    previous = _metadata(db)
    stamps = [previous["source"]["mapping"]] if previous else []
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='scan_input'").fetchone():
        stamps.extend(json.loads(row[0]) for row in db.execute("SELECT mapping FROM scan_input"))
    if stamps:
        current = _stamp(REPO / source["mapping"])
        if any(stamp != current for stamp in stamps):
            raise MappingChanged("Catalog mapping changed. Use build --rebuild or focused inspection.")
    return previous


def needs_refresh(db, game, source):
    """A recorded decoder limitation is a result. Only retry it on explicit builds."""
    report = _metadata(db)
    if not report:
        return False
    if report["source"] != _identity(game, source):
        return True
    if report["status"] != "indexed":
        return False
    evidence = report.get("behavior")
    if "objectFields" not in report or not evidence:
        return True
    return evidence["status"] == "indexed" and evidence.get("version") != asset_behavior.VERSION


def ensure(db, game, source):
    """Refresh declarations atomically. Asset-only commands need no native metadata."""
    identity = _identity(game, source)
    previous = check_mapping(db, source)
    if (previous and previous["source"] == identity and previous["status"] == "indexed"
            and "objectFields" in previous):
        return previous, False
    mappings = game.reflection
    try:
        names, functions, targets, coverage = registrations(game.root / EXECUTABLE, mappings)
        status = "indexed"
    except UnsupportedRegistration as error:
        names, functions, targets, coverage = {}, [], [], dict(reason=str(error))
        status = "mapping-only"
    if _identity(game, source) != identity:
        raise ValueError("Reflection inputs changed during indexing. Resume the build.")
    classes = mappings.classes
    fields = [(schema.name, field.name, str(field.type), field.index, field.array_size)
              for schema in classes.values() for field in schema.properties]
    report = dict(source=identity, status=status, mappedClasses=len(classes), fields=len(fields),
                  registeredClasses=len(names), functions=len(functions), objectFields=len(targets), **coverage)
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS reflection(report TEXT NOT NULL)")
        db.execute("""CREATE TABLE IF NOT EXISTS class_types(
            name TEXT PRIMARY KEY COLLATE NOCASE, parent TEXT, cpp TEXT UNIQUE COLLATE NOCASE)""")
        db.execute("""CREATE TABLE IF NOT EXISTS class_fields(
            owner TEXT COLLATE NOCASE, name TEXT COLLATE NOCASE, type TEXT, slot INTEGER, extent INTEGER,
            PRIMARY KEY(owner,slot)) WITHOUT ROWID""")
        db.execute("""CREATE TABLE IF NOT EXISTS class_methods(
            owner TEXT COLLATE NOCASE, name TEXT COLLATE NOCASE, declaration TEXT NOT NULL,
            PRIMARY KEY(owner,name)) WITHOUT ROWID""")
        db.execute("""CREATE TABLE IF NOT EXISTS class_targets(
            owner TEXT COLLATE NOCASE, name TEXT COLLATE NOCASE, kind TEXT, target TEXT,
            PRIMARY KEY(owner,name)) WITHOUT ROWID""")
        db.execute("CREATE INDEX IF NOT EXISTS by_method ON class_methods(name)")
        db.execute("""CREATE INDEX IF NOT EXISTS by_generated_class ON objects(name COLLATE NOCASE)
                      WHERE default_path IS NOT NULL""")
        for table in ("reflection", "class_types", "class_fields", "class_methods", "class_targets"):
            db.execute(f"DELETE FROM {table}")
        db.executemany("INSERT INTO class_types VALUES (?,?,?)",
                       ((s.name, s.parent, names.get(s.name)) for s in classes.values()))
        db.executemany("INSERT INTO class_fields VALUES (?,?,?,?,?)", fields)
        db.executemany("INSERT INTO class_targets VALUES (?,?,?,?)", targets)
        db.executemany("INSERT INTO class_methods VALUES (?,?,?)",
                       ((f["owner"], f["name"], json.dumps(f, separators=(",", ":"))) for f in functions))
        db.execute("INSERT INTO reflection VALUES (?)", (json.dumps(report),))
    return report, True


def index(db, game, source):
    report, refreshed = ensure(db, game, source)
    if report["status"] == "indexed":
        refreshed |= asset_behavior.ensure(db, report, game, game.root / EXECUTABLE, lambda: _identity(game, source))
    return report, refreshed


def arguments(command):
    command("lineage", "Trace a Blueprint package or reflected class to its base classes", "class_or_package",
            bounded=False)
    for action, title in (("fields", "List USMAP field declarations along a class hierarchy"),
                          ("methods", "List registered functions along a class hierarchy")):
        cmd = command(action, title, "class_or_package")
        cmd.option("name", help="exact member name")
        cmd.option("local", type=bool, help="only declarations on the selected class")
    command("method", "Find an exact reflected function name across all owners", "function")
    command("field-usage", "Find Blueprint and native reads, writes and callers of native writers by field owner",
            "class_or_package field")
    usage = command("function-usage", "Find Blueprint and native callers, reflection flags and direct effects by owner",
                    "class_or_package function")
    usage.option("entry", type=int, help="select one ExecuteUbergraph event offset")
    event = command("event-usage", "Find Blueprint and native subscriptions, removals and handlers by event owner",
                    "class_or_package event")
    event.option("package", help="restrict Blueprint operations to a source package")
    event.option("depth", type=int, choices=range(9), default=4,
                 help="follow forwarded Blueprint handlers across this many calls (0 for local only)")
    command("native", "Trace dispatch, direct calls, field accesses and delegate operations for a method",
            "class_or_package function")
    field = command("native-field", "Find direct native reads and writes of a reflected field by declaring class",
                    "class_or_package field")
    field.option("access", choices=("read", "write"), help="include read-modify-write operations in either filter")
    sites = command("native-sites", "Find static delegate sites and enclosing methods by exact callback or event name",
                    "name")
    sites.option("event", group="lookup", type=bool, help="match a resolved event field instead of a callback")
    sites.option("candidate_event", group="lookup", type=bool, help="search only tentative receiver field matches")


def _schema(db, name):
    return db.execute("SELECT name,parent,cpp FROM class_types WHERE name=?", (name,)).fetchone()


def _blueprint(db, src, package, selector=None):
    rows = db.execute("""SELECT ordinal,name,super_path,super_name FROM objects
                         WHERE src=? AND default_path IS NOT NULL ORDER BY ordinal""", (src,)).fetchall()
    if selector is not None:
        rows = [row for row in rows if str(row[0]) == selector or row[1] == selector]
    elif len(rows) > 1:
        rows = [row for row in rows if row[1] == package.rsplit("/", 1)[-1] + "_C"]
    if len(rows) != 1:
        raise ValueError(f"Expected one generated class in {package} for selector {selector!r}")
    return rows[0]


def _lineage(db, subject):
    chain = []
    seen = set()
    # USMAP names have no package identity. Only use a generated class's
    # declarations when its export is unique and its parent agrees.
    mapped = db.execute("SELECT name,parent,cpp FROM class_types WHERE name=? OR cpp=?",
                        (subject, subject)).fetchall()
    if len(mapped) > 1:
        choices = ", ".join(f"{name} ({cpp})" if cpp else name for name, _, cpp in mapped)
        raise ValueError(f"Ambiguous class name {subject!r}. Check the USMAP and C++ names: {choices}.")
    if mapped and (mapped[0][2] or not mapped[0][0].endswith("_C")):
        current = mapped[0]
    else:
        if subject.lower().endswith("_c") and "/" not in subject:
            packages = db.execute("""SELECT p.name FROM objects o JOIN packages p ON o.src=p.id
                WHERE o.default_path IS NOT NULL AND o.name=? COLLATE NOCASE ORDER BY p.name""", (subject,)).fetchall()
            if len(packages) != 1:
                choices = ", ".join(row[0] for row in packages[:5])
                raise ValueError(f"{len(packages)} generated classes match {subject!r}. "
                                 "Use the full Blueprint package. " + (choices or "Use find to locate it."))
            subject = packages[0][0]
        src, package, _ = package_key(db, subject)
        selector = None
        while True:
            ordinal, name, parent, native = _blueprint(db, src, package, selector)
            if (src, ordinal) in seen:
                raise ValueError(f"Cyclic Blueprint hierarchy at {package}")
            seen.add((src, ordinal))
            chain.append(dict(name=name, package=package, ordinal=ordinal, superPath=parent,
                              source="Blueprint", mapped=False))
            if (parent or "").startswith("/Script/"):
                match = re.fullmatch(r"Class'([^']+)'", native or "")
                current = _schema(db, match[1]) if match else None
                chain[-1]["superName"] = native
                break
            path, dot, selector = (parent or "").rpartition(".")
            if not dot or not path.startswith("/"):
                current = None
                break
            row = db.execute("SELECT id,name FROM packages WHERE name=?", (path,)).fetchone()
            if not row:
                current = None
                break
            src, package = row
        for i, item in enumerate(chain):
            row = _schema(db, item["name"])
            parent = chain[i + 1]["name"] if i + 1 < len(chain) else current and current[0]
            if row and parent and row[1] == parent:
                count, = db.execute("""SELECT count(*) FROM objects WHERE default_path IS NOT NULL
                                      AND name=? COLLATE NOCASE""", (item["name"],)).fetchone()
                item["mapped"] = count == 1
    while current:
        name, parent, cpp = current
        if name in seen:
            raise ValueError(f"Cyclic USMAP hierarchy at {name}")
        seen.add(name)
        chain.append(dict(name=name, cpp=cpp, source="USMAP", mapped=True))
        if not parent:
            return chain, "root"
        current = _schema(db, parent)
    return chain, "unresolved-parent"


def _methods(db, owner, name):
    where, params = [], []
    if owner:
        where.append("m.owner=?")
        params.append(owner)
    if name is not None:
        where.append("m.name=?")
        params.append(name)
    rows = db.execute(f"""SELECT t.cpp,m.declaration FROM class_methods m JOIN class_types t ON t.name=m.owner
                          WHERE {' AND '.join(where)} ORDER BY m.owner,m.name""", params)
    for cpp, data in rows:
        yield dict(cpp=cpp, **json.loads(data))


def fields(db, chain, name=None, *, targets=True):
    # Older catalogs can still answer USMAP-only queries before the next build.
    columns = "t.kind,t.target" if targets else "NULL,NULL"
    join = "LEFT JOIN class_targets t USING(owner,name)" if targets else ""
    for item in chain:
        if not item["mapped"]:
            continue
        owner = item["name"]
        rows = db.execute(f"""SELECT f.name,f.type,f.slot,f.extent,{columns} FROM class_fields f {join}
                WHERE f.owner=? AND (? IS NULL OR f.name=?) ORDER BY f.slot""", (owner, name, name))
        for field, typ, slot, extent, kind, target in rows:
            row = dict(owner=owner, name=field, type=typ, slot=slot, arraySize=extent)
            if kind:
                row.update(valueKind=kind, valueClass=target)
            yield row


def _members(db, args, chain, report):
    if args.action == "method":
        yield from _methods(db, None, args.names[0])
        return
    scope = chain[:1] if args.local else chain
    if args.action == "fields":
        yield from fields(db, scope, args.name, targets="objectFields" in report)
        return
    for item in scope:
        if item["mapped"]:
            yield from _methods(db, item["name"], args.name)


def checked_report(db, game, source):
    report = _metadata(db)
    if not report or db.execute("SELECT 1 FROM packages WHERE indexed=0 LIMIT 1").fetchone():
        raise ValueError("Reflection indexing is unfinished. Resume the build or use focused inspection.")
    if report["source"] != _identity(game, source):
        raise ValueError("Reflection inputs changed. Check the installed build and refresh the catalog.")
    return report


def query(db, args, game, source):
    report = checked_report(db, game, source)
    if args.action in ("method", "methods", *BEHAVIOR) and report["status"] != "indexed":
        raise ValueError(f"Registration data unavailable: {report['reason']}")
    behavior = args.action in BEHAVIOR
    result = {} if behavior else dict(reflection=report)
    chain = []
    if args.action not in ("method", "native-sites"):
        chain, result["stoppedAt"] = _lineage(db, args.names[0])
        result["lineage"] = chain
        if args.action == "lineage":
            return result
    if behavior:
        declarations = list(fields(db, chain, args.names[-1])) if args.action == "native-field" else None
        return dict(**result, **asset_behavior.query(db, report, args, chain, declarations=declarations))
    rows = list(_members(db, args, chain, report))
    limit = args.limit or 20
    return dict(**result, total=len(rows), truncated=len(rows) > limit, results=rows[:limit])
