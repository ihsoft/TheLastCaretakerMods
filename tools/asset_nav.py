"""Build or query the installed Voyage package graph."""

import argparse
from contextlib import closing, ExitStack
import json
import sqlite3
import sys
from time import monotonic

from tools import asset_access, asset_arguments, asset_compare, asset_graph, asset_interprocedural
from tools import asset_logic, asset_native, asset_properties
from tools.processes import process_api
from tools.unreal_coordination import try_lock
from tools.voyage_tools import Game
from tools.voyage_tools.inspection import stock_source
from tools.voyage_tools.paths import REPO


BATCH = 50
ROOT = REPO / "artifacts/asset-nav"
SCHEMA = 9
UPGRADABLE = (3, 4, 5, 6, 7, 8)
PROPERTY_ACTIONS = ("objects", "props", "get", "search")


def identity(reader):
    source = dict(schema=SCHEMA, steamBuildId=reader.steam_build_id, engine="UE5.8",
                  mapping=str(reader.mapping.relative_to(REPO)), cueCommit=reader.cue_commit,
                  containers=[str(p) for p in reader.containers], strict=True)
    # Keep managed-only source metadata compatible with older catalogs.
    if reader.acl:
        source["acl"] = True
    return source


def check_source(db, game):
    row = db.execute("SELECT identity FROM source").fetchone()
    if row is None:
        raise ValueError("Missing catalog identity. Run the build or use focused inspection.")
    saved = json.loads(row[0])
    current = identity(stock_source(game))
    changes = sorted(k for k in current.keys() | saved.keys() if current.get(k) != saved.get(k))
    if changes == ["schema"] and saved.get("schema") in UPGRADABLE:
        raise ValueError("Run python -m tools.asset_nav build to upgrade the catalog or use focused inspection.")
    if changes:
        raise ValueError(f"Stale catalog ({', '.join(changes)}). Run python -m tools.asset_nav build "
                         "--rebuild or continue with focused inspection.")
    asset_native.check_mapping(db, current)
    return saved


def _attempts(db):
    # Existing schema 4 indexes need no export rescan for scheduling metadata.
    if not any(row[1] == "attempts" for row in db.execute("PRAGMA table_info(packages)")):
        db.execute("ALTER TABLE packages ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0")


def prepare(db, source, paths):
    if not paths:
        raise ValueError("Empty inventory")
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS source (identity TEXT NOT NULL)")
        saved = db.execute("SELECT identity FROM source").fetchone()
        if saved:
            previous = json.loads(saved[0])
            upgrade = source.get("schema") == SCHEMA and previous.get("schema") in UPGRADABLE and (
                dict(previous, schema=SCHEMA) == source)
            if (previous != source and not upgrade) or {r[0] for r in db.execute("SELECT path FROM packages")} != paths:
                raise ValueError("Index source or schema changed. Use build --rebuild or a new --run name.")
            asset_native.check_mapping(db, source)
            if upgrade:
                if previous["schema"] == 3:
                    asset_properties.create(db)
                asset_logic.upgrade(db, previous["schema"])
                asset_native.upgrade(db)
                db.execute("UPDATE source SET identity=?", (json.dumps(source),))
            _attempts(db)
            return upgrade
        db.execute("INSERT INTO source VALUES (?)", (json.dumps(source),))
        db.execute("""CREATE TABLE packages (
            id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, name TEXT COLLATE NOCASE,
            status TEXT NOT NULL DEFAULT 'pending',
            exports INTEGER, readable INTEGER, json_bytes INTEGER, seconds REAL)""")
        db.execute("""CREATE TABLE issues (
            path TEXT NOT NULL, ordinal INTEGER, error TEXT NOT NULL, detail TEXT NOT NULL)""")
        db.execute("CREATE INDEX issues_path ON issues(path)")
        asset_graph.create_graph(db)
        asset_properties.create(db)
        asset_logic.create(db)
        _attempts(db)
        db.executemany("INSERT INTO packages(path) VALUES (?)", ((p,) for p in sorted(paths)))
        return False


def inspect_package(db, reader, key, path):
    started = monotonic()
    result = reader.inspect(path)
    asset_properties.store(db, key, result)
    asset_logic.store(db, key, result)
    refs = list(asset_graph.references(result))
    row = (result.name, result.status, result.declared_exports, len(result.exports),
           result.json_bytes, monotonic() - started, path)
    issues = [(path, i.ordinal, i.error, i.detail) for i in result.issues]
    return row, issues, refs


