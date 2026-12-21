"""Mounted PAK file inventories, independent of the IoStore package graph."""

from collections import defaultdict
from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3

from tools.coordination.locks import mutex
from tools.voyage_tools import Game, open_pak
from tools.voyage_tools.assets import cue_bundle, stock_chunks
from tools.voyage_tools.native import read
from . import catalog, mods
from .native import _stamp
from .selection import PackagePage


@contextmanager
def _index(folder):
    folder.mkdir(parents=True, exist_ok=True)
    with mutex(folder / "paks.lock"), closing(sqlite3.connect(folder / "paks.sqlite")) as db, db:
        db.executescript("""
            PRAGMA foreign_keys=ON;
            PRAGMA cache_size=-32768;
            CREATE TABLE IF NOT EXISTS registrations(mod TEXT COLLATE NOCASE, archive TEXT,
                                                     PRIMARY KEY(mod, archive));
            CREATE TABLE IF NOT EXISTS archives(archive TEXT PRIMARY KEY, identity TEXT, mount TEXT, entries INTEGER);
            CREATE TABLE IF NOT EXISTS files(archive TEXT, path TEXT, folded TEXT, bytes INTEGER,
                                             PRIMARY KEY(archive, path));
            CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, archive TEXT, path TEXT, version INTEGER,
                UNIQUE(archive, path), FOREIGN KEY(archive, path) REFERENCES files ON DELETE CASCADE);
            CREATE TABLE IF NOT EXISTS content(doc INTEGER REFERENCES documents ON DELETE CASCADE,
                                               name TEXT, scope TEXT, folded TEXT, evidence TEXT);
            CREATE INDEX IF NOT EXISTS content_key ON content(doc, name);
            CREATE INDEX IF NOT EXISTS content_order ON content(doc);
        """)
        yield db


def _reader():
    return read(cue_bundle() / "publish-manifest.json")["sourceCommit"]


def mount(game, path, stock):
    # Never pass mod archives to the stock reader.
    return catalog._mount(game.open_paks(path) if stock else open_pak(path))


def _inventory(db, game, path, stock, cue, progress, *, force=False):
    archive = str(path)
    stamp = _stamp(path)
    identity = json.dumps(dict(file=stamp, stock=stock, cue=cue))
    cached = db.execute("SELECT mount,entries FROM archives WHERE archive=? AND identity=?",
                        (archive, identity)).fetchone()
    if cached and not force:
        return cached
    if progress:
        progress(f"AssetNav: indexing PAK {archive}")
    with mount(game, path, stock) as reader:
        entries = reader.inventory()
        prefix = reader.mount_point
    if _stamp(path) != stamp:
        raise ValueError(f"PAK changed during indexing. Retry {archive}")
    db.execute("DELETE FROM files WHERE archive=?", (archive,))
    db.executemany("INSERT INTO files VALUES (?,?,?,?)",
                   ((archive, row.path, _fold(row.path), row.size) for row in entries))
    db.execute("INSERT OR REPLACE INTO archives VALUES (?,?,?,?)", (archive, identity, prefix, len(entries)))
    return prefix, len(entries)


def _fold(path):
    return path.replace("\\", "/").casefold()


def index_pak(args):
    """Replace only explicit paths. A failed read rolls back the whole registration."""
    mods._key(args.name)
    if bool(args.containers) == args.clear:
        raise ValueError("Supply one or more mod .pak files or --clear")
    game = Game.open()
    folder = catalog.location(game.steam_build_id, args.run)
    paths = [Path(p).resolve(strict=True) for p in args.containers]
    if len(set(paths)) != len(paths) or any(p.suffix.lower() != ".pak" or not p.is_file() for p in paths):
        raise ValueError("Supply distinct mod .pak files")
    if paths and set(paths).intersection(stock_chunks(game, ".pak")):
        raise ValueError("Expected a mod PAK, got stock")
    archives = []
    with _index(folder) as db:
        db.execute("DELETE FROM registrations WHERE mod=?", (args.name,))
        cue = _reader() if paths else None
        for path in paths:
            mount, count = _inventory(db, game, path, False, cue, catalog.stderr, force=True)
            db.execute("INSERT INTO registrations VALUES (?,?)", (args.name, str(path)))
            archives.append(dict(container=str(path), mount=mount, files=count))
    return dict(steamBuildId=game.steam_build_id, mod=args.name, registered=archives)


