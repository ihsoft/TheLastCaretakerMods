"""Seed editable data-only Actor Blueprints from the installed game's cooked exports."""

from contextlib import contextmanager
from dataclasses import dataclass
import json
from pathlib import Path
import shutil
from uuid import UUID, uuid4

from tools.UnrealEditorSupport.host import current_host

from .assets import extract_package, virtual_path
from .build import _check_path, _check_tree
from .native import read, run_tool, write
from .paths import REPO


def _references(value, dependencies, sources):
    if isinstance(value, list):
        for item in value:
            _references(item, dependencies, sources)
    if not isinstance(value, dict):
        return
    if "TableId" in value:
        package = value["TableId"].split(".")[0]
        sources.add(package)
        item = dependencies.setdefault(package, dict(type="StringTable", keys=[]))
        if value["Key"] not in item["keys"]:
            item["keys"].append(value["Key"])
    elif "ObjectName" in value and value.get("ObjectPath", "").startswith("/Game/"):
        package = value["ObjectPath"].split(".")[0]
        kind, _, name = value["ObjectName"].partition("'")
        if name == package.rsplit("/", 1)[1] + "'":
            sources.add(package)
            dependencies[package] = dict(type=kind)
    for child in value.values():
        _references(child, dependencies, sources)


def _class_path(ref):
    return ref["ObjectPath"].split(".")[0] + "." + ref["ObjectName"].split("'")[1]


def _import_edits(changes, objects, nodes):
    """Record effective stock values and the recipe's replacements at import time."""
    edits = []
    for change in changes:
        kind = objects[change.owner]["kind"]
        if kind == "default":
            owner = dict(kind="classDefaults")
        elif kind == "native":
            owner = dict(kind="native", name=change.owner)
        elif kind == "template":
            node, = (n for n in nodes if n["template"] == change.owner)
            guid = UUID(node["guid"])
            if not guid.int or any(UUID(n["guid"]) == guid for n in nodes if n is not node):
                raise ValueError(f"Missing or ambiguous component GUID for {change.owner}")
            owner = dict(kind="component", name=node["name"], guid=guid.hex.upper())
        else:
            raise ValueError(f"Unsupported import edit owner: {change.owner}")
        edit = dict(owner=owner, property=change.name, before=change.before, after=change.after)
        if change.parent:
            edit["inheritedFrom"] = change.parent[0]
        edits.append(edit)
    if not edits:
        return ""
    return json.dumps(dict(schema=1, edits=edits), allow_nan=False, separators=(",", ":"))


