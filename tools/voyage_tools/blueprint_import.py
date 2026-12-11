"""Seed editable data-only Actor Blueprints from the installed game's cooked exports."""

from pathlib import Path
import shutil
import sys
from uuid import uuid4

from .assets import extract_packages, virtual_path
from .build import _check_path, _check_tree
from .native import read, run_tool, write
from .paths import REPO


def _references(value, dependencies):
    if isinstance(value, list):
        for item in value:
            _references(item, dependencies)
    if not isinstance(value, dict):
        return
    if "TableId" in value:
        package = value["TableId"].split(".")[0]
        item = dependencies.setdefault(package, dict(type="StringTable", keys=[]))
        if value["Key"] not in item["keys"]:
            item["keys"].append(value["Key"])
    elif "ObjectName" in value and value.get("ObjectPath", "").startswith("/Game/"):
        package = value["ObjectPath"].split(".")[0]
        kind, _, name = value["ObjectName"].partition("'")
        if name == package.rsplit("/", 1)[1] + "'":
            dependencies[package] = dict(type=kind)
    for child in value.values():
        _references(child, dependencies)


def _class_path(ref):
    return ref["ObjectPath"].split(".")[0] + "." + ref["ObjectName"].split("'")[1]


def _blueprint(asset, changes, stub):
    exports = asset.objects
    cls, = (x for x in exports if x["Type"] == "BlueprintGeneratedClass")
    if (set(cls.get("Properties", {})) - {"SimpleConstructionScript", "InheritableComponentHandler"}
            or any(x["Type"] != "ObjectProperty" for x in cls.get("ChildProperties", []))):
        raise ValueError(f"Only data-only actors with component properties are supported: {asset.package}")
    parent = _class_path(cls.get("Super") or cls["SuperStruct"])
    objects, nodes = {}, []
    for obj in exports:
        name, kind = obj["Name"], obj["Type"]
        fields = obj.get("Properties", {})
        if kind == "SCS_Node":
            template = exports[int(fields["ComponentTemplate"]["ObjectPath"].rsplit(".", 1)[1])]
            children = [exports[int(ref["ObjectPath"].rsplit(".", 1)[1])]["Name"]
                        for ref in fields.get("ChildNodes", [])]
            nodes.append(dict(name=fields["InternalVariableName"], guid=fields["VariableGUID"], node=name,
                              template=template["Name"], component=_class_path(fields["ComponentClass"]),
                              children=children))
        elif kind in {"BlueprintGeneratedClass", "SimpleConstructionScript"}:
            continue
        elif kind == "InheritableComponentHandler" and not fields:
            continue
        else:
            if "RF_ClassDefaultObject" in obj["Flags"]:
                role = "default"
            elif "RF_DefaultSubObject" in obj["Flags"]:
                role = "native"
            elif name.endswith("_GEN_VARIABLE"):
                role = "template"
            else:
                raise ValueError(f"Unsupported stock export {asset.package}.{name} ({kind})")
            objects[name] = dict(kind=role, type=kind, fields=list(fields),
                                 changes={c.name: c.after for c in changes if c.owner == name})
    if (not nodes or nodes[0]["name"] != "DefaultSceneRoot"
            or nodes[0]["children"] != [n["node"] for n in nodes[1:]]
            or any(n["children"] for n in nodes[1:])
            or {x["Name"] for x in cls.get("ChildProperties", [])} - {n["name"] for n in nodes}
            or {n["template"] for n in nodes} != {k for k, v in objects.items() if v["kind"] == "template"}):
        raise ValueError(f"Unsupported construction script in {asset.package}")
    return dict(parent=parent, objects=objects, nodes=nodes, stub=stub,
                handler="InheritableComponentHandler" in cls["Properties"])


def plan_import(game, work, edits):
    assets = {}
    plan = dict(blueprints={}, dependencies={})

    def collect(package):
        if package in assets:
            return assets[package]
        asset = extract_packages(game, work / f"stock-{len(assets)}", [package])[package]
        assets[package] = asset
        edit = edits.get(package)
        changes = edit._resolved(asset, collect)[2] if edit else []
        bp = _blueprint(asset, changes, edit is None)
        if bp["parent"].startswith("/Game/"):
            collect(bp["parent"].split(".")[0])
        plan["blueprints"][package] = bp
        _references(asset.objects, plan["dependencies"])
        return asset

    for package in edits:
        collect(package)
    for package in plan["dependencies"]:
        virtual_path(package)
    return plan, assets


