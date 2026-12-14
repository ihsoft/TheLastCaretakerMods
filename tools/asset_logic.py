"""Index and query serialized Blueprint operations by source and target."""

from tools import asset_blueprint_delegates, asset_call_sites, asset_calls, asset_kismet, asset_values
from tools.asset_graph import package_key


ACTIONS = {"calltree": "Trace Blueprint calls from a receiver and function",
           "callpath": "Find a shortest static call path to a function",
           "functions": "List Blueprint functions and bytecode coverage",
           "logic": "List calls, property accesses and delegate operations in one function",
           "calls": "List outgoing calls from one function",
           "callers": "Find calls to a function by name",
           "reads": "Find Blueprint property reads",
           "writes": "Find Blueprint property assignment targets",
           "bindings": "Find delegate operations by event or handler name"}
KINDS = {"calls": "call", "callers": "call", "reads": "read", "writes": "write"}


def create(db):
    db.execute("""CREATE TABLE scripts(
        object_id INTEGER PRIMARY KEY, state TEXT NOT NULL, statements INTEGER)""")
    db.execute("""CREATE TABLE operations(
        object_id INTEGER NOT NULL, statement INTEGER, field TEXT NOT NULL, token TEXT NOT NULL,
        kind TEXT NOT NULL, target TEXT COLLATE NOCASE, owner TEXT COLLATE NOCASE, reference TEXT,
        handler TEXT COLLATE NOCASE, binding TEXT)""")
    db.execute("CREATE INDEX by_caller ON operations(object_id)")
    db.execute("CREATE INDEX by_target ON operations(target,kind)")
    db.execute("CREATE INDEX by_handler ON operations(handler) WHERE handler IS NOT NULL")
    asset_call_sites.create(db)
    asset_values.create(db)


def upgrade(db, previous):
    if previous >= 5:
        asset_values.create(db)
        db.execute("""UPDATE packages SET indexed=0 WHERE id IN (
            SELECT o.src FROM scripts s JOIN objects o ON o.id=s.object_id
            LEFT JOIN function_data d ON d.object_id=s.object_id WHERE d.object_id IS NULL)""")
        if previous >= 8:
            return
        asset_call_sites.create(db)
        db.execute("""UPDATE packages SET indexed=0 WHERE id IN (
            SELECT o.src FROM operations a JOIN objects o ON a.object_id=o.id
            WHERE a.kind='call' AND (a.reference IS NULL OR a.reference NOT LIKE '/Script/%')
            UNION SELECT src FROM objects WHERE type='Function' AND name LIKE 'ExecuteUbergraph_%')""")
        if previous >= 6:
            return
    if previous == 5:
        # Only local delegate pairing changed. A different parser revision
        # always requires a fresh catalog, even if the schema also changed.
        db.execute("""UPDATE packages SET indexed=0 WHERE id IN (
            SELECT o.src FROM operations a JOIN objects o ON a.object_id=o.id
            WHERE a.kind IN ('subscribe','unsubscribe'))""")
        return
    create(db)
    # Old catalogs have export types but no bytecode. Let the regular retry
    # transaction replace just these packages, including the old object IDs.
    types = ("Function", *asset_kismet.BINDINGS)
    slots = ",".join("?" for _ in types)
    db.execute(f"UPDATE packages SET indexed=0 WHERE id IN (SELECT src FROM objects WHERE type IN ({slots}))",
               types)


def remove(db, src):
    for table in ("operations", "scripts", "call_info", "ubergraphs", "function_data"):
        db.execute(f"DELETE FROM {table} WHERE object_id IN (SELECT id FROM objects WHERE src=?)", (src,))


def store(db, src, package):
    entries = asset_kismet.entry_points(package)
    for ordinal, obj in package.exports.items():
        typ = obj.get("Type")
        if typ != "Function" and typ not in asset_kismet.BINDINGS:
            continue
        key, = db.execute("SELECT id FROM objects WHERE src=? AND ordinal=?", (src, ordinal)).fetchone()
        if typ == "Function":
            script = obj.get("ScriptBytecode")
            if not isinstance(script, list) or any(not isinstance(n, dict) or not n.get("Token") for n in script):
                state, count = "unavailable", None
                script = []
            else:
                state, count = ("decoded" if script else "empty"), len(script)
            db.execute("INSERT INTO scripts VALUES (?,?,?)", (key, state, count))
            asset_values.store(db, key, obj, script, entries.get(ordinal, ()))
            sites = list(asset_kismet.instructions(script, entries.get(ordinal, ())))
            asset_call_sites.store(db, key, obj.get("Name"), script, sites)
        else:
            sites = asset_kismet.declarations(obj)
        db.executemany("INSERT INTO operations VALUES (?,?,?,?,?,?,?,?,?,?)",
                       ((key, statement, field, token, s.kind, s.name, s.owner, s.reference, s.handler, s.binding)
                        for statement, field, token, s in sites))


