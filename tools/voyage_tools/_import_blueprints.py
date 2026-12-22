"""Inspect and cook project inputs or import data-only Blueprints in a disposable project."""

import json
from math import isclose
from pathlib import Path
import sys

import unreal


root = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
plan = json.loads((root / "import.json").read_text(encoding="utf-8"))
lib = unreal.EditorAssetLibrary
IMPORT_EDITS = "BlueprintText.ImportEdits"
if plan["step"] not in ("catalog", "cook"):
    bridge = unreal.StockBlueprintLibrary
tools = unreal.AssetToolsHelpers.get_asset_tools()


def create(package, cls, factory):
    folder, name = package.rsplit("/", 1)
    asset = tools.create_asset(name, folder, cls, factory)
    if not asset:
        raise RuntimeError(f"Could not create {package}")
    return asset


def catalog():
    rows = {}
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    registry.wait_for_completion()
    for package in plan["packages"]:
        # EditorAssetLibrary excludes worlds. Loading the object directly also
        # checks that the map's root export has the requested package identity.
        if package in plan.get("cookedParents", ()):
            cls = unreal.load_class(None, package + "." + package.rsplit("/", 1)[1] + "_C")
            if not cls or not unreal.get_default_object(cls):
                raise ValueError(f"Cannot load cooked parent {package}")
            rows[package] = dict(role="cookedParent", blueprint=False, dataAsset=False)
            continue
        if (root / "Content" / (package[6:] + ".umap")).is_file():
            asset = unreal.load_object(None, package + "." + package.rsplit("/", 1)[1])
            if not isinstance(asset, unreal.World):
                raise ValueError(f"Expected world in {package}")
        else:
            # A relocated parent can retain its stock object name. Loading
            # Package.Package would silently assume the two names match.
            entries = registry.get_assets_by_package_name(package)
            asset = entries[0].get_asset() if len(entries) == 1 else lib.load_asset(package)
        if not asset or asset.get_path_name().split(".")[0] != package:
            raise ValueError(f"Cannot load project package {package}")
        rows[package] = dict(
            role=lib.get_metadata_tag(asset, "BlueprintText.Role") or "unclassified",
            build=lib.get_metadata_tag(asset, "VoyageTools.SteamBuildId"),
            generator=lib.get_metadata_tag(asset, "VoyageTools.Generator"),
            dependencies=lib.get_metadata_tag(asset, "VoyageTools.SourceDependencies"),
            blueprint=isinstance(asset, unreal.Blueprint), dataAsset=isinstance(asset, unreal.DataAsset))
        rows[package]["class"] = asset.get_class().get_path_name()
        if plan.get("compileBlueprints") and rows[package]["blueprint"]:
            unreal.BlueprintEditorLibrary.compile_blueprint(asset)
            status = asset.get_editor_property("status")
            if status != unreal.BlueprintStatus.BS_UP_TO_DATE:
                raise RuntimeError(f"Failed clean Blueprint compilation for {package}: {status}")
            rows[package]["compiled"] = True
        if ((plan["step"] == "catalog" and rows[package]["blueprint"])
                or package in plan.get("dataAssets", ())):
            rows[package]["importEdits"] = lib.get_metadata_tag(asset, IMPORT_EDITS)
    (root / "catalog.json").write_text(json.dumps(rows), encoding="utf-8")
    return rows


def check_mesh(package, source):
    from tools.voyage_tools.mesh_import import nanite_settings

    mesh = lib.load_asset(package)
    editor = unreal.get_default_object(unreal.StaticMeshEditorSubsystem)
    nanite = editor.get_nanite_settings(mesh)
    for key, expected in nanite_settings(source).items():
        actual = nanite.get_editor_property(key)
        if isinstance(expected, float) and isclose(actual, expected, rel_tol=1e-6):
            continue
        if actual != expected:
            raise ValueError(f"{package} reopened with {key}={actual}, expected {expected}")
    materials = {str(s.material_slot_name): s.material_interface.get_path_name().split(".")[0]
                 for s in mesh.static_materials}
    if materials != source["materials"]:
        raise ValueError(f"Unexpected material bindings after reopening {package}")
    body = mesh.get_editor_property("body_setup")
    boxes = body.get_editor_property("agg_geom").get_editor_property("box_elems")
    if len(boxes) != len(source["boxes"]) or any(not mesh.find_socket(s) for s in source["sockets"]):
        raise ValueError(f"Missing socket or unexpected collision after reopening {package}")
    if source["placement_floor"] is not None:
        bounds = mesh.get_bounds()
        if abs(bounds.origin.z - bounds.box_extent.z - source["placement_floor"]) > 0.01:
            raise ValueError(f"Unexpected placement bounds after reopening {package}")


