"""Independent cooked mod snapshots and cross-provider package evidence."""

from collections import defaultdict, deque
from contextlib import closing, contextmanager
from dataclasses import dataclass
from glob import escape
import json
from pathlib import Path
import re
import sqlite3

from tools.coordination.locks import mutex, try_lock
from tools.voyage_tools.paths import REPO
from .native import _stamp

HISTORICAL_MODS = frozenset({"voyageautoloader", "pearfix", "lazarusreturn"})


def _key(name):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", name):
        raise ValueError("Use a mod ID starting with a letter or digit and containing only letters, digits, . _ -")
    return name.lower()


def _inputs(containers, stock):
    files = [_stamp(REPO / stock["mapping"])]
    for path in containers:
        parts = [path, path.with_suffix(".ucas")]
        parts.extend(sorted(path.parent.glob(escape(path.stem) + "_s[0-9]*.ucas")))
        files.extend(_stamp(part) for part in parts)
    return files


class ModReader:
    """Route an inventory path back to the exact container that supplied it."""

    def __init__(self):
        self.readers = {}

    def add(self, reader):
        for path in reader.inventory():
            if path in self.readers:
                raise ValueError(f"Duplicate mod package path: {path}")
            self.readers[path] = reader

    def inspect(self, path):
        return self.readers[path].inspect(path)

    def inventory(self):
        return set(self.readers)


def publish(folder, name, containers, stock, scan):
    """Reindex one mod from scratch. Only publish a checked, closed database."""
    _key(name)
    paths = [Path(p).resolve(strict=True) for p in containers]
    if not paths or len(set(paths)) != len(paths) or any(p.suffix.lower() != ".utoc" for p in paths):
        raise ValueError("Supply distinct cooked mod .utoc files")
    if set(paths).intersection(map(Path, stock["containers"])):
        raise ValueError("Expected a mod container, got stock")
    with replacement(folder, name) as (db, active):
        source = dict(stock, mod=name, files=_inputs(paths, stock), modContainers=list(map(str, paths)))
        report = scan(db, paths, source)
        if source["files"] != _inputs(paths, stock):
            raise ValueError("Mod inputs changed while indexing. Retry index-mod.")
    return dict(source=source, database=str(active), **report)


def writer(folder, name, *, wait=False):
    """Serialize the input recheck and publication for one snapshot."""
    key = _key(name)
    folder.mkdir(exist_ok=True, parents=True)
    path = folder / f"mod-{key}.lock"
    if wait:
        return mutex(path)
    lock = try_lock(path)
    if lock is None:
        raise RuntimeError(f"Mod index already in use: {name}")
    return lock


@contextmanager
def replacement(folder, name):
    """Publish a checked snapshot under the caller's writer lock."""
    active = folder / f"mod-{_key(name)}.sqlite"
    candidate = active.with_suffix(".tmp")
    try:
        candidate.unlink(missing_ok=True)
        with closing(sqlite3.connect(candidate)) as db:
            yield db, active
            if db.execute("SELECT 1 FROM packages WHERE name IS NULL OR indexed=0").fetchone():
                raise ValueError("Incomplete mod package identity. Keeping the previous snapshot.")
        candidate.replace(active)
    finally:
        candidate.unlink(missing_ok=True)


@dataclass
class Snapshot:
    name: str
    db: sqlite3.Connection
    packages: dict
    info: dict
    available: bool = True


def open_snapshots(stack, folder, names, stock, *, inventory=False):
    """Pin each reader independently, including when more than ten mods are selected."""
    paths = sorted(folder.glob("mod-*.sqlite"))
    if names:
        paths = [folder / f"mod-{_key(name)}.sqlite" for name in names]
        if len(set(paths)) != len(names):
            raise ValueError("Select each mod once")
    else:
        paths = [p for p in paths if p.stem[4:].casefold() not in HISTORICAL_MODS]
    if not paths and not inventory:
        raise ValueError("No indexed mods. Run index-mod first.")
    snapshots = []
    for path in paths:
        if not path.is_file():
            raise ValueError(f"Missing mod index {path}. Run index-mod first.")
        db = stack.enter_context(closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)))
        db.execute("BEGIN")
        source = json.loads(db.execute("SELECT identity FROM source").fetchone()[0])
        name = source.pop("mod")
        if _key(name) != path.stem[4:]:
            raise ValueError(f"Mod identity does not match snapshot {path}")
        containers = source.pop("modContainers")
        files = source.pop("files")
        reason = None
        available = True
        try:
            current = _inputs([Path(p) for p in containers], stock)
            if source != stock:
                reason = "different stock source or schema"
            elif files != current:
                reason = "container files or mapping changed"
        except OSError as exc:
            reason = str(exc)
            available = False
        if reason and not inventory:
            raise ValueError(f"Stale mod {name}: {reason}. Reindex it or select other mods.")
        packages = dict(db.execute("SELECT name,status FROM packages"))
        info = dict(name=name, containers=containers, stale=reason, packages=len(packages),
                    coverage=dict(db.execute("SELECT status,count(*) FROM packages GROUP BY status")))
        snapshots.append(Snapshot(name, db, packages, info, available))
    return snapshots


