"""Conservative, opt-in pruning of generated editor declarations."""

import json
from pathlib import Path
import re

from tools.unreal_coordination import engine_slot
from .build import _check_tree
from .declarations import DeclarationPlan, HEADER, PROFILE, _read, stamp
from .graph_declarations import render_selection, root_members, validate_profile
from .native import read, write
from .native_defaults import for_profile
from .paths import ToolPaths
from .project import copy_project


def _snapshot(root):
    # Include added, deleted and edited packages, configuration and native sources.
    result = {}
    for entry in root.iterdir():
        if entry.name == "Intermediate":
            continue
        _check_tree(entry)
        for path in entry.rglob("*") if entry.is_dir() else [entry]:
            if path.is_file():
                stat = path.stat()
                result[path.relative_to(root)] = stat.st_size, stat.st_mtime_ns
    return result


def _words(value):
    if isinstance(value, str):
        yield from re.findall(r"[A-Za-z_][A-Za-z_0-9]*", value)
    elif isinstance(value, dict):
        for item in value.values():
            yield from _words(item)
    elif isinstance(value, list):
        for item in value:
            yield from _words(item)


def _scan(root, game):
    from tools.asset_nav import editor, projects
    from .inspection import stock_source

    assets = projects.files(root)
    if not assets or any(p.suffix.lower() != ".uasset" for p, _ in assets.values()):
        raise ValueError("Pruning requires a nonempty project of standalone editor assets")
    if (root / "StockAssets.json").exists() or any((root / "Content").rglob("*.uexp")):
        raise ValueError("Pruning does not cover split or cooked packages")
    names = set()
    blueprints = set()
    with editor.open_project(root, assets, stock_source(game).cue_commit, game=game, parents=[]) as reader:
        for key, (path, package) in assets.items():
            result = reader.inspect(key)
            if package in reader.stubs:
                raise ValueError(f"Cannot verify references inside marked editor stub {package}")
            if result.issues or not result.declared_exports or len(result.exports) != result.declared_exports:
                raise ValueError(f"Incomplete saved package coverage for {package}: {result.issues[:1]}")
            # Graph references and even unconnected editor pins use serialized FNames.
            # Include string references too. A homonym may keep an extra declaration.
            file = editor._loose(path, package, reader.version)
            saved = reader.provider.LoadPackage(file).__implementation__
            names.update(str(item.Name).casefold() for item in saved.NameMap)
            names.update(word.casefold() for word in _words(result.exports))
            if any(obj.get("Type", "").endswith("Blueprint") for obj in result.exports.values()):
                blueprints.add(package)
    if not blueprints:
        raise ValueError("No saved Blueprints identified for declaration pruning")
    return names, sorted(package for _, package in assets.values()), blueprints


def _compile(project, packages, blueprints, work):
    from tools.UnrealEditorSupport.project_support import run_in_fresh_project

    engine = ToolPaths.load().require("engine_root")
    write(project.parent / "import.json", dict(step="catalog", packages=packages, compileBlueprints=True))
    with engine_slot(f"Check editor declarations for {project.parent.parent.parent.name}"):
        run_in_fresh_project(project, engine, work / "support", [],
                             Path(__file__).with_name("_import_blueprints.py"), [])
    rows = read(project.parent / "catalog.json")
    if (set(rows) != set(packages) or {p for p, row in rows.items() if row.get("compiled")} != blueprints
            or (project.parent / "completed.txt").read_text(encoding="utf-8") != "catalog"):
        raise RuntimeError(f"Incomplete editor compilation coverage: {work}")


def _reduce(game, profile, old, names, *, supplied=()):
    from .editor_reflection import declarations

    members = profile["members"]
    pinned = {name for option in ("serialized", "spawnable", "named")
              for name in profile.get(option, [])}
    # Tagged data can intentionally rely on a default absent from saved names.
    pinned.update(profile.get("stored", []))
    # The native constructor can be the only reference to a component.
    pinned.update(profile.get("subobjects", []))
    pinned.update(root_members(profile.get("roots", [])))
    # A named projection must never collapse into an empty or full layout.
    for owner in profile.get("named", []):
        fields = [key for key in members if key.startswith(owner + ".")]
        if not any(key.split(".")[1].casefold() in names or key in pinned for key in fields):
            pinned.update(fields)
    keep = [key for key in members if key in pinned or key.rsplit(".", 1)[-1].casefold() in names]
    removed = sorted(set(members) - set(keep))
    if not removed:
        return {}, []
    # Both generations use the same registrations, including transitive dependencies.
    evidence = declarations(game, members)
    defaults = for_profile(game, profile)
    original, types = render_selection(game.reflection, profile, evidence, supplied=supplied, defaults=defaults)
    if stamp(game, profile, defaults) + original.encode() != old.replace(b"\r\n", b"\n"):
        raise ValueError("The existing generated header has local changes or needs refreshing")
    reduced = dict(profile, members=keep)
    for option in ("exposeCallbacks", "writes"):
        retained = [key for key in reduced.pop(option, []) if key in keep]
        if retained:
            reduced[option] = retained
    body, remaining = render_selection(game.reflection, reduced, evidence, supplied=supplied, defaults=defaults)
    missing = sorted(t for t in types - remaining if t.casefold() in names)
    if missing:
        raise ValueError(f"Pruning would remove referenced types: {missing}")
    return {PROFILE: (json.dumps(reduced, indent=2) + "\n").encode(),
            HEADER: stamp(game, reduced, defaults) + body.encode()}, removed


def checked_removal(project, game, work):
    root = project.parent
    before = _snapshot(root)
    previous = {name: _read(project, name) for name in (PROFILE, HEADER)}
    if not previous[PROFILE]:
        raise ValueError("Missing editor declaration profile")
    profile = json.loads(previous[PROFILE])
    validate_profile(profile)
    if not (previous[HEADER] or b"").replace(b"\r\n", b"\n").startswith(stamp(game, profile)):
        raise ValueError("Refresh the generated editor declarations before pruning")
    names, packages, blueprints = _scan(root, game)
    from .item_stubs import provided_types
    updates, removed = _reduce(game, profile, previous[HEADER], names,
                               supplied=provided_types(project, game))
    report = dict(packages=packages, removed=removed)
    plan = None
    if updates:
        plan = DeclarationPlan(project, game.steam_build_id, previous, updates)
        copy = copy_project(root.parent, work / "Project", project_file=project, game=game, declarations=plan)
        _compile(copy, packages, blueprints, work)
        report.update(compiled=sorted(blueprints), evidence=str(work))
    if before != _snapshot(root):
        raise RuntimeError("Project inputs changed during declaration analysis. Retry on the saved project.")
    return plan, report
