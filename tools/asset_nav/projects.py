"""Project discovery, saved-source coverage and comparison with cooked snapshots."""

from contextlib import closing
import json
import sqlite3

from tools.voyage_tools.paths import REPO
from . import impact, mods
from .native import _stamp


def discover(*, include_historical=False):
    return {p.parent.name.casefold(): p for p in sorted((REPO / "mods").glob("*/Project"))
            if p.is_dir() and (include_historical or p.parent.name.casefold() not in mods.HISTORICAL_MODS)}


def files(project):
    result = {}
    names = set()
    for path, package in impact.project_assets(project):
        if not path.resolve().is_relative_to(project.resolve()):
            raise ValueError(f"Asset outside project: {path}")
        if package.casefold() in names:
            raise ValueError(f"Duplicate project package {package}")
        names.add(package.casefold())
        result[path.relative_to(project).as_posix()] = (path, package)
    return result


def stamps(assets):
    return [_stamp(path) for path, _ in assets.values()]


def publish(folder, project, stock, collect):
    name = project.parent.name
    assets = files(project)
    if not assets:
        raise ValueError(f"No saved project assets in {project}")
    source = dict(stock, project=name, files=stamps(assets))
    with mods.replacement(folder, name) as (db, active):
        report, stubs = collect(db, project, assets, source)
        db.execute("CREATE TABLE stubs(name TEXT PRIMARY KEY COLLATE NOCASE)")
        with db:
            db.executemany("INSERT INTO stubs VALUES (?)", ((p,) for p in stubs))
        if stamps(files(project)) != source["files"]:
            raise ValueError(f"Project changed during indexing. Retry index-project {name}")
        issues = [dict(path=p, ordinal=i, error=e, detail=d) for p, i, e, d in db.execute(
            "SELECT path,ordinal,error,detail FROM issues ORDER BY path,ordinal LIMIT 10")]
    return dict(name=name, database=str(active), saved=len(assets), stubs=len(stubs),
                issues=issues, **report)


def open_snapshots(stack, folder, names, stock, *, inventory=False):
    projects = discover(include_historical=bool(names))
    indexed = {p.stem[4:]: p for p in folder.glob("mod-*.sqlite")}
    keys = [mods._key(n) for n in names] if names else sorted(
        projects.keys() | (indexed.keys() - mods.HISTORICAL_MODS))
    if len(set(keys)) != len(keys):
        raise ValueError("Select each project once")
    selected, missing = [], []
    for key in keys:
        if key not in projects or key not in indexed:
            if not inventory:
                raise ValueError(f"Missing project or snapshot for {key}. Check projects or run index-project.")
            missing.append(dict(name=projects[key].parent.name if key in projects else key,
                                reason="not indexed" if key in projects else "project missing"))
            continue
        project = projects[key]
        db = stack.enter_context(closing(sqlite3.connect(indexed[key].as_uri() + "?mode=ro", uri=True)))
        db.execute("BEGIN")
        source = json.loads(db.execute("SELECT identity FROM source").fetchone()[0])
        name = source.pop("project")
        saved = source.pop("files")
        reason = None
        if source != stock or name != project.parent.name:
            reason = "different project, reader or game version"
        else:
            try:
                if stamps(files(project)) != saved:
                    reason = "saved assets changed"
            except (ValueError, OSError) as exc:
                reason = str(exc)
        if reason and not inventory:
            raise ValueError(f"Stale project {name}: {reason}. Run index-project {name}.")
        packages = dict(db.execute("SELECT name,status FROM packages"))
        stubs = [p for p, in db.execute("SELECT name FROM stubs ORDER BY name")]
        info = dict(name=name, stale=reason, saved=len(saved), packages=len(packages), stubs=stubs,
                    coverage=dict(db.execute("SELECT status,count(*) FROM packages GROUP BY status")))
        selected.append(mods.Snapshot(name, db, packages, info))
    return selected, missing


def compare(project, cooked):
    saved = {p.casefold(): p for p in project.packages}
    stubs = {p.casefold(): p for p in project.info["stubs"]}
    built = {p.casefold(): p for p in cooked.packages}
    return dict(project=project.name, cooked=cooked.name, containers=cooked.info["containers"],
                matchingPaths=len(saved.keys() & built.keys()),
                projectOnly=sorted(saved[k] for k in saved.keys() - built.keys()),
                cookedOnly=sorted(built[k] for k in built.keys() - saved.keys() - stubs.keys()),
                cookedStubPaths=sorted(stubs[k] for k in stubs.keys() & built.keys()))
