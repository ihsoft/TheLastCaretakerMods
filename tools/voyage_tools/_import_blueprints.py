"""Unreal Python worker for data-only stock Blueprints in a disposable project."""

import json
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
    for package in plan["packages"]:
        asset = lib.load_asset(package)
        if not asset or asset.get_path_name().split(".")[0] != package:
            raise ValueError(f"Cannot load project package {package}")
        rows[package] = dict(
            role=lib.get_metadata_tag(asset, "BlueprintText.Role") or "unclassified",
            build=lib.get_metadata_tag(asset, "VoyageTools.SteamBuildId"),
            dependencies=lib.get_metadata_tag(asset, "VoyageTools.SourceDependencies"),
            blueprint=isinstance(asset, unreal.Blueprint))
        if plan["step"] == "catalog" and rows[package]["blueprint"]:
            rows[package]["importEdits"] = lib.get_metadata_tag(asset, IMPORT_EDITS)
    (root / "catalog.json").write_text(json.dumps(rows), encoding="utf-8")
    return rows


def cook():
    # Use the same selection and freshness checks as the host Python process.
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from tools.voyage_tools.blueprint_import import pending
    from tools.voyage_tools.project_mod import project_packages

    rows = catalog()
    if pending(rows, plan["steamBuildId"], plan["imports"]):
        return  # The host must accept updated sources before taking a new copy.
    packages = project_packages(root / "Content", rows)
    if unreal.VoyageCookLibrary.cook_packages(packages) != 0:
        raise RuntimeError("Cooking imported Blueprints failed")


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
    # The Inspector selects serialized fields. UE transfers structs in binary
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