def record_material_users(rows, generator):
    owned = [p for p, row in rows.items() if row["generator"] == generator]
    if not owned:
        return
    # Query the complete original project, before removing the old meshes.
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    registry.scan_paths_synchronous(["/Game"], force_rescan=True)
    registry.wait_for_completion()
    for path in owned:
        rows[path]["referencers"] = list(lib.find_package_referencers_for_asset(path, False))
    (root / "catalog.json").write_text(json.dumps(rows), encoding="utf-8")


def cook():
    # Use the same selection and freshness checks as the host Python process.
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from tools.voyage_tools.blueprint_import import pending, source_dependencies
    from tools.voyage_tools.mesh_import import MATERIAL_GENERATOR, pending_meshes
    from tools.voyage_tools.data_import import pending_data_assets
    from tools.voyage_tools.item_stubs import sync_templates
    from tools.voyage_tools.project_mod import project_packages

    sync_templates(plan.get("itemTemplates", {}), author=False)
    rows = catalog()
    if plan["imports"] and pending(rows, plan["steamBuildId"], plan["imports"]):
        return  # The host must refresh Blueprint sources before taking a new copy.
    try:
        needed = pending_meshes(rows, plan["steamBuildId"], plan["meshes"], plan["adopt"])
        data = pending_data_assets(rows, plan["steamBuildId"], plan["dataAssets"], plan["adopt"])
    except ValueError:
        # Let the host report the exact ownership error from this catalog.
        return
    if needed or data or plan.get("refreshTemplates"):
        if needed:
            record_material_users(rows, MATERIAL_GENERATOR)
        return
    for package, history in plan["dataHistory"].items():
        if rows[package]["importEdits"] != history:
            raise ValueError(f"Unexpected import metadata after reopening {package}")
    for package, kind in plan["materialStubs"].items():
        row = rows[package]
        if (row["generator"] != MATERIAL_GENERATOR or row["role"] != "stub"
                or row["class"] != "/Script/Engine." + kind):
            raise ValueError(f"Invalid generated material stub: {package}")
    for package, source in plan["generated"].items():
        if source_dependencies(rows[package], package) != set(source["materials"].values()):
            raise ValueError(f"Unexpected material metadata after reopening {package}")
        check_mesh(package, source)
    packages = project_packages(root / "Content", rows, allow_empty=plan.get("allowEmpty", False))
    table_plan = root / "localize.json"
    if table_plan.is_file():
        from tools.voyage_tools.localization import fill_table
        fill_table(json.loads(table_plan.read_bytes()), packages)
    for package, parent in plan.get("preserveInstances", {}).items():
        if package not in packages or not rows[package]["blueprint"]:
            raise ValueError(f"Expected an authored Blueprint child at {package}")
        asset = lib.load_asset(package)
        original = unreal.load_class(None, parent + "." + parent.rsplit("/", 1)[1] + "_C")
        # Compilation replaces the generated class. Add its inherited templates
        # afterwards, in this working copy only, immediately before cook.
        unreal.BlueprintEditorLibrary.compile_blueprint(asset)
        if not unreal.VoyageCookLibrary.preserve_instance_templates(asset.generated_class(), original):
            raise ValueError(f"Cannot preserve existing instances of {package}")
    if packages and unreal.VoyageCookLibrary.cook_packages(packages) != 0:
        raise RuntimeError("Cooking the project packages failed")