def review(db, snapshots, *, project=False):
    """Retain every provider of a shared path. Load order is not known here."""
    info = [m.info for m in snapshots]
    snapshots = [m for m in snapshots if not m.info["stale"]]
    providers = defaultdict(list)
    stock = {p.casefold() for p, in db.execute("SELECT name FROM packages WHERE name IS NOT NULL")}
    for mod in snapshots:
        for path in mod.packages:
            providers[path.casefold()].append(mod.name)
    overrides, conflicts, links = [], [], []
    for mod in snapshots:
        seen = set()
        for path in sorted(mod.packages):
            key = path.casefold()
            names = providers[key]
            if key in stock:
                overrides.append(dict(package=path, mod=mod.name))
            if len(names) > 1 and names[0] == mod.name:
                conflicts.append(dict(package=path, mods=names))
        for src, target, ordinal, field in mod.db.execute("""
                SELECT p.name,r.target,r.ordinal,r.field FROM refs r JOIN packages p ON p.id=r.src
                ORDER BY p.name,r.target,r.ordinal,r.field"""):
            key = target.casefold()
            names = providers.get(key, [])
            if not names or mod.name in names or (src, key) in seen:
                continue
            seen.add((src, key))
            links.append(dict(mod=mod.name, source=src, target=target, providers=names,
                              stockAlsoProvides=key in stock, ordinal=ordinal, field=field))
    if project:
        return dict(projects=info, stockPathMatches=overrides, sharedProjectPaths=conflicts,
                    crossProjectReferences=links)
    return dict(mods=info, overrides=overrides, conflicts=conflicts,
                crossModReferences=links)


def consumers(db, snapshots, package, depth, *, project=False):
    """Reverse search by package identity across all possible providers, including conflicts."""
    stale = {m.name: m.info["stale"] for m in snapshots if m.info["stale"]}
    snapshots = [m for m in snapshots if not m.info["stale"]]
    if not snapshots:
        if project:
            raise ValueError("No current project snapshots. Check projects or run index-project.")
        raise ValueError("No current mod snapshots. Run mods to check coverage or index-mod to add a build.")
    paths = {p.casefold(): p for p, in db.execute("SELECT name FROM packages WHERE name IS NOT NULL")}
    for mod in snapshots:
        paths.update((p.casefold(), p) for p in mod.packages)
    key = package.casefold()
    if key.startswith("/"):
        matches = [paths[key]] if key in paths else []
    else:
        matches = [p for k, p in paths.items() if k.endswith("/" + key)]
    if len(matches) != 1:
        raise ValueError(f"Expected one package for {package!r}. Use a full virtual path. Matches: {matches[:5]}")
    start = matches[0]
    queue = deque([(start, [])])
    seen = {start.casefold()}
    results = {}
    providers = [(None, db)] + [(m.name, m.db) for m in snapshots]
    while queue:
        target, tail = queue.popleft()
        for mod, catalog in providers:
            for src, ordinal, field in catalog.execute("""
                    SELECT p.name,r.ordinal,r.field FROM refs r JOIN packages p ON p.id=r.src
                    WHERE r.target=? ORDER BY p.name,r.ordinal,r.field""", (target,)):
                visit = len(tail) + 1 < depth and src.casefold() not in seen
                if not visit and (not mod or mod in results):
                    continue
                chain = [dict(mod=mod, source=src, target=target, ordinal=ordinal, field=field), *tail]
                if mod:
                    results.setdefault(mod, chain)
                if visit:
                    seen.add(src.casefold())
                    queue.append((src, chain))
    coverage = {m.name: m.info["coverage"] for m in snapshots}
    return dict(package=start, depth=depth, **{"checkedProjects" if project else "checkedMods": coverage},
                excludedStale=stale, stockCoverage=dict(db.execute("SELECT status,count(*) FROM packages GROUP BY status")),
                providers=[m.name for m in snapshots if any(p.casefold() == start.casefold() for p in m.packages)],
                possibleConsumers=[dict(mod=mod, hops=hops) for mod, hops in results.items()])
