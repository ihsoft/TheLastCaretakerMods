"""Find local mod evidence for reviewing observed stock package differences."""

from collections import defaultdict, deque
from functools import cache
import re

from .mods import HISTORICAL_MODS


_PACKAGE = re.compile(rb"/[A-Za-z0-9_]+/[A-Za-z0-9_/-]+")
_PARENT = re.compile(rb"Voyage[A-Za-z0-9_]+\b")
_SOURCE = {".py", ".lua", ".ps1", ".cpp", ".h", ".json", ".ini"}
_ASSET = {".uasset", ".umap"}


def project_assets(project):
    mounts = [("Game", project / "Content")]
    mounts.extend((p.parent.name, p) for p in sorted((project / "Plugins").glob("*/Content")))
    for mount, folder in mounts:
        for path in sorted(folder.rglob("*")):
            if path.suffix.lower() in _ASSET and path.is_file():
                yield path, "/" + mount + "/" + path.relative_to(folder).with_suffix("").as_posix()


def _sources(mod):
    project = mod / "Project"
    yield from project_assets(project)
    for folder in (mod, mod / "Build", project / "Source", project / "EditorSupport", mod / "Scripts"):
        paths = folder.glob("*") if folder == mod else folder.rglob("*")
        for path in sorted(paths):
            if path.suffix.lower() in _SOURCE and path.is_file():
                yield path, None


def _evidence(mod, inventory, parents, unreadable):
    # Prefer exact project paths over strings. Neither establishes release
    # ownership: editor stubs and non-executed code can contain both.
    seeds, literals, hints = {}, {}, {}
    files = 0
    for path, package in _sources(mod):
        files += 1
        relative = path.relative_to(mod.parent.parent).as_posix()
        if package and package.casefold() in inventory:
            seeds[package.casefold()] = dict(kind="project-path", file=relative)
        try:
            data = path.read_bytes()
        except OSError as exc:
            unreadable.append(dict(file=relative, error=str(exc)))
            continue
        for match in _PACKAGE.finditer(data):
            prefix = data[match.start()-1:match.start()]
            if prefix.isalnum() or prefix in (b"/", b"_"):
                continue
            key = match[0].decode("ascii").casefold()
            if key in inventory:
                literals.setdefault(key, dict(kind="package-string", file=relative))
        for match in _PARENT.finditer(data):
            if match.start() and data[match.start()-1:match.start()].isalnum():
                continue
            name = match[0].decode("ascii")
            for key in parents.get(name, ()):
                hints.setdefault(key, dict(kind="parent-name", file=relative, name=name,
                                          catalog=parents[name][key]))
    return literals | seeds, hints, files


def review(before, after, mods, changed, depth, limit):
    report = dict(depth=depth, candidates=[], scanned=[], noSources=[], unreadable=[])
    if not changed:
        return report
    inventory = before.packages.keys() | after.packages.keys()
    parents = defaultdict(dict)
    catalogs = {"before": before, "after": after}
    for side, catalog in catalogs.items():
        for package, parent in catalog.db.execute("""SELECT p.name,o.super_name FROM objects o
                JOIN packages p ON p.id=o.src WHERE o.default_path IS NOT NULL
                AND o.super_path='/Script/Voyage' AND o.super_name IS NOT NULL AND p.name IS NOT NULL"""):
            key = package.casefold()
            if key in changed and (m := re.fullmatch("Class'([A-Za-z0-9_]+)'", parent)):
                parents[m[1]][key] = side

    @cache
    def neighbors(side, key):
        catalog = catalogs[side]
        item = catalog.packages[key]
        return [target.casefold() for target, in catalog.db.execute(
            "SELECT DISTINCT target FROM refs WHERE src=? ORDER BY target", (item.id,))]

    for mod in sorted(mods.iterdir()):
        if not mod.is_dir() or mod.name.casefold() in HISTORICAL_MODS:
            continue
        seeds, hints, files = _evidence(mod, inventory, parents, report["unreadable"])
        if not files:
            report["noSources"].append(mod.name)
            continue
        report["scanned"].append(dict(mod=mod.name, files=files, stockPaths=len(seeds)))
        hits = {}
        # Walk each version separately. Combining edges across builds can
        # invent a dependency chain which never existed in either.
        for side, catalog in catalogs.items():
            seen = seeds.keys() & catalog.packages.keys()
            queue = deque((key,) for key in sorted(seen, key=lambda k: (seeds[k]["kind"] != "project-path", k)))
            while queue:
                route = queue.popleft()
                key = route[-1]
                if key in changed and (key not in hits or len(route) < len(hits[key]["path"])):
                    hits[key] = dict(**seeds[route[0]], catalog=side,
                                     path=[catalog.packages[k].name for k in route])
                if len(route) <= depth:
                    for target in neighbors(side, key):
                        if target in catalog.packages and target not in seen:
                            seen.add(target)
                            queue.append((*route, target))
        for key, hint in hints.items():
            hits.setdefault(key, dict(**hint, path=[catalogs[hint["catalog"]].packages[key].name]))
        if hits:
            ordered = sorted(hits.values(), key=lambda h: (h["kind"] == "parent-name", len(h["path"]), h["path"]))
            report["candidates"].append(dict(mod=mod.name, packages=len(hits), evidence=ordered[:limit],
                                             truncated=len(hits) > limit))
    return report