def scan(db, reader, limit=None, retry=False):
    # Unvisited packages first, then rotate retries even across bounded runs.
    paths = db.execute("""SELECT id,path,status FROM packages
                          WHERE indexed=0 OR status='pending' OR (? AND status IN ('failed','partial'))
                          ORDER BY indexed,attempts,path LIMIT ?""", (retry, limit or -1)).fetchall()
    proc = process_api().Process()
    peak = 0
    last = monotonic()
    for start in range(0, len(paths), BATCH):
        batch = paths[start:start + BATCH]
        with db:
            if start == 0:
                db.execute("DELETE FROM bases")
            for key, path, state in batch:
                if state != "pending":
                    asset_logic.remove(db, key)
                    asset_properties.remove(db, key)
                    db.execute("DELETE FROM issues WHERE path=?", (path,))
                    db.execute("DELETE FROM refs WHERE src=?", (key,))
                row, issues, refs = inspect_package(db, reader, key, path)
                db.execute("""UPDATE packages SET name=?, status=?, exports=?, readable=?,
                              json_bytes=?, seconds=?, indexed=1, attempts=attempts+1 WHERE path=?""", row)
                db.executemany("INSERT INTO issues VALUES (?,?,?,?)", issues)
                db.executemany("INSERT INTO refs VALUES (?,?,?,?,?,?)", ((key, *r) for r in refs))
        mem = proc.memory_info()
        peak = max(peak, getattr(mem, "peak_wset", mem.rss))
        if monotonic() - last >= 10:
            print(f"{start + len(batch)}/{len(paths)} this run, RSS {mem.rss // 1048576} MiB, "
                  f"peak {peak // 1048576} MiB", file=sys.stderr, flush=True)
            last = monotonic()
    if paths or not db.execute("SELECT 1 FROM bases LIMIT 1").fetchone():
        asset_properties.resolve(db)
        mem = proc.memory_info()
        peak = max(peak, getattr(mem, "peak_wset", mem.rss))
    return len(paths), peak


def summary(db):
    counts = dict(db.execute("SELECT status,count(*) FROM packages GROUP BY status"))
    errors = dict(db.execute("SELECT error,count(*) FROM issues GROUP BY error"))
    total, readable, size, seconds = db.execute("""SELECT sum(exports),sum(readable),sum(json_bytes),
                                                 sum(seconds) FROM packages""").fetchone()
    props = asset_properties.counts(db)
    state = "incomplete" if props["pending"] else "partial" if errors else "complete"
    return dict(state=state, total=sum(counts.values()), counts=counts, errors=errors,
                graph=asset_graph.graph_counts(db), properties=props, logic=asset_logic.counts(db),
                declaredExports=total or 0, readableExports=readable or 0,
                jsonBytes=size or 0, packageSeconds=round(seconds or 0, 3))


def location(build_id, run):
    if run is None:
        return ROOT / f"steam-{build_id}"
    if not run.replace("-", "").isalnum():
        raise ValueError("Use a run name containing letters, digits and hyphens")
    return REPO / "Tmp/tools/AssetNav" / f"steam-{build_id}-{run}"


def build(run=None, limit=None, retry=False, rebuild=False):
    game = Game.open()
    folder = location(game.steam_build_id, run)
    folder.mkdir(exist_ok=True, parents=True)
    lock = try_lock(folder / "scan.lock")
    if lock is None:
        raise RuntimeError(f"Catalog already in use: {folder}")
    with lock:
        return build_catalog(game, folder, limit, retry, rebuild=rebuild)


def _validate_replacement(db, report):
    if report["state"] == "incomplete":
        return
    props = report["properties"]
    functions = db.execute("SELECT count(*) FROM objects WHERE type='Function'").fetchone()[0]
    if sum(report["logic"]["functions"].values()) != functions:
        raise ValueError("Invalid function coverage. Keeping the previous catalog.")
    if (not report["readableExports"] or props["objects"] != report["readableExports"]
            or sum(props["ancestry"].values()) != props["objects"]):
        raise ValueError("Invalid export coverage. Keeping the previous catalog.")
    if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
        raise ValueError("SQLite integrity check failed. Keeping the previous catalog.")