def _registrations(db, folder, names):
    """Use only snapshot identities. PAK files have no USMAP or package freshness dependency."""
    snapshots = {p.stem[4:]: p for p in (folder / "mods").glob("mod-*.sqlite")}
    extra = defaultdict(list)
    for name, path in db.execute("SELECT mod,archive FROM registrations ORDER BY mod,archive"):
        extra[mods._key(name)].append((name, Path(path)))
    keys = [mods._key(n) for n in names] if names else sorted(
        (snapshots.keys() | extra.keys()) - mods.HISTORICAL_MODS)
    if len(set(keys)) != len(keys):
        raise ValueError("Select each mod once")
    for key in keys:
        explicit = extra[key]
        paths = {p: True for _, p in explicit}
        if key in snapshots:
            snapshot = snapshots[key]
            with closing(sqlite3.connect(snapshot.as_uri() + "?mode=ro", uri=True)) as source:
                info = json.loads(source.execute("SELECT identity FROM source").fetchone()[0])
            name = info["mod"]
            if mods._key(name) != key:
                raise ValueError(f"Mod identity does not match snapshot {snapshot}")
            for container in info["modContainers"]:
                paths.setdefault(Path(container).with_suffix(".pak"), False)
        elif explicit:
            name = explicit[0][0]
        else:
            raise ValueError(f"Unknown mod {key}. Run index-mod or index-pak first.")
        for path, required in paths.items():
            yield name, path, required


@contextmanager
def sources(game, args, progress, *, combined):
    """Pin current inventories and their content cache for one query."""
    folder = catalog.location(game.steam_build_id, args.run)
    cue = _reader()
    stock = stock_chunks(game, ".pak")
    if not stock:
        raise ValueError("No stock PAK archives found")
    archives, gaps, absent = [], [], []
    with _index(folder) as db:
        inputs = [(None, path, True) for path in stock]
        if combined:
            inputs.extend(_registrations(db, folder, args.mod))
        for mod, path, required in inputs:
            owner = dict(mod=mod, container=str(path))
            try:
                if not required and not path.exists():
                    absent.append(owner)
                    continue
                mount, count = _inventory(db, game, path, mod is None, cue, progress)
            except (OSError, ValueError, RuntimeError) as error:
                gaps.append(dict(owner, error=str(error)))
                continue
            archives.append(dict(owner, mount=mount, files=count))
        coverage = dict(archives=len(archives), files=sum(a["files"] for a in archives),
                        unreadable=len(gaps), missingSidecars=len(absent))
        yield db, dict(action=args.action, steamBuildId=game.steam_build_id, cueCommit=cue, archives=archives,
                       missingSidecars=absent, gaps=gaps, coverage=coverage)


def query(game, args, progress):
    combined = bool(args.mod or args.all_mods or args.conflicts or args.overrides)
    needle = _fold(args.fragment or "")
    groups = defaultdict(list)
    with sources(game, args, progress, combined=combined) as (db, report):
        for archive in report["archives"]:
            owner = dict(mod=archive["mod"], container=archive["container"])
            for file, key, size in db.execute(
                    "SELECT path,folded,bytes FROM files WHERE archive=? AND instr(folded,?)>0",
                    (archive["container"], needle)):
                groups[key].append(dict(owner, path=file, bytes=size))
    return dict(report, **_matches(groups, args, combined))


def _matches(groups, args, combined):
    selected = {k for k, rows in groups.items() if any(p["mod"] is not None for p in rows)}
    page = PackagePage(args.limit or 20, selected if combined else None)
    for key in sorted(groups):
        providers = groups[key]
        owners = {p["mod"] for p in providers if p["mod"] is not None}
        # Two IDs may point to the same physical PAK. An alias alone is not a collision.
        conflict = len(owners) > 1 and len({Path(p["container"]) for p in providers if p["mod"]}) > 1
        override = bool(owners) and any(p["mod"] is None for p in providers)
        if (args.conflicts and not conflict) or (args.overrides and not override):
            continue
        page.add(key, dict(path=providers[0]["path"], providers=providers, conflict=conflict, override=override))
    return page.result()
