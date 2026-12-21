"""Build, validate and publish AssetNav catalogs and snapshots."""

from contextlib import closing, contextmanager, ExitStack
import json
import sqlite3
import sys
from time import monotonic

from . import editor, graph, logic, mods, native, projects, properties
from tools.runtime.processes import process_api
from tools.coordination.locks import try_lock
from tools.voyage_tools import Game
from tools.voyage_tools.inspection import _read_lock, stock_source
from tools.voyage_tools.paths import REPO


BATCH = 50
ROOT = REPO / "artifacts/asset-nav"
SCHEMA = 9
UPGRADABLE = (3, 4, 5, 6, 7, 8)


class StaleSource(ValueError):
    pass


def stderr(message):
    print(message, file=sys.stderr, flush=True)


@contextmanager
def _mount(context):
    # Different snapshots can start together in the shared process. Protect
    # first-time CLR loading and provider setup with the reader's reentrant lock.
    with ExitStack() as stack:
        with _read_lock:
            reader = stack.enter_context(context)
        yield reader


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
        raise StaleSource("Run python -m tools.asset_nav build to upgrade the catalog or use focused inspection.")
    if changes:
        raise StaleSource(f"Stale catalog ({', '.join(changes)}). Run python -m tools.asset_nav build "
                          "--rebuild or continue with focused inspection.")
    native.check_mapping(db, current)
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
            native.check_mapping(db, source)
            if upgrade:
                if previous["schema"] == 3:
                    properties.create(db)
                logic.upgrade(db, previous["schema"])
                native.upgrade(db)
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
        graph.create_graph(db)
        properties.create(db)
        logic.create(db)
        _attempts(db)
        db.executemany("INSERT INTO packages(path) VALUES (?)", ((p,) for p in sorted(paths)))
        return False


def inspect_package(db, reader, key, path):
    started = monotonic()
    result = reader.inspect(path)
    properties.store(db, key, result)
    logic.store(db, key, result)
    refs = list(graph.references(result))
    row = (result.name, result.status, result.declared_exports, len(result.exports),
           result.json_bytes, monotonic() - started, path)
    issues = [(path, i.ordinal, i.error, i.detail) for i in result.issues]
    return row, issues, refs


def scan(db, reader, limit=None, retry=False, *, progress=stderr):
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
                    logic.remove(db, key)
                    properties.remove(db, key)
                    db.execute("DELETE FROM issues WHERE path=?", (path,))
                    db.execute("DELETE FROM refs WHERE src=?", (key,))
                row, issues, refs = inspect_package(db, reader, key, path)
                db.execute("""UPDATE packages SET name=?, status=?, exports=?, readable=?,
                              json_bytes=?, seconds=?, indexed=1, attempts=attempts+1 WHERE path=?""", row)
                db.executemany("INSERT INTO issues VALUES (?,?,?,?)", issues)
                db.executemany("INSERT INTO refs VALUES (?,?,?,?,?,?)", ((key, *r) for r in refs))
        mem = proc.memory_info()
        peak = max(peak, getattr(mem, "peak_wset", mem.rss))
        if progress and monotonic() - last >= 10:
            progress(f"{start + len(batch)}/{len(paths)} this run, RSS {mem.rss // 1048576} MiB, "
                     f"peak {peak // 1048576} MiB")
            last = monotonic()
    if paths or not db.execute("SELECT 1 FROM bases LIMIT 1").fetchone():
        properties.resolve(db)
        mem = proc.memory_info()
        peak = max(peak, getattr(mem, "peak_wset", mem.rss))
    return len(paths), peak