def build_catalog(game, folder, limit, retry, *, rebuild=False):
    started = monotonic()
    active = folder / "catalog.sqlite"
    candidate = folder / "rebuild.sqlite"
    if rebuild and candidate.exists():
        # Recover any hot rollback journal before discarding an earlier attempt.
        with closing(sqlite3.connect(candidate)) as old:
            old.execute("SELECT count(*) FROM sqlite_master").fetchone()
        candidate.unlink()
    replacing = rebuild or candidate.exists()
    index = candidate if replacing else active
    report_file = folder / ("rebuild.json" if replacing else "report.json")
    print(f"AssetNav: {index}", file=sys.stderr, flush=True)
    with game.open_assets() as reader, closing(sqlite3.connect(index)) as db:
        db.execute("PRAGMA cache_size=-98304")
        source = identity(reader)
        upgraded = prepare(db, source, reader.inventory())
        if upgraded or db.execute("SELECT 1 FROM packages WHERE indexed=0 OR "
                                  "(? AND status IN ('failed','partial')) LIMIT 1", (retry,)).fetchone():
            report_file.unlink(missing_ok=True)
        processed, peak = scan(db, reader, limit, retry)
        report = summary(db)
        if not report["properties"]["pending"]:
            report["reflection"], refreshed = asset_native.index(db, game, source)
            upgraded |= refreshed
            reflection = report["reflection"]
            if reflection["status"] == "mapping-only" or reflection.get("behavior", {}).get("status") == "unavailable":
                report["state"] = "partial"
        if replacing:
            _validate_replacement(db, report)
        check_source(db, Game.open())
    publish = replacing and report["state"] != "incomplete"
    if publish:
        # No reader ever has to open a half-built replacement. If the OS
        # denies replacement, the next build resumes from the checked file.
        index.replace(active)
        index = active
        report_file.unlink(missing_ok=True)
        report_file = folder / "report.json"
    report.update(source=source, database=str(index), databaseBytes=index.stat().st_size,
                  invocation=dict(processed=processed, peakRssBytes=peak or None,
                                  seconds=round(monotonic() - started, 3)))
    if not publish and not processed and not upgraded and report_file.exists():
        return report
    temp = report_file.with_suffix(".tmp")
    temp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    temp.replace(report_file)
    return report


def compare(args):
    game = Game.open() if args.after is None else None
    after = args.after or game.steam_build_id
    with ExitStack() as stack:
        def catalog(build_id, run=None):
            path = location(build_id, run) / "catalog.sqlite"
            if not path.is_file():
                raise ValueError(f"Missing comparison catalog {path}")
            db = stack.enter_context(closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)))
            db.execute("BEGIN")
            return asset_compare.Catalog(db, build_id, SCHEMA)

        previous = catalog(args.before)
        current = catalog(after, args.run)
        if game:
            check_source(current.db, game)
        return asset_compare.compare(previous, current, REPO / "mods", args)