def editor_step(project, engine, work, plan, step):
    folder = project.parent
    write(folder / "import.json", dict(plan, step=step))
    done = folder / "completed.txt"
    done.unlink(missing_ok=True)
    script = Path(__file__).with_name("_import_blueprints.py")
    run_tool(work / step, engine / "Engine/Binaries/Win64/UnrealEditor-Cmd.exe", project,
             "-run=pythonscript", f"-script={script}", f"-abslog={work / (step + '.log')}",
             "-unattended", "-nullrhi", "-nop4", "-nosplash", "-nocrashreports", "-ddc=NoZenLocalFallback",
             memory=8192, timeout=180)
    if done.read_text(encoding="utf-8") != step:
        raise RuntimeError(f"Incomplete stock Blueprint import: {work / step}")


def reconstruct(project, engine, work, plan, assets):
    editor_step(project, engine, work, plan, "dependencies")
    files = []
    for asset in assets.values():
        for source in (asset.header, asset.export):
            target = project.parent / "Content" / (asset.package[6:] + source.suffix)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                raise FileExistsError(target)
            shutil.copyfile(source, target)
            files.append(target)
    editor_step(project, engine, work, plan, "read")
    for target in files:
        target.unlink()
    editor_step(project, engine, work, read(project.parent / "values.json"), "author")


def _verify_import(mod, game, project, engine, work, edits, assets):
    """Check generated sources before replacing authored files. Never run on a warm build."""
    from .build import BuildRun
    from .container import pack, reopen
    from .project_mod import cook_assets

    run = BuildRun(mod.mod, "import", work / "check")
    run.stage.mkdir(parents=True)
    cook_assets(run, project, engine, list(edits), [])
    _, container = pack(run, game, list(edits), script_objects=True)
    for package, edit in edits.items():
        _, expected = edit.resolve(assets[package], load_parent=assets.__getitem__)
        actual = reopen(run, game, container, package)
        # CUE4Parse calls bit 0x100 NoExport. UE 5.8 calls it CLASS_Partial.
        # A new editor Blueprint derived from another BP does not inherit it.
        cls, = (x for x in expected if x["Type"] == "BlueprintGeneratedClass")
        other, = (x for x in actual if x["Type"] == "BlueprintGeneratedClass")
        if "Super" in cls and "CLASS_NoExport" not in other["ClassFlags"]:
            cls["ClassFlags"] = cls["ClassFlags"].replace("CLASS_NoExport | ", "")
        if expected != actual:
            write(work / (package.rsplit("/", 1)[1] + "-expected.json"), expected)
            raise ValueError(f"Reconstructed Blueprint differs from the declared changes: {package}")


def _asset_file(project, package):
    virtual_path(package)
    path = project.parent / "Content" / (package[6:] + ".uasset")
    _check_path(project.parent, path)
    return path


def _state(project):
    marker = project.parent / "BlueprintSources.json"
    _check_path(project.parent, marker)
    if not marker.exists():
        return {}
    state = read(marker)
    if (not isinstance(state, dict) or state.get("schema") != 1
            or not isinstance(state.get("steamBuildId"), str) or not state["steamBuildId"].isdecimal()
            or not isinstance(state.get("assets"), list) or not state["assets"]
            or not isinstance(state.get("stubs"), list)):
        raise ValueError(f"Invalid Blueprint provenance: {marker}")
    packages = state["assets"] + state["stubs"]
    if (not all(isinstance(p, str) for p in packages)
            or len({p.casefold() for p in packages}) != len(packages)):
        raise ValueError(f"Invalid Blueprint ownership: {marker}")
    for package in packages:
        virtual_path(package)
    return state


def pending(project, game, edits):
    state = _state(project)
    if state and set(state["assets"]) != set(edits):
        raise ValueError("Project Blueprint ownership differs from the import declarations")
    if not state or state["steamBuildId"] != game.steam_build_id:
        return True
    return any(not _asset_file(project, p).is_file() for p in state["assets"] + state["stubs"])


def verify_roles(project, packages):
    state = _state(project)
    missing = set(state["assets"]) - set(packages)
    included = set(state["stubs"]) & set(packages)
    if missing or included:
        raise ValueError(f"Unexpected Blueprint roles: missing {sorted(missing)}, included stubs {sorted(included)}")
    return dict(importedBlueprints=state["assets"])