def _component_guid(fields):
    # USMAP and tagged packages can spell the same FName differently.
    values = [fields[k] for k in ("VariableGUID", "VariableGuid") if k in fields]
    if len(values) != 1 or not values[0]:
        raise ValueError(f"Missing or ambiguous component GUID for {fields.get('InternalVariableName')}")
    return values[0]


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
            nodes.append(dict(name=fields["InternalVariableName"], guid=_component_guid(fields), node=name,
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
                importEdits=_import_edits(changes, objects, nodes),
                handler="InheritableComponentHandler" in cls["Properties"])


def plan_import(game, work, edits):
    with game.open_assets() as reader:
        def extract(package, index):
            return extract_package(reader, work / f"stock-{index}", package)

        return plan_blueprints(game, edits, extract)


def plan_blueprints(game, edits, load):
    """Resolve stock parents once for either reconstruction or native declarations."""
    assets = {}
    plan = dict(steamBuildId=game.steam_build_id, blueprints={}, dependencies={})

    def collect(package):
        if package in assets:
            return assets[package]
        asset = load(package, len(assets))
        assets[package] = asset
        edit = edits.get(package)
        changes = edit._resolved(asset, collect)[2] if edit else []
        bp = _blueprint(asset, changes, edit is None)
        sources = set()
        if bp["parent"].startswith("/Game/"):
            parent = bp["parent"].split(".")[0]
            collect(parent)
            sources.add(parent)
        _references(asset.objects, plan["dependencies"], sources)
        bp["sources"] = sorted(sources)
        plan["blueprints"][package] = bp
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
    run_tool(work / step, current_host().editor(engine), project,
             "-run=pythonscript", f"-script={script}", f"-abslog={work / (step + '.log')}",
             "-unattended", "-nullrhi", "-nop4", "-nosplash", "-nocrashreports", "-ddc=NoZenLocalFallback",
             timeout=180)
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
    from .container import pack
    from .project import cook_metadata
    from .project_mod import cook_assets

    run = BuildRun(mod.mod, "import", work / "check")
    run.stage.mkdir(parents=True)
    cook_assets(run, project, engine, list(edits))
    _, container = pack(run, game, list(edits), engine=engine, metadata=cook_metadata(project))
    with game.open_assets(container) as reader:
        _compare_import(reader, edits, assets, work)


def _import_view(objects):
    """Compare the same reflected fields from mapped stock and tagged editor packages."""
    from copy import deepcopy

    result = deepcopy(objects)
    for obj in result:
        props = obj.get("Properties", {})
        if obj["Type"] == "SCS_Node":
            props["VariableGUID"] = _component_guid(props)
            props.pop("VariableGuid", None)
        responses = props.get("BodyInstance", {}).get("CollisionResponses", {})
        for entry in responses.get("ResponseArray", []):
            response = entry.get("Response")
            if isinstance(response, str) and response.startswith("ECollisionResponse::ECR_"):
                entry["Response"] = response.removeprefix("ECollisionResponse::")
    return result


def _compare_import(reader, edits, assets, work):
    for package, edit in edits.items():
        _, expected = edit.resolve(assets[package], load_parent=assets.__getitem__)
        actual = reader.load(package).objects
        # CUE4Parse calls bit 0x100 NoExport. UE 5.8 calls it CLASS_Partial.
        # A new editor Blueprint derived from another BP does not inherit it.
        cls, = (x for x in expected if x["Type"] == "BlueprintGeneratedClass")
        other, = (x for x in actual if x["Type"] == "BlueprintGeneratedClass")
        if "Super" in cls and "CLASS_NoExport" not in other["ClassFlags"]:
            cls["ClassFlags"] = cls["ClassFlags"].replace("CLASS_NoExport | ", "")
        if _import_view(expected) != _import_view(actual):
            write(work / (package.rsplit("/", 1)[1] + "-expected.json"), expected)
            raise ValueError(f"Reconstructed Blueprint differs from the declared changes: {package}")


def _asset_file(project, package):
    virtual_path(package)
    path = project.parent / "Content" / (package[6:] + ".uasset")
    _check_path(project.parent, path)
    return path


def source_packages(project):
    content = project.parent / "Content"
    return sorted("/Game/" + path.relative_to(content).with_suffix("").as_posix()
                  for path in content.rglob("*") if path.suffix in (".uasset", ".umap"))


def catalog(project, engine, work, *, prepared=False):
    """Read editor tags from the disposable project, including imported stubs."""
    from tools.UnrealEditorSupport.project_support import prepare_project

    packages = source_packages(project)
    if not packages:
        return {}
    if not prepared:
        prepare_project(project, engine, work / "catalog-support")
    editor_step(project, engine, work, dict(packages=packages), "catalog")
    return read(project.parent / "catalog.json")


def source_dependencies(row, package):
    try:
        sources = json.loads(row.get("dependencies") or "null")
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid VoyageTools.SourceDependencies on {package}") from error
    if not isinstance(sources, list) or not all(isinstance(p, str) for p in sources):
        raise ValueError(f"Invalid VoyageTools.SourceDependencies on {package}")
    for source in sources:
        virtual_path(source)
    return set(sources)


def pending(rows, steam_build_id, edits):
    """Only the importer owns stamped inputs. Never claim an existing unmarked file."""
    required = set(edits)
    outdated = set()
    for package, row in rows.items():
        build = row["build"]
        if not build or row.get("generator"):
            continue
        virtual_path(package)
        if not build.isdecimal():
            raise ValueError(f"Invalid VoyageTools.SteamBuildId on {package}")
        expected = "unclassified" if package in edits else "stub"
        if row["role"] != expected or (package in edits and not row["blueprint"]):
            raise ValueError(f"Unexpected imported asset role or changed ownership: {package}")
        if row["blueprint"]:
            # Stock soft references include game-only assets. Only track dependencies
            # actually created by the importer, including string tables.
            required.update(source_dependencies(row, package))
        if build != steam_build_id:
            outdated.add(package)
    for package in required & rows.keys():
        if rows[package].get("generator"):
            raise ValueError(f"Another generator owns a Blueprint input: {package}")
        if not rows[package]["build"]:
            raise ValueError(f"Unmanaged asset lacks VoyageTools.SteamBuildId: {package}")
    return outdated | (required - rows.keys())


@dataclass(frozen=True)
class _NativeRefresh:
    """A generated Voyage module is owned as a pair. Handwritten modules stay untouched."""

    stamp: str
    previous: dict[Path, bytes | None]

    _marker = "// Generated by voyage_tools.native_stubs. Do not edit.\n"
    _directory = Path("EditorSupport/Source/Voyage")
    _header = _directory / "VoyageStubs.h"
    _source = _directory / "Voyage.cpp"

    @classmethod
    def pending(cls, source, build, edits):
        folder = source.parent / cls._directory
        if not (folder / "Voyage.Build.cs").is_file():
            return None
        files = {}
        for relative in (cls._header, cls._source):
            path = source.parent / relative
            files[relative] = path.read_bytes() if path.exists() else None
        # Git may check out CRLF even when Unreal generated LF.
        text = {key: data.replace(b"\r\n", b"\n") for key, data in files.items() if data is not None}
        marked = {key for key, data in text.items() if data.startswith(cls._marker.encode())}
        if not marked and any(p.suffix.lower() in (".cpp", ".h") for p in folder.rglob("*")):
            return None
        if marked != text.keys():
            raise ValueError(f"Refusing to replace handwritten native source under {folder}")
        stamp = cls._marker + f"// Schema 1, Steam build {build}, imports {', '.join(sorted(edits))}\n"
        if len(text) == len(files) and all(data.startswith(stamp.encode()) for data in text.values()):
            return None
        return cls(stamp, files)

    def stage(self, source, game, plan, assets):
        from .native_stubs import NativeStubs

        stubs = NativeStubs.from_import(game.reflection, plan, assets)
        files = {self._header: stubs.header, self._source: stubs.source}
        for relative, body in files.items():
            (source.parent / relative).write_bytes((self.stamp + body).encode())


def _accept(project, generated, packages, before, work, native=None, *, remove=()):
    updates = {}
    if native:
        for relative, previous in native.previous.items():
            target = project.parent / relative
            before[target] = previous
            updates[target] = (generated.parent / relative).read_bytes()
    for package in sorted(packages):
        target = _asset_file(project, package)
        updates[target] = _asset_file(generated, package).read_bytes()
        if not updates[target]:
            raise ValueError(f"Empty imported asset: {package}")
    for package in sorted(remove):
        target = _asset_file(project, package)
        if target in updates or before.get(target) is None:
            raise ValueError(f"Cannot remove unverified or updated package: {package}")
        updates[target] = None

    return accept_files(project, updates, before, work)


def accept_files(project, updates, before, work):
    """Promote verified files together, preserving concurrent edits on rollback."""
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
            if previous == data:
                continue
            if previous is not None:
                backup = work / "previous" / path.relative_to(project.parent)
                backup.parent.mkdir(parents=True, exist_ok=True)
                backup.write_bytes(previous)
            if data is None:
                path.unlink()
            else:
                replace(path, data)
            accepted.append(path)
    except BaseException:
        for path in reversed(accepted):
            if (path.read_bytes() if path.exists() else None) != updates[path]:
                raise RuntimeError(f"Concurrent edit during rollback: {path}. See {work}")
            if before.get(path) is None:
                path.unlink()
            else:
                replace(path, before[path])
        raise
    return [p.relative_to(project.parent).as_posix() for p in accepted]


def refresh(mod, edits, options):
    from tools.unreal_coordination import engine_slot
    from .game import Game
    from .project import COOK_TARGET, copy_project

    if not edits or mod.project_file is None:
        raise ValueError("Declare stock Blueprints in a maintained project first")
    paths = options.load_paths(needs_engine=True)
    project = mod.project_file
    engine = paths.require("engine_root", override=options.engine_root)
    current_host().require_cook_target(engine, COOK_TARGET)
    with engine_slot(f"Refresh {mod.name} Blueprints"):
        game = Game.open(paths, game_root=options.game_root)
        game.check_version(mod.mod, ignore_pinned_game_version=options.ignore_pinned_game_version)
        with refresh_workspace(mod) as work:
            source = copy_project(mod.mod, work / "source/Project", project_file=project, game=game,
                                  empty_content=not (project.parent / "Content").exists())
            native = _NativeRefresh.pending(source, game.steam_build_id, edits)
            return refresh_inputs(mod, source, engine, game, edits, work, native=native)


@contextmanager
def refresh_workspace(mod):
    work = REPO / "Tmp" / mod.name / ("refresh-" + uuid4().hex[:12])
    _check_path(REPO, work)
    work.mkdir(parents=True)
    try:
        yield work
    except BaseException as error:
        error.add_note(f"Project refresh failed: {work}")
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


def refresh_inputs(mod, source, engine, game, edits, work, *, native=None, rows=None, headers=None):
    from tools.UnrealEditorSupport.project_support import prepare_project, prepare_provider
    from .game import Game
    from .paths import ToolPaths
    from .project import copy_project

    project = mod.project_file
    # A stale native module may not compile or load at all. Stage its replacement
    # before asking Unreal to inspect any maintained Blueprint.
    if native:
        plan, assets = plan_import(game, work, edits)
        native.stage(source, game, plan, assets)
    if rows is None:
        rows = catalog(source, engine, work / "source")
    needed = pending(rows, game.steam_build_id, edits)
    if not native:
        if not needed:
            return []
        plan, assets = plan_import(game, work, edits)
    packages = set(plan["blueprints"]) | set(plan["dependencies"])
    owned = {p for p, row in rows.items() if row["build"] and not row.get("generator")}
    if (needed | owned) - packages:
        raise ValueError("Stock dependency set changed. Review the maintained project before refresh")
    conflicts = (packages & rows.keys()) - owned
    if conflicts:
        raise ValueError(f"Unmanaged assets at import destinations: {sorted(conflicts)}")
    updates = needed | (packages - rows.keys())
    before = {_asset_file(project, p): _asset_file(source, p).read_bytes() for p in updates & owned}

    generated = copy_project(mod.mod, work / "Project", project_file=project, empty_content=True, game=game,
                             declarations=headers)
    if native:
        for relative in native.previous:
            shutil.copyfile(source.parent / relative, generated.parent / relative)
    prepare_project(generated, engine, work / "support")
    prepare_provider(generated, engine, work / "import-support",
                     REPO / "tools/UnrealStockBlueprint/UnrealStockBlueprint.uplugin")
    reconstruct(generated, engine, work, plan, assets)
    imported = catalog(generated, engine, work, prepared=True)
    if (imported.keys() != packages or pending(imported, game.steam_build_id, edits)
            or any(not row["build"] for row in imported.values())):
        raise ValueError("Incomplete source metadata on reconstructed editor assets")
    for package, bp in plan["blueprints"].items():
        if imported[package]["importEdits"] != bp["importEdits"]:
            raise ValueError(f"Unexpected BlueprintText.ImportEdits after saving {package}")
    _verify_import(mod, game, generated, engine, work, edits, assets)
    if Game.open(ToolPaths.load(), game_root=game.root).steam_build_id != game.steam_build_id:
        raise RuntimeError("Game changed during Blueprint import")
    return _accept(project, generated, updates, before, work, native)
