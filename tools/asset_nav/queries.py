"""Run validated queries against independently opened catalog snapshots."""

from contextlib import closing, ExitStack
import sqlite3

from . import access as asset_access, catalog, compare as asset_compare, graph, interprocedural
from . import event_usage, field_usage, function_usage, logic, mods, native, operands, overlay, projects
from . import pak_content, paks, properties, refresh, registry, schemas
from .operations import parse_request
from tools.voyage_tools import Game


PROPERTY_ACTIONS = ("objects", "props", "get", "search")


def execute(request, *, progress=None):
    """Run one structured AssetNav query. Argument errors raise ValueError."""
    return query(parse_request(request), progress=progress)


def compare(args, *, progress=None):
    game = Game.open() if args.after is None else None
    after = args.after or game.steam_build_id
    if args.action == "schema-diff" and not args.users:
        if args.run:
            raise ValueError("--run selects a catalog and requires --users for schema-diff")
        return _schema_diff(args, after)
    if game and args.run is None:
        refresh.stock(game, catalog.location(after, None), progress)
    with ExitStack() as stack:
        def open_catalog(build_id, run=None):
            path = catalog.location(build_id, run) / "catalog.sqlite"
            if not path.is_file():
                raise ValueError(f"Missing comparison catalog {path}")
            db = stack.enter_context(closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)))
            db.execute("BEGIN")
            return asset_compare.Catalog(db, build_id, catalog.SCHEMA)

        previous = open_catalog(args.before)
        current = open_catalog(after, args.run)
        if game:
            catalog.check_source(current.db, game)
        if args.action == "schema-diff":
            return _schema_diff(args, after, (previous, current))
        snapshots, _ = refresh.snapshots(stack, catalog.location(after, args.run) / "mods", None,
                                         current.source, game if args.run is None else None, progress,
                                         inventory=True)
        return asset_compare.compare(previous, current, catalog.REPO / "mods", args, snapshots)


def _schema_diff(args, after, catalogs=()):
    limit = args.limit or 20
    layout = schemas.load(args.before, after, args.type, catalogs)
    result = dict(action=args.action, before=args.before, after=after, selected=args.type,
                  **layout.report(limit))
    if catalogs:
        result["coverage"] = dict(before=catalogs[0].describe(), after=catalogs[1].describe())
        result["users"] = dict(before=layout.before.exports(catalogs[0].db, limit),
                               after=layout.after.exports(catalogs[1].db, limit))
    return result


def query(args, *, progress=None):
    if args.action in ("compare", "schema-diff"):
        return compare(args, progress=progress)
    game = Game.open()
    if args.action == "paks":
        return paks.query(game, args, progress)
    if args.action == "pak-search":
        return pak_content.query(game, args, progress)
    if args.action == "registry":
        return registry.query(game, args, progress)
    index = catalog.location(game.steam_build_id, args.run) / "catalog.sqlite"
    if args.run is None:
        refresh.stock(game, index.parent, progress)
    if not index.is_file():
        raise ValueError(f"Missing graph {index}. Build it with python -m tools.asset_nav")
    with ExitStack() as stack:
        db = stack.enter_context(closing(sqlite3.connect(index.as_uri() + "?mode=ro", uri=True)))
        db.execute("BEGIN")
        source = catalog.check_source(db, game)
        installed = game if args.run is None else None
        if args.action in ("projects", "project-users", "project-diff") or getattr(args, "project", None):
            selected, missing = refresh.snapshots(
                stack, index.parent / "projects", args.project, source, installed, progress, project=True,
                inventory=args.action in ("projects", "project-users") and not args.project)
            if args.action == "projects":
                result = mods.review(db, selected, project=True)
            elif args.action == "project-users":
                result = mods.consumers(db, selected, args.names[0], args.depth, project=True)
            elif args.action == "project-diff":
                (cooked,), _ = refresh.snapshots(stack, index.parent / "mods", [args.cooked or selected[0].name],
                                                 source, installed, progress)
                result = projects.compare(selected[0], cooked)
            else:
                return _combined(db, args, game, source, selected, project=True)
            return dict(action=args.action, steamBuildId=game.steam_build_id, missing=missing, **result)
        if args.action in ("mods", "mod-users") or args.mod or args.all_mods:
            inventory = args.action == "mods" or args.all_mods or (args.action == "mod-users" and not args.mod)
            selected, _ = refresh.snapshots(stack, index.parent / "mods", args.mod, source,
                                            installed, progress, inventory=inventory)
            if args.action in ("mods", "mod-users"):
                result = (mods.review(db, selected) if args.action == "mods" else
                          mods.consumers(db, selected, args.names[0], args.depth))
                return dict(action=args.action, steamBuildId=game.steam_build_id, **result)
            excluded = {m.name: m.info["stale"] for m in selected if m.info["stale"]}
            current = [m for m in selected if not m.info["stale"]]
            if not current:
                raise ValueError("No current cooked snapshots. Check mods or run index-mod.")
            result = _combined(db, args, game, source, current)
            if excluded:
                result["excludedStale"] = excluded
            return result
        return _query(db, args, game, source)


def _combined(db, args, game, source, selected, *, project=False):
    templates = args.action in PROPERTY_ACTIONS or args.action == "access"
    scripts = args.action in logic.ACTIONS or args.action in operands.ACTIONS or args.action in native.ACTIONS
    owners = overlay.compose(db, selected, graph=not (templates or scripts), templates=templates, project=project)
    source = dict(source, modOwners=owners, editorProjects=project)
    result = _query(db, args, game, source)
    result["projectPackages" if project else "modPackages"] = overlay.referenced_mods(result, owners)
    result["projects" if project else "mods"] = [m.name for m in selected]
    if project:
        result["cookedParents"] = [dict(row, project=m.name) for m in selected for row in m.info["cookedParents"]]
    return result


def _query(db, args, game, source):
    coverage = dict(db.execute("SELECT status,count(*) FROM packages GROUP BY status"))
    if args.action in native.ACTIONS or args.action in operands.ACTIONS or args.action == "access":
        module = operands if args.action in operands.ACTIONS else native
        if args.action == "access":
            module = asset_access
        elif args.action == "field-usage":
            module = field_usage
        elif args.action == "function-usage":
            module = function_usage
        elif args.action == "event-usage":
            module = event_usage
        elif args.action == "effects" or (args.action == "origins" and args.hops):
            module = interprocedural
        result = module.query(db, args, game, source)
        return dict(action=args.action, steamBuildId=game.steam_build_id, cueCommit=source["cueCommit"],
                    coverage=coverage, **result)
    if args.action in PROPERTY_ACTIONS or args.action in logic.ACTIONS:
        module = properties if args.action in PROPERTY_ACTIONS else logic
        result = module.query(db, args, owners=source.get("modOwners"))
        return dict(action=args.action, steamBuildId=game.steam_build_id, cueCommit=source["cueCommit"],
                    coverage=coverage, **result)
    if args.action == "view":
        if coverage.get("pending"):
            raise ValueError("Finish scanning pending packages before exporting a graph view.")
        folder = catalog.REPO / "Tmp/tools/AssetNav/views"
        output = graph.export_view(db, args.names[0], source, coverage, folder)
        return dict(view=str(output), coverage=coverage)
    result = graph.query(db, args.action, args.names, kind=args.kind, depth=args.depth,
                         limit=args.limit or 20, owners=source.get("modOwners"))
    return dict(action=args.action, steamBuildId=game.steam_build_id, cueCommit=source["cueCommit"],
                coverage=coverage, kind=args.kind, **result)