def counts(db):
    return dict(functions=dict(db.execute("SELECT state,count(*) FROM scripts GROUP BY state")),
                functionData=db.execute("SELECT count(*) FROM function_data").fetchone()[0],
                ubergraphs=db.execute("SELECT count(*) FROM ubergraphs").fetchone()[0],
                eventCallsWithEntry=db.execute("SELECT count(entry) FROM call_info").fetchone()[0],
                operations=dict(db.execute("SELECT kind,count(*) FROM operations GROUP BY kind")),
                unnamedByToken=dict(db.execute("SELECT token,count(*) FROM operations "
                                               "WHERE target IS NULL GROUP BY token")),
                subscriptionsWithoutHandler=db.execute("SELECT count(*) FROM operations "
                                                       "WHERE kind='subscribe' AND handler IS NULL").fetchone()[0])


def arguments(command):
    for action, title in ACTIONS.items():
        if action in ("calltree", "callpath"):
            cmd = command(action, title, "package function" + (" target" if action == "callpath" else ""),
                          bounded=action == "calltree")
            cmd.add_argument("--depth", type=int, default=4, help="maximum call hops (default 4)")
            cmd.add_argument("--entry", type=int, help="start at an event offset inside ExecuteUbergraph")
            if action == "callpath":
                cmd.add_argument("--target-package", help="restrict the target to a declaring Blueprint package")
            else:
                cmd.add_argument("--hide-native", action="store_true", help="hide direct /Script/ calls")
        elif action == "functions":
            command(action, title, "package")
        elif action in ("logic", "calls"):
            command(action, title, "package function")
        else:
            cmd = command(action, title, "target")
            cmd.add_argument("--package", help="restrict to a source package")
            if action == "bindings":
                cmd.add_argument("--depth", type=int, choices=range(9), default=4,
                                 help="follow delegate arguments across this many Blueprint calls (0 for local only)")


def _results(cursor, limit, resolver=None, target=None):
    keys = [c[0] for c in cursor.description]
    rows = []
    total = 0
    for row in cursor:
        if resolver is None and total >= limit:
            total += 1
            continue
        item = dict(zip(keys, row))
        key = item.pop("object_id", None)
        if resolver and item["kind"] in ("subscribe", "unsubscribe") and not item["handler"]:
            if not resolver.expand(item, key, target, limit):
                continue
        total += 1
        if total <= limit:
            rows.append(item)
    result = dict(total=total, truncated=total > limit, results=rows)
    if resolver and resolver.limited:
        result.update(truncated=True, propagationLimitReached=True)
    return result


def query(db, args):
    if db.execute("SELECT 1 FROM packages WHERE indexed=0 LIMIT 1").fetchone():
        raise ValueError("Logic indexing is unfinished. Resume the build or inspect the export directly.")
    action, limit = args.action, args.limit or 20
    if action in ("calltree", "callpath"):
        return asset_calls.query(db, args)
    local = action in ("functions", "logic", "calls")
    package = args.names[0] if local else args.package
    filters, params = [], []
    resolver = None
    info = dict(logicCoverage=counts(db))
    if package:
        src, info["package"], info["status"] = package_key(db, package)
        filters.append("o.src=?")
        params.append(src)
    if action == "functions":
        rows = db.execute("""SELECT o.ordinal,o.name,s.state,s.statements,
            (SELECT count(*) FROM operations WHERE object_id=o.id) AS operations
            FROM objects o JOIN scripts s ON s.object_id=o.id WHERE o.src=? ORDER BY o.ordinal""", params)
        return dict(**info, **_results(rows, limit))
    if local:
        functions = db.execute("""SELECT o.id,o.ordinal,s.state FROM objects o
            JOIN scripts s ON s.object_id=o.id WHERE o.src=? AND o.name=? COLLATE NOCASE ORDER BY o.ordinal""",
                               (src, args.names[1])).fetchall()
        info["functions"] = [dict(ordinal=i, state=state) for _, i, state in functions]
        if not functions:
            return dict(**info, total=0, truncated=False, results=[])
        filters.append("o.type='Function' AND o.name=? COLLATE NOCASE")
        params.append(args.names[1])
    elif action == "bindings":
        match = "a.target=? OR a.handler=?"
        if args.depth:
            resolver = asset_blueprint_delegates.Resolver(db, args.depth)
            match += " OR (a.kind IN ('subscribe','unsubscribe') AND a.handler IS NULL)"
        filters.append(f"a.kind NOT IN ('call','read','write') AND ({match})")
        params.extend([args.names[0]] * 2)
    else:
        filters.append("a.target=?")
        params.append(args.names[0])
    if action in KINDS:
        filters.append("a.kind=?")
        params.append(KINDS[action])
    rows = db.execute(f"""SELECT o.id AS object_id,p.name AS package,p.status,o.ordinal,o.name AS source,o.type,
        a.statement,a.field,a.token,a.kind,a.target,a.owner,a.reference,a.handler,a.binding
        FROM operations a JOIN objects o ON o.id=a.object_id JOIN packages p ON p.id=o.src
        WHERE {' AND '.join(filters)} ORDER BY p.name,o.ordinal,a.rowid""", params)
    return dict(**info, **_results(rows, limit, resolver, args.names[0]))
