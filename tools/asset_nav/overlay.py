"""Compose a temporary package namespace on a read-only stock connection."""

from . import properties


# Table -> key linking a row to the package or object it belongs to.
# Stock IDs stay unchanged. Independently built databases all start at ID 1.
_CHILDREN = {"properties": "owner", "scripts": "object_id", "operations": "object_id",
             "call_info": "object_id", "ubergraphs": "object_id", "function_data": "object_id"}


def referenced_mods(result, owners):
    """Limit the provenance legend to package paths present in the response."""
    found = {}

    def visit(value):
        if isinstance(value, dict):
            for child in value.values():
                visit(child)
        elif isinstance(value, (list, tuple)):
            for child in value:
                visit(child)
        elif isinstance(value, str) and value.startswith("/"):
            path = value.partition(".")[0].partition(":")[0]
            mod = owners.get(path.casefold())
            if mod:
                found[path] = mod

    visit(result)
    return found


def _union(db, snapshots, table, key, offsets, hidden):
    """Only mod rows are copied. Keep stock indices usable for targeted lookups."""
    # Reference witnesses need unique rowids. Operation order within a function
    # must survive the merge, including when a mod's rowids overlap the stock ones.
    ordered = table in ("refs", "operations")
    columns = [row[1] for row in db.execute(f"PRAGMA main.table_info({table})")]
    db.execute(f"CREATE TEMP TABLE mod_{table} AS SELECT * FROM main.{table} WHERE 0")
    for mod, (packages, objects) in zip(snapshots, offsets):
        rows = mod.db.execute(f"SELECT * FROM {table}" + (" ORDER BY rowid" if ordered else ""))
        shift = {columns.index(key): packages if key == "src" else objects}
        if table == "objects":
            shift[columns.index("id")] = objects
        changes = tuple(shift.items())

        def remap():
            for row in rows:
                values = list(row)
                for index, delta in changes:
                    values[index] += delta
                yield values

        db.executemany(f"INSERT INTO mod_{table} VALUES ({','.join('?' for _ in columns)})", remap())
    db.execute(f"CREATE INDEX temp.mod_{table}_key ON mod_{table}({key})")
    if table == "objects":
        db.execute("CREATE UNIQUE INDEX temp.mod_object_id ON mod_objects(id)")
    stock_order = mod_order = ""
    if ordered:
        last = db.execute(f"SELECT coalesce(max(rowid),0) FROM main.{table}").fetchone()[0]
        stock_order = "rowid AS rowid,"
        mod_order = f"rowid+{last} AS rowid,"
    db.execute(f"""CREATE TEMP VIEW {table} AS
        SELECT {stock_order}* FROM main.{table} WHERE {key} NOT IN (SELECT id FROM {hidden})
        UNION ALL SELECT {mod_order}* FROM mod_{table}""")


def compose(db, snapshots, *, graph=False, templates=False, project=False):
    """A single selected mod may shadow stock. Never guess between two mods."""
    owners = {}
    for mod in snapshots:
        for path in mod.packages:
            key = path.casefold()
            if key in owners:
                hint = "projects or select a subset with --project" if project else "mods or select a subset with --mod"
                raise ValueError(f"Conflicting providers for {path}: {owners[key]} and {mod.name}. "
                                 f"Review {hint}.")
            owners[key] = mod.name
    db.execute("""CREATE TEMP TABLE packages(
        id INTEGER PRIMARY KEY, name TEXT COLLATE NOCASE UNIQUE, status TEXT, indexed INTEGER)""")
    db.execute("INSERT INTO temp.packages SELECT id,name,status,indexed FROM main.packages")
    db.execute("CREATE TEMP TABLE hidden_packages(id INTEGER PRIMARY KEY)")
    db.executemany("INSERT INTO hidden_packages SELECT id FROM main.packages WHERE name=?", ((p,) for p in owners))
    db.execute("DELETE FROM temp.packages WHERE id IN (SELECT id FROM hidden_packages)")
    pkg = db.execute("SELECT coalesce(max(id),0) FROM main.packages").fetchone()[0]
    obj = db.execute("SELECT coalesce(max(id),0) FROM main.objects").fetchone()[0]
    offsets = []
    for mod in snapshots:
        offsets.append((pkg, obj))
        db.executemany("INSERT INTO temp.packages VALUES (?,?,?,?)",
                       mod.db.execute("SELECT id+?,name,status,indexed FROM packages", (pkg,)))
        pkg += mod.db.execute("SELECT coalesce(max(id),0) FROM packages").fetchone()[0]
        obj += mod.db.execute("SELECT coalesce(max(id),0) FROM objects").fetchone()[0]
    if graph:
        _union(db, snapshots, "refs", "src", offsets, "hidden_packages")
    else:
        db.execute("CREATE TEMP TABLE hidden_objects(id INTEGER PRIMARY KEY)")
        db.execute("INSERT INTO hidden_objects SELECT id FROM main.objects WHERE src IN (SELECT id FROM hidden_packages)")
        _union(db, snapshots, "objects", "src", offsets, "hidden_packages")
        for table, key in _CHILDREN.items():
            if (table == "properties") == templates:
                _union(db, snapshots, table, key, offsets, "hidden_objects")
        if templates:
            # Rebind stock children as well as mod children to the effective templates.
            db.execute("CREATE TEMP TABLE bases(child INTEGER PRIMARY KEY,parent INTEGER,via TEXT,reference TEXT)")
            db.execute("CREATE INDEX temp.descendants ON bases(parent)")
            db.executemany("INSERT INTO temp.bases VALUES (?,?,?,?)", properties._parents(db))
    return owners