def save(asset, stub, sources=None, import_edits=""):
    lib.set_metadata_tag(asset, "VoyageTools.SteamBuildId", plan["steamBuildId"])
    if sources is not None:
        lib.set_metadata_tag(asset, "VoyageTools.SourceDependencies", json.dumps(sources))
    if import_edits:
        lib.set_metadata_tag(asset, IMPORT_EDITS, import_edits)
    if stub:
        lib.set_metadata_tag(asset, "BlueprintText.Role", "stub")
    if not lib.save_loaded_asset(asset, False):
        raise RuntimeError(f"Could not save {asset.get_path_name()}")


def dependencies():
    for package, item in plan["dependencies"].items():
        kind = item["type"]
        if kind == "StaticMesh":
            asset = lib.duplicate_asset("/Engine/BasicShapes/Cube", package)
        elif kind == "MaterialInstanceConstant":
            asset = create(package, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
        elif kind == "MetaSoundSource":
            asset = create(package, unreal.MetaSoundSource, unreal.MetaSoundSourceFactory())
        elif kind == "StringTable":
            asset = create(package, unreal.StringTable, unreal.StringTableFactory())
            for key in item["keys"]:
                bridge.add_table_key(asset, key)
        else:
            cls = unreal.load_class(None, "/Script/Voyage." + kind)
            factory = unreal.DataAssetFactory()
            factory.set_editor_property("data_asset_class", cls)
            asset = create(package, cls, factory)
        save(asset, True)


def read_stock():
    # CUE4Parse identifies serialized fields. UE transfers structs in binary
    # and preserves FText identities and soft paths in its native text format.
    for package, bp in plan["blueprints"].items():
        cls = unreal.load_class(None, package + "." + package.rsplit("/", 1)[1] + "_C")
        cdo = unreal.get_default_object(cls)
        for name, entry in bp["objects"].items():
            if entry["kind"] == "default":
                obj = cdo
            else:
                outer = cls if entry["kind"] == "template" else cdo
                obj = unreal.find_object(outer, name)
            if not obj or obj.get_class().get_name() != entry["type"]:
                raise ValueError(f"Unexpected export {package}.{name}")
            entry["values"] = {key: bridge.read_field(obj, key) for key in entry["fields"]}
    (root / "values.json").write_text(json.dumps(plan), encoding="utf-8")


def restore(obj, entry):
    for field, text in entry["values"].items():
        if field == "StaticMesh" and isinstance(obj, unreal.StaticMeshComponent):
            mesh = lib.load_asset(text.split("'")[1])
            if not mesh:
                raise ValueError(f"Missing static mesh {text}")
            obj.set_static_mesh(mesh)
            continue
        if not bridge.write_field(obj, field, text):
            raise ValueError(f"Cannot restore {obj.get_path_name()}.{field} = {text}")
    for field, value in entry["changes"].items():
        obj.set_editor_property(field, value)


def author():
    for package, bp in plan["blueprints"].items():
        factory = unreal.BlueprintFactory()
        factory.set_editor_property("parent_class", unreal.load_class(None, bp["parent"]))
        asset = create(package, unreal.Blueprint, factory)
        for node in bp["nodes"]:
            component = bridge.add_template(asset, unreal.load_class(None, node["component"]),
                                            node["name"], node["guid"], node["node"])
            if not component:
                raise ValueError(f"Cannot create component {node}")
            restore(component, bp["objects"][node["template"]])
        if bp["handler"] and not bridge.create_handler(asset):
            raise ValueError(f"Cannot create the inherited component handler for {package}")
        unreal.BlueprintEditorLibrary.compile_blueprint(asset)
        cdo = unreal.get_default_object(asset.generated_class())
        for name, entry in bp["objects"].items():
            if entry["kind"] == "default":
                restore(cdo, entry)
            elif entry["kind"] == "native":
                restore(unreal.find_object(cdo, name), entry)
        save(asset, bp["stub"], bp["sources"], bp["importEdits"])


{"catalog": catalog, "cook": cook, "dependencies": dependencies, "read": read_stock, "author": author}[plan["step"]]()
(root / "completed.txt").write_text(plan["step"], encoding="utf-8")