def summary(db):
    counts = dict(db.execute("SELECT status,count(*) FROM packages GROUP BY status"))
    errors = dict(db.execute("SELECT error,count(*) FROM issues GROUP BY error"))
    total, readable, size, seconds = db.execute("""SELECT sum(exports),sum(readable),sum(json_bytes),
                                                 sum(seconds) FROM packages""").fetchone()
    props = properties.counts(db)
    state = "incomplete" if props["pending"] else "partial" if errors else "complete"
    return dict(state=state, total=sum(counts.values()), counts=counts, errors=errors,
                graph=graph.graph_counts(db), properties=props, logic=logic.counts(db),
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


def build_catalog(game, folder, limit, retry, *, rebuild=False, progress=stderr):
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
    if progress:
        progress(f"AssetNav: {index}")
    mapping = native._stamp(stock_source(game).mapping)
    with _mount(game.open_assets()) as reader, closing(sqlite3.connect(index)) as db:
        db.execute("PRAGMA cache_size=-98304")
        source = identity(reader)
        upgraded = prepare(db, source, reader.inventory())
        # An interrupted scan has no reflection report yet. Record the USMAP
        # before committing any packages so a later run can verify its batches.
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS scan_input(mapping TEXT, finished INTEGER)")
            db.execute("DELETE FROM scan_input")
            db.execute("INSERT INTO scan_input VALUES (?,0)", (json.dumps(mapping),))
        native.check_mapping(db, source)
        if upgraded or db.execute("SELECT 1 FROM packages WHERE indexed=0 OR "
                                  "(? AND status IN ('failed','partial')) LIMIT 1", (retry,)).fetchone():
            report_file.unlink(missing_ok=True)
        processed, peak = scan(db, reader, limit, retry, progress=progress)
        report = summary(db)
        if not report["properties"]["pending"]:
            report["reflection"], refreshed = native.index(db, game, source)
            upgraded |= refreshed
            reflection = report["reflection"]
            if reflection["status"] == "mapping-only" or reflection.get("behavior", {}).get("status") == "unavailable":
                report["state"] = "partial"
        if replacing:
            _validate_replacement(db, report)
        check_source(db, Game.open())
        if report["state"] != "incomplete":
            with db:
                db.execute("UPDATE scan_input SET finished=1")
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


def index_mod(args):
    game = Game.open()
    folder = location(game.steam_build_id, args.run) / "mods"
    stock = identity(stock_source(game))
    with mods.writer(folder, args.name):
        return publish_mod(game, folder, stock, args.name, args.containers, stderr)


def publish_mod(game, folder, stock, name, containers, progress):
    def collect(db, paths, source):
        with ExitStack() as stack:
            readers = mods.ModReader()
            for path in paths:
                reader = stack.enter_context(_mount(game.open_assets(path)))
                if identity(reader) != dict(stock, containers=[str(path)]):
                    raise ValueError(f"Reader changed while opening {path}")
                readers.add(reader)
            prepare(db, source, readers.inventory())
            scan(db, readers, progress=progress)
        report = summary(db)
        _validate_replacement(db, report)
        if stock != identity(stock_source(Game.open())):
            raise ValueError("Stock source changed while indexing the mod")
        return report

    return mods.publish(folder, name, containers, stock, collect)


def publish_project(game, folder, stock, project, progress):
    def collect(db, project, assets, source):
        prepare(db, source, set(assets))
        with _mount(editor.open_project(project, assets, source["cueCommit"], game=game,
                                        parents=source["cookedParents"])) as reader:
            scan(db, reader, progress=progress)
            reader.finish(db)
        report = summary(db)
        if report["total"]:
            _validate_replacement(db, report)
        if identity(stock_source(Game.open())) != stock:
            raise ValueError("Stock source changed during project inspection")
        return report, reader.stubs

    return projects.publish(folder, project, stock, collect)


def index_project(args):
    game = Game.open()
    folder = location(game.steam_build_id, args.run) / "projects"
    stock = identity(stock_source(game))
    available = projects.discover(include_historical=bool(args.name))
    if args.name:
        key = mods._key(args.name)
        if key not in available:
            raise ValueError(f"No Project directory for {args.name}")
        available = {key: available[key]}

    reports, failed = [], {}
    for project in available.values():
        try:
            with mods.writer(folder, project.parent.name):
                reports.append(publish_project(game, folder, stock, project, stderr))
        except (OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
            if args.name:
                raise
            failed[project.parent.name] = str(exc)
    if not available:
        raise ValueError("No mod Project directories found")
    partial = failed or any(r["state"] != "complete" for r in reports)
    return dict(state="partial" if partial else "complete", steamBuildId=game.steam_build_id,
                cueCommit=stock["cueCommit"], projects=reports, failed=failed)