def _accept(project, generated, state, before, work, *, current):
    marker = project.parent / "BlueprintSources.json"
    updates = {}
    for package in state["assets"] + state["stubs"]:
        target = _asset_file(project, package)
        if current and before.get(target) is not None:
            continue
        updates[target] = _asset_file(generated, package).read_bytes()
        if not updates[target]:
            raise ValueError(f"Empty imported asset: {package}")
    if not current:
        write(work / marker.name, state)
        updates[marker] = (work / marker.name).read_bytes()

    # Replace only owned inputs. Keep the previous version until the last file
    # (the build marker) is in place, including on a failed partial update.
    def replace(path, data):
        _check_path(project.parent, path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name("." + path.name + "." + uuid4().hex)
        try:
            temp.write_bytes(data)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)

    accepted = []
    try:
        for path, data in updates.items():
            _check_path(project.parent, path)
            previous = path.read_bytes() if path.exists() else None
            if previous != before.get(path):
                raise RuntimeError(f"Concurrent project edit or unmanaged asset: {path}")
            if previous is not None:
                backup = work / "previous" / path.relative_to(project.parent)
                backup.parent.mkdir(parents=True, exist_ok=True)
                backup.write_bytes(previous)
            replace(path, data)
            accepted.append(path)
    except BaseException:
        for path in reversed(accepted):
            if path.read_bytes() != updates[path]:
                raise RuntimeError(f"Concurrent edit during rollback: {path}. See {work}")
            if before.get(path) is None:
                path.unlink()
            else:
                replace(path, before[path])
        raise
    return [p.relative_to(project.parent).as_posix() for p in accepted]


def refresh(mod, edits, options):
    from tools.unreal_coordination import engine_slot
    from tools.UnrealEditorSupport.project_support import prepare_project, prepare_provider
    from .game import Game
    from .paths import ToolPaths
    from .project import copy_project

    if not edits or mod.project_file is None:
        raise ValueError("Declare stock Blueprints in a maintained project first")
    if sys.platform != "win32":
        raise RuntimeError("Blueprint import currently requires the Windows editor support and bounded tool runner")
    paths = ToolPaths.load()
    project = mod.project_file
    game = Game.open(paths, game_root=options.game_root)
    if not pending(project, game, edits):
        return []
    engine = paths.require("engine_root", override=options.engine_root)
    with engine_slot(f"Refresh {mod.name} Blueprints"):
        game = Game.open(paths, game_root=options.game_root)
        game.check_version(mod.mod, ignore_pinned_game_version=options.ignore_pinned_game_version)
        if not pending(project, game, edits):
            return []
        state = _state(project)
        owned = set(state.get("assets", []) + state.get("stubs", []))
        marker = project.parent / "BlueprintSources.json"
        current = state.get("steamBuildId") == game.steam_build_id
        before = {marker: marker.read_bytes() if state else None}
        for package in owned:
            path = _asset_file(project, package)
            before[path] = path.read_bytes() if path.exists() else None

        work = REPO / "Tmp" / mod.name / ("refresh-" + uuid4().hex[:12])
        _check_path(REPO, work)
        work.mkdir(parents=True)
        try:
            plan, assets = plan_import(game, work, edits)
            packages = set(plan["blueprints"]) | set(plan["dependencies"])
            if owned - packages or (current and packages != owned):
                raise ValueError("Stock dependency set changed. Review the maintained project before refresh")
            generated = copy_project(mod.mod, work / "Project", project_file=project, empty_content=True)
            prepare_project(generated, engine, work / "support")
            prepare_provider(generated, engine, work / "import-support",
                             REPO / "tools/UnrealStockBlueprint/UnrealStockBlueprint.uplugin")
            reconstruct(generated, engine, work, plan, assets)
            _verify_import(mod, game, generated, engine, work, edits, assets)
            if Game.open(paths, game_root=options.game_root).steam_build_id != game.steam_build_id:
                raise RuntimeError("Game changed during Blueprint import")
            new_state = dict(schema=1, steamBuildId=game.steam_build_id, engine="UE5_8",
                             method="Data-only Blueprint import via Unreal reflection",
                             assets=sorted(edits), stubs=sorted(packages - set(edits)))
            changed = _accept(project, generated, new_state, before, work, current=current)
        except BaseException as error:
            error.add_note(f"Blueprint refresh failed: {work}")
            raise
        _check_tree(work)
        for entry in work.iterdir():
            if entry.name != "previous":
                if entry.is_dir():
                    shutil.rmtree(entry)
                else:
                    entry.unlink()
        if not (work / "previous").exists():
            work.rmdir()
    return changed