def query(args):
    if args.action == "compare":
        return compare(args)
    game = Game.open()
    index = location(game.steam_build_id, args.run) / "catalog.sqlite"
    if not index.is_file():
        raise ValueError(f"Missing graph {index}. Build it with python -m tools.asset_nav")
    with closing(sqlite3.connect(index.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        source = check_source(db, game)
        coverage = dict(db.execute("SELECT status,count(*) FROM packages GROUP BY status"))
        if args.action in asset_native.ACTIONS or args.action in asset_arguments.ACTIONS or args.action == "access":
            module = asset_arguments if args.action in asset_arguments.ACTIONS else asset_native
            if args.action == "access":
                module = asset_access
            elif args.action == "effects" or (args.action == "origins" and args.hops):
                module = asset_interprocedural
            result = module.query(db, args, game, source)
            return dict(action=args.action, steamBuildId=game.steam_build_id, cueCommit=source["cueCommit"],
                        coverage=coverage, **result)
        if args.action in PROPERTY_ACTIONS or args.action in asset_logic.ACTIONS:
            module = asset_properties if args.action in PROPERTY_ACTIONS else asset_logic
            result = module.query(db, args)
            return dict(action=args.action, steamBuildId=game.steam_build_id, cueCommit=source["cueCommit"],
                        coverage=coverage, **result)
        if args.action == "view":
            if coverage.get("pending"):
                raise ValueError("Finish scanning pending packages before exporting a graph view.")
            folder = REPO / "Tmp/tools/AssetNav/views"
            output = asset_graph.export_view(db, args.names[0], source, coverage, folder)
            return dict(view=str(output), coverage=coverage)
        result = asset_graph.query(db, args.action, args.names, kind=args.kind, depth=args.depth,
                                   limit=args.limit or 20)
        return dict(action=args.action, steamBuildId=game.steam_build_id, cueCommit=source["cueCommit"],
                    coverage=coverage, kind=args.kind, **result)


def positive(value):
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("Expected a positive integer")
    return number


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__, epilog="With no command, resume the build.")
    commands = parser.add_subparsers(dest="action", required=True)

    def command(action, description, names=None, *, bounded=True):
        cmd = commands.add_parser(action, help=description, description=description)
        cmd.add_argument("--run", help="use a named temporary catalog for this Steam build")
        if bounded:
            cmd.add_argument("--limit", type=positive, help="maximum packages to attempt" if action == "build"
                             else "maximum rows to return (default 20)")
        if names:
            cmd.add_argument("names", nargs=len(names.split()), metavar="NAME", help=names)
        return cmd

    build_cmd = command("build", "Build or resume the stock catalog")
    mode = build_cmd.add_mutually_exclusive_group()
    mode.add_argument("--retry", action="store_true", help="include failed and partial packages after pending work")
    mode.add_argument("--rebuild", action="store_true", help="start a fresh replacement, discarding any staged pass")

    command("find", "Find packages by name or path fragment", "fragment")
    diff = command("compare", "Compare retained Steam builds and identify mod review candidates")
    diff.add_argument("before", type=asset_compare.build_id, help="baseline Steam build ID")
    diff.add_argument("after", nargs="?", type=asset_compare.build_id, help="target Steam build ID (default installed)")
    diff.add_argument("--package", help="restrict to one package in either catalog")
    diff.add_argument("--depth", type=int, choices=range(4), default=1,
                      help="stock dependency hops from mod references (0 to 3, default 1)")
    command("view", "Write a standalone English HTML snapshot", "package", bounded=False)
    command("unresolved", "List references to missing targets", "package")
    command("evidence", "Show the fields behind a direct link", "source destination")
    for action, title in (("refs", "Follow outgoing references"), ("users", "Find consumers"),
                          ("path", "Find a shortest directed path")):
        route = action == "path"
        cmd = command(action, title, "source destination" if route else "package", bounded=not route)
        cmd.add_argument("--depth", type=positive, default=6 if route else 1,
                         help="maximum hops (default %(default)s)")
        cmd.add_argument("--kind", choices=asset_graph.KINDS, help="restrict every hop to one kind")

    for action, title in (("objects", "List readable exports"), ("props", "List effective serialized fields"),
                          ("get", "Trace a property through its templates"), ("search", "Find effective values")):
        names = {"get": "package property", "search": "property"}.get(action, "package")
        cmd = command(action, title, names, bounded=action != "get")
        cmd.add_argument("--type", help="filter by export type")
        if action != "objects":
            cmd.add_argument("--full", action="store_true", help="include large values in full")
        if action == "search":
            cmd.add_argument("--value", help="match a JSON value or a plain string")
            match = cmd.add_mutually_exclusive_group()
            match.add_argument("--local", action="store_true", help="only explicit declarations")
            match.add_argument("--overrides", action="store_true", help="only declarations shadowing a known value")
        else:
            selector = cmd.add_mutually_exclusive_group()
            selector.add_argument("--export", type=int, help="zero-based export index")
            selector.add_argument("--object", help="exact object name")
            selector.add_argument("--cdo", action="store_true", help="select the class default object")

    asset_logic.arguments(command)
    asset_arguments.arguments(command)
    asset_native.arguments(command)
    access = command("access", "Find candidate instance paths from a Blueprint to a nested widget",
                     "root-package target-package")
    access.add_argument("--depth", type=positive, default=4, help="maximum field accesses (default 4)")
    # Preserve the original commandless build and leading --run/--limit options.
    prefix = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    prefix.add_argument("--run")
    prefix.add_argument("--limit", type=positive)
    common, tail = prefix.parse_known_args(argv)
    if not tail or tail[0] in ("--retry", "--rebuild"):
        tail.insert(0, "build")
    for key, value in vars(common).items():
        if value is not None:
            tail.append(f"--{key}={value}")
    parser.set_defaults(limit=None, kind=None, depth=None, full=False)
    return parser.parse_args(tail)


def main():
    args = arguments(sys.argv[1:])
    try:
        if args.action == "build":
            result = build(args.run, args.limit, args.retry, args.rebuild)
        else:
            result = query(args)
    except (OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
        print(f"AssetNav: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 2 if args.action == "build" and result["state"] != "complete" else 0


if __name__ == "__main__":
    sys.exit(main())
