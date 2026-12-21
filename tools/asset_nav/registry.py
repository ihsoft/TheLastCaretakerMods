"""Cooked registry records and their independent IoStore package providers."""

from collections import defaultdict
from contextlib import closing, ExitStack
import json
from pathlib import Path
import sqlite3

from . import catalog, mods, paks, properties, refresh
from .native import _stamp
from .selection import PackagePage


VERSION = 1


def _decode(path, data):
    from CUE4Parse.UE4.AssetRegistry import FAssetRegistryState
    from CUE4Parse.UE4.Readers import FByteArchive
    from CUE4Parse.UE4.Versions import EGame, VersionContainer
    from Newtonsoft.Json import JsonConvert
    from System import Exception as ClrError

    try:
        archive = FByteArchive(path, data, VersionContainer(EGame.GAME_UE5_8))
        try:
            state = FAssetRegistryState(archive)
            if archive.Position != archive.Length:
                raise ValueError("Incomplete registry read")
            # Dependency nodes are a separate section. Only FAssetData proves registration.
            encoded = JsonConvert.SerializeObject(state.PreallocatedAssetDataBuffers)
        finally:
            archive.Dispose()
    except ClrError as exc:
        raise ValueError(f"Cannot decode asset registry ({exc.GetType().Name})") from None
    return json.loads(encoded)


def _record(index, asset):
    tags = asset.get("TagsAndValues", {})
    fields = {k.casefold(): v for k, v in tags.items()}
    return (index, asset["PackageName"], asset["ObjectPath"], asset["AssetClass"],
            fields.get("primaryassettype"), fields.get("primaryassetname"),
            json.dumps(tags, ensure_ascii=False, separators=(",", ":")))


def _document(db, game, owner, progress):
    container, file = owner["container"], owner["path"]
    row = db.execute("SELECT id FROM documents WHERE archive=? AND path=? AND version=?",
                     (container, file, VERSION)).fetchone()
    if row:
        return row[0]
    if progress:
        progress(f"AssetNav: indexing {file} in {container}")
    path = Path(container)
    with paks.mount(game, path, owner["mod"] is None) as reader:
        assets = _decode(file, reader.read_bytes(file))
    identity, = db.execute("SELECT identity FROM archives WHERE archive=?", (container,)).fetchone()
    if _stamp(path) != json.loads(identity)["file"]:
        raise ValueError(f"Archive changed during registry indexing. Retry {container}")
    records = [_record(i, asset) for i, asset in enumerate(assets)]
    doc = db.execute("INSERT OR REPLACE INTO documents(archive,path,version) VALUES (?,?,?)",
                     (container, file, VERSION)).lastrowid
    db.executemany("INSERT INTO registry VALUES (?,?,?,?,?,?,?,?)", ((doc, *r) for r in records))
    return doc


def _registries(db, game, report, progress):
    for archive in report["archives"]:
        container = archive["container"]
        files = db.execute("""SELECT path FROM files WHERE archive=?
                              AND (folded='assetregistry.bin' OR folded LIKE '%/assetregistry.bin')
                              ORDER BY path""", (container,)).fetchall()
        for file, in files:
            owner = dict(mod=archive["mod"], container=container, path=file)
            try:
                doc = _document(db, game, owner, progress)
            except (ValueError, OSError, RuntimeError) as exc:
                report["gaps"].append(dict(owner, error=str(exc)))
                continue
            yield doc, owner


def _primary(kind, name):
    if kind and name and kind.casefold() != "none" and name.casefold() != "none":
        return f"{kind}:{name}"
    return None


def _package_matches(package, selector):
    if not selector:
        return True
    target = package if selector.startswith("/") else package.rsplit("/", 1)[-1]
    return target.casefold() == selector.casefold()


def _identities(db, documents, report):
    # A Blueprint and its generated class can carry the same ID. Require a
    # same-package link in the registry and both records under that ID.
    objects = defaultdict(dict)
    pairs = {}
    summaries = []
    for doc, owner in documents:
        count, packages = db.execute("SELECT count(*),count(DISTINCT package COLLATE NOCASE) FROM registry WHERE doc=?",
                                     (doc,)).fetchone()
        ids = 0
        rows = db.execute("""SELECT package,object,class,primary_type,primary_name,tags FROM registry
                             WHERE doc=? AND primary_type IS NOT NULL""", (doc,))
        local = {}
        generated = set()
        links = {}
        for package, obj, cls, kind, name, tags in rows:
            primary = _primary(kind, name)
            if primary:
                key = primary.casefold()
                local[key, obj.casefold()] = obj
                ids += 1
                if cls.endswith("GeneratedClass"):
                    generated.add((key, obj.casefold()))
                elif cls.endswith("Blueprint"):
                    target = properties._class_path(json.loads(tags).get("GeneratedClass"))
                    if target and target.rpartition(".")[0].casefold() == package.casefold():
                        links[key, target.casefold()] = obj
        for key, target in generated.intersection(links):
            pairs[doc, key, target] = links[key, target]
            del local[key, target]
        for (key, target), obj in local.items():
            objects[key][target] = obj
        summaries.append(dict(owner, entries=count, packages=packages, primaryEntries=ids))
    report["registries"] = summaries
    report["coverage"].update(registries=len(summaries), entries=sum(r["entries"] for r in summaries),
                              primaryConflicts=sum(len(paths) > 1 for paths in objects.values()))
    return objects, pairs


