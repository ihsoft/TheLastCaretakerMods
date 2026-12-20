"""Author generated inputs in one disposable editor session."""

import json
from pathlib import Path
import sys

import unreal

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.voyage_tools.mesh_import import nanite_settings
from tools.voyage_tools.item_stubs import sync_templates


root = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
plan = json.loads((root / "sources.json").read_text(encoding="utf-8"))
lib = unreal.EditorAssetLibrary
editor = unreal.get_default_object(unreal.StaticMeshEditorSubsystem)


def create_stub(package, kind):
    cls, factory = {
        "Material": (unreal.Material, unreal.MaterialFactoryNew),
        "MaterialInstanceConstant": (unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew),
    }[kind]
    folder, name = package.rsplit("/", 1)
    if lib.does_asset_exist(package):
        raise ValueError(f"Refusing to replace existing material: {package}")
    stub = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, cls, factory())
    if not stub:
        raise RuntimeError(f"Cannot create material stub: {package}")
    lib.set_metadata_tag(stub, "BlueprintText.Role", "stub")
    lib.set_metadata_tag(stub, "VoyageTools.Generator", plan["materialGenerator"])
    if not lib.save_loaded_asset(stub, only_if_is_dirty=False):
        raise RuntimeError(f"Cannot save material stub: {package}")


def import_mesh(package, source):
    name = package.rsplit("/", 1)[1]
    task = unreal.AssetImportTask()
    task.filename = source["glb"]
    task.destination_path = "/Game/VoyageMeshImport/" + name
    task.destination_name = name
    task.automated = True
    task.save = False
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    mesh, = [item for item in task.get_objects() if isinstance(item, unreal.StaticMesh)]
    if not lib.rename_loaded_asset(mesh, package):
        raise ValueError(f"Could not place imported mesh at {package}")

    slots = list(mesh.static_materials)
    bindings = source["materials"]
    if len(slots) != len(bindings) or {str(s.material_slot_name) for s in slots} != set(bindings):
        raise ValueError(f"Unexpected imported material slots: {[str(s.material_slot_name) for s in slots]}")
    for slot in slots:
        path = bindings[str(slot.material_slot_name)]
        material = lib.load_asset(path)
        if not isinstance(material, unreal.MaterialInterface) or material.get_path_name().split(".")[0] != path:
            raise ValueError(f"Missing project material: {path}")
        slot.material_interface = material
    mesh.static_materials = slots

    settings = editor.get_lod_build_settings(mesh, 0)
    for key, value in dict(generate_lightmap_u_vs=False, remove_degenerates=False,
                           recompute_normals=False, recompute_tangents=True).items():
        settings.set_editor_property(key, value)
    editor.set_lod_build_settings(mesh, 0, settings)
    nanite = editor.get_nanite_settings(mesh)
    for key, value in nanite_settings(source).items():
        nanite.set_editor_property(key, value)
    editor.set_nanite_settings(mesh, nanite)

    editor.remove_collisions(mesh)
    boxes = []
    for center, size in source["boxes"]:
        box = unreal.KBoxElem()
        box.set_editor_property("center", unreal.Vector(*center))
        for axis, dimension in zip("xyz", size, strict=True):
            if dimension <= 0:
                raise ValueError(f"Invalid collision box: {size}")
            box.set_editor_property(axis, dimension)
        boxes.append(box)
    geom = unreal.KAggregateGeom()
    geom.set_editor_property("box_elems", boxes)
    mesh.get_editor_property("body_setup").set_editor_property("agg_geom", geom)
    for socket_name, (location, rotation) in source["sockets"].items():
        socket = unreal.StaticMeshSocket(outer=mesh)
        socket.set_editor_property("socket_name", socket_name)
        socket.set_editor_property("relative_location", unreal.Vector(*location))
        socket.set_editor_property("relative_rotation", unreal.Rotator(*rotation))
        mesh.add_socket(socket)
    floor = source["placement_floor"]
    if floor is not None:
        # Finish asynchronous mesh compilation before measuring Nanite bounds.
        if not lib.save_loaded_asset(mesh, only_if_is_dirty=False):
            raise RuntimeError(f"Could not finish building {package}")
        bounds = mesh.get_bounds()
        bottom = bounds.origin.z - bounds.box_extent.z
        mesh.set_editor_property("negative_bounds_extension", unreal.Vector(0, 0, bottom - floor))
    lib.set_metadata_tag(mesh, "VoyageTools.Generator", plan["generator"])
    lib.set_metadata_tag(mesh, "VoyageTools.SourceDependencies", json.dumps(sorted(set(bindings.values()))))
    lib.set_metadata_tag(mesh, "VoyageTools.SteamBuildId", plan["build"])
    if not lib.save_loaded_asset(mesh, only_if_is_dirty=False):
        raise RuntimeError(f"Could not save {package}")


def import_data_asset(package, source):
    bridge = unreal.StockBlueprintLibrary
    stock = unreal.load_asset(source["stock"])
    if not isinstance(stock, unreal.DataAsset):
        raise ValueError(f"Expected a stock DataAsset at {source['stock']}")
    asset = bridge.copy_stock_data_asset(stock, package)
    if not asset:
        raise ValueError(f"Could not duplicate stock DataAsset at {package}")
    history = source["history"]
    if history:
        for edit in json.loads(history)["edits"]:
            name, value = edit["property"], edit["after"]
            if "mapKey" in edit:
                entries = asset.get_editor_property(name)
                enum_name = edit["mapKey"].split("::")[1]
                key, = (k for k in entries if k.name.replace("_", "").casefold() == enum_name.casefold())
                replacement = lib.load_asset(value)
                previous = entries[key]
                if (not previous or previous.get_path_name().split(".")[0] != edit["before"]
                        or not replacement or replacement.get_class() != previous.get_class()):
                    raise ValueError(f"Cannot redirect {package}.{name}[{key}]")
                entries[key] = replacement
                asset.set_editor_property(name, entries)
                continue
            if (bridge.read_field(asset, name) != edit["before"] or not bridge.write_field(asset, name, value)
                    or bridge.read_field(asset, name) != value):
                raise ValueError(f"Cannot replace {package}.{name}")
        lib.set_metadata_tag(asset, "BlueprintText.ImportEdits", history)
    lib.set_metadata_tag(asset, "VoyageTools.Generator", plan["dataGenerator"])
    lib.set_metadata_tag(asset, "VoyageTools.SteamBuildId", plan["build"])
    if not lib.save_loaded_asset(asset, False):
        raise RuntimeError(f"Cannot save {package}")


sync_templates(plan["itemTemplates"], author=True)
for path, kind in plan["stubs"].items():
    create_stub(path, kind)
for target, request in plan["assets"].items():
    import_mesh(target, request)
for target, request in plan["dataAssets"].items():
    import_data_asset(target, request)
(root / "sources-saved.txt").write_text("saved", encoding="utf-8")
