"""Unreal Python worker for data-only stock Blueprints in a disposable project."""

import json
from pathlib import Path

import unreal


root = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
plan = json.loads((root / "import.json").read_text(encoding="utf-8"))
lib = unreal.EditorAssetLibrary
bridge = unreal.StockBlueprintLibrary
tools = unreal.AssetToolsHelpers.get_asset_tools()


def create(package, cls, factory):
    folder, name = package.rsplit("/", 1)
    asset = tools.create_asset(name, folder, cls, factory)
    if not asset:
        raise RuntimeError(f"Could not create {package}")
    return asset


def save(asset, stub):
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
        save(asset, bp["stub"])


{"dependencies": dependencies, "read": read_stock, "author": author}[plan["step"]]()
(root / "completed.txt").write_text(plan["step"], encoding="utf-8")
