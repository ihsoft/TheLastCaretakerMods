"""Keep installed-build queries current. Never refresh an explicit historical input."""

from contextlib import closing, ExitStack
import sqlite3

from tools.coordination.locks import mutex
from . import catalog, mods, native, projects


def _state(path, game, *, staged=False):
    if not path.is_file():
        return "missing"
    # Only the writer can open a staged file, including for journal recovery.
    mode = "rw" if staged else "ro"
    with closing(sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True)) as db:
        db.execute("BEGIN")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='source'").fetchone():
            return "empty"
        try:
            source = catalog.check_source(db, game)
        except native.MappingChanged:
            return "mapping changed"
        except catalog.StaleSource:
            return "source changed"
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='scan_input'").fetchone():
            if not db.execute("SELECT 1 FROM scan_input WHERE finished=1").fetchone():
                return "unfinished"
        elif not native._metadata(db):
            return "unverified mapping"
        if db.execute("SELECT 1 FROM packages WHERE indexed=0 OR status='pending' LIMIT 1").fetchone():
            return "unfinished"
        if native.needs_refresh(db, game, source):
            return "unfinished"
    return "current"


def stock(game, folder, progress):
    active = folder / "catalog.sqlite"
    reason = _state(active, game)
    if reason == "current":
        return
    folder.mkdir(parents=True, exist_ok=True)
    if progress:
        progress(f"AssetNav: {reason}, waiting for the catalog writer")
    with mutex(folder / "scan.lock"):
        reason = _state(active, game)
        if reason == "current":
            return
        candidate = _state(folder / "rebuild.sqlite", game, staged=True)
        resume = candidate in ("current", "unfinished") or (candidate == "missing" and reason == "unfinished")
        if progress:
            progress("AssetNav: resuming catalog" if resume else "AssetNav: rebuilding catalog")
        catalog.build_catalog(game, folder, None, False, rebuild=not resume, progress=progress)
        if _state(active, game) != "current":
            raise ValueError("Catalog changed during refresh. Retry or use focused inspection.")


def _pending(selected, missing):
    work = {m.name: m.info for m in selected if m.info["stale"] and m.available}
    work.update((row["name"], row) for row in missing if row["reason"] == "not indexed")
    return work


def snapshots(stack, folder, names, source, game, progress, *, project=False, inventory=False):
    """Pin fresh readers once. Release stale handles before replacing files on Windows."""
    def read(readers, ids, listing):
        if project:
            return projects.open_snapshots(readers, folder, ids, source, inventory=listing)
        return mods.open_snapshots(readers, folder, ids, source, inventory=listing), []

    if game is None:
        return read(stack, names, inventory)
    with ExitStack() as readers:
        selected, missing = read(readers, names, True)
        work = _pending(selected, missing)
        if not work and (inventory or not missing and selected and all(m.available for m in selected)):
            stack.enter_context(readers.pop_all())
            return selected, missing

    failures = {}
    for name in work:
        try:
            with mods.writer(folder, name, wait=True):
                with ExitStack() as check:
                    pending = _pending(*read(check, [name], True))
                if not pending:
                    continue
                if progress:
                    progress(f"AssetNav: refreshing {'project' if project else 'mod'} {name}")
                if project:
                    path = projects.discover(include_historical=bool(names)).get(mods._key(name))
                    if path is None:
                        raise ValueError(f"No Project directory for {name}")
                    catalog.publish_project(game, folder, source, path, progress)
                else:
                    info, = pending.values()
                    catalog.publish_mod(game, folder, source, info["name"], info["containers"], progress)
        except (OSError, RuntimeError, ValueError, sqlite3.Error) as error:
            if not inventory:
                raise ValueError(f"Cannot refresh {name}: {error}") from error
            failures[name] = str(error)
    selected, missing = read(stack, names, inventory)
    for item in selected:
        if item.info["stale"] and item.name in failures:
            item.info["stale"] = failures[item.name]
    for row in missing:
        if row["name"] in failures:
            row["reason"] = failures[row["name"]]
    return selected, missing