def _matches(db, documents, args, report, combined):
    # Compute conflicts before filtering or paging so a second provider cannot be hidden.
    objects, pairs = _identities(db, documents, report)
    selected = {owner["mod"].casefold() for _, owner in documents if owner["mod"]}
    page = PackagePage(args.limit or 20, selected if combined else None)
    fragment = (args.fragment or "").casefold()
    for doc, owner in documents:
        for ordinal, package, obj, cls, kind, name in db.execute(
                """SELECT ordinal,package,object,class,primary_type,primary_name FROM registry
                   WHERE doc=? ORDER BY ordinal""", (doc,)):
            primary = _primary(kind, name)
            key = (primary or "").casefold()
            if not _package_matches(package, args.package):
                continue
            if args.primary and key != args.primary.casefold():
                continue
            if args.type and (kind or "").casefold() != args.type.casefold():
                continue
            if args.asset_class and cls.casefold() != args.asset_class.casefold():
                continue
            if fragment and fragment not in obj.casefold() and fragment not in key:
                continue
            paths = objects.get(key, {})
            if args.conflicts and len(paths) < 2:
                continue
            entry = dict(owner, ordinal=ordinal, package=package, objectPath=obj, assetClass=cls, primaryId=primary,
                         primaryType=kind, primaryName=name)
            if (doc, key, obj.casefold()) in pairs:
                entry["generatedClassOf"] = pairs[doc, key, obj.casefold()]
            if len(paths) > 1:
                entry["conflictingObjects"] = sorted(paths.values())
            page.add(owner["mod"], entry)
    result = page.result()
    if args.full:
        docs = {(r["container"], r["path"]): doc for doc, r in documents}
        for row in result["results"]:
            doc = docs[row["container"], row["path"]]
            tags, = db.execute("SELECT tags FROM registry WHERE doc=? AND ordinal=?", (doc, row["ordinal"])).fetchone()
            row["tags"] = json.loads(tags)
    report.update(result)


def _providers(game, args, report, combined, progress):
    """Do not merge providers or infer a registry owner from a package mount."""
    folder = catalog.location(game.steam_build_id, args.run)
    index = folder / "catalog.sqlite"
    if not index.is_file():
        raise ValueError("Package catalog unavailable. Use find to prepare the installed graph.")
    if args.run is None:
        refresh.stock(game, folder, progress)
    with ExitStack() as stack:
        db = stack.enter_context(closing(sqlite3.connect(index.as_uri() + "?mode=ro", uri=True)))
        db.execute("BEGIN")
        source = catalog.check_source(db, game)
        yield None, db.execute("SELECT name,status FROM packages WHERE name IS NOT NULL")
        if not combined:
            return
        snapshots = folder / "mods"
        names = None
        if args.mod:
            # Explicit PAK-only registrations have no IoStore snapshot.
            names = [n for n in args.mod if (snapshots / f"mod-{mods._key(n)}.sqlite").is_file()]
            if not names:
                return
        selected, _ = refresh.snapshots(stack, snapshots, names, source, game if args.run is None else None,
                                         progress, inventory=True)
        for snapshot in selected:
            if snapshot.info["stale"]:
                report["gaps"].append(dict(mod=snapshot.name, error=snapshot.info["stale"], source="packages"))
            else:
                yield snapshot.name, snapshot.packages.items()


def _link(game, args, report, combined, progress):
    requested = {row["package"].casefold() for row in report["results"]}
    providers = defaultdict(list)
    try:
        for mod, packages in _providers(game, args, report, combined, progress):
            for name, status in packages:
                if name and (name.casefold() in requested or args.package and _package_matches(name, args.package)):
                    providers[name.casefold()].append(dict(mod=mod, package=name, status=status))
    except (ValueError, RuntimeError, OSError, sqlite3.Error) as exc:
        report["gaps"].append(dict(source="packages", error=str(exc)))
    for row in report["results"]:
        row["packageProviders"] = providers[row["package"].casefold()]
    if args.package:
        report["packageProviders"] = [p for rows in providers.values() for p in rows]


def query(game, args, progress):
    if args.primary is not None and (args.primary.count(":") != 1 or not all(args.primary.split(":"))):
        raise ValueError("Expected a primary asset ID in Type:Name form")
    combined = bool(args.mod or args.all_mods or args.conflicts)
    with paks.sources(game, args, progress, combined=combined) as (db, report):
        db.execute("""CREATE TABLE IF NOT EXISTS registry(
            doc INTEGER REFERENCES documents ON DELETE CASCADE, ordinal INTEGER, package TEXT,
            object TEXT, class TEXT, primary_type TEXT, primary_name TEXT, tags TEXT,
            PRIMARY KEY(doc, ordinal))""")
        documents = list(_registries(db, game, report, progress))
        _matches(db, documents, args, report, combined)
    # Package refresh takes separate writer locks and can outlive a PAK query.
    if report["results"] or args.package:
        _link(game, args, report, combined, progress)
    return report
