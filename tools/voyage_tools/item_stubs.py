"""Generate the editor declarations needed to deserialize stock Voyage items."""

from dataclasses import dataclass, field
import json
from pathlib import Path

from .assets import virtual_path
from .native_defaults import ITEM_FIELDS, for_classes
from .native_stubs import _Declarations, _Header


class _ItemHeader(_Header):
    engine_classes = dict(_Header.engine_classes, PrimaryDataAsset="Engine/DataAsset.h")
    engine_structs = _Header.engine_structs | {"PrimaryAssetType", "Rotator"}

    def cpp(self, t, key, *, nested=False):
        if not nested:
            owner, field = key.split(".")
            prop = self.mappings.types[owner].properties[field]
            if t.kind == "Object" and prop.flags is None:
                raise ValueError(f"Missing ownership flags for {key}. Refresh the game mappings.")
            if prop.instanced:
                return self.object_reference("Object", self.instanced_target(key, prop))
        return super().cpp(t, key, nested=nested)

    def enum(self, name):
        if name in {"ECollisionChannel", "ECollisionResponse"}:
            return f"TEnumAsByte<{name}>"
        return super().enum(name)

    def class_macro(self, name, meta):
        tags = ["BlueprintType", "Blueprintable"]
        if self.inline_class(name):
            tags.append("EditInlineNew")
        if (self.mappings.types[name].flags or 0) & 1:
            tags.append("Abstract")
        return f"UCLASS({', '.join(tags)})"

    def field(self, owner, name, ctype, suffix):
        flags = ", Instanced" if self.mappings.types[owner].properties[name].instanced else ""
        return f'    UPROPERTY(EditAnywhere, Category="Mirror"{flags}) {ctype} {name}{suffix}{{}};'


def _render(mappings, classes, targets, defaults=None):
    """The project can reference item parts, materials and categories through stubs."""
    header = _ItemHeader(mappings, _Declarations(), targets=targets)
    roots = set(classes) | {"VoyageItemPart", "VoyageItemMaterial", "VoyageItemCategoryAsset"}
    body = header.render_inline("VoyageItemMirrors", sorted(roots), defaults=defaults)
    return body, set(header.blocks)


def _template_defaults(reader, exports, defaults, templates):
    """An owned instance is serialized against its actual Blueprint template."""
    for obj in exports:
        if not obj.get("Class", "").startswith("BlueprintGeneratedClass'"):
            continue
        ref = obj.get("Template")
        if not ref:
            raise ValueError(f"Missing item template for {obj['Name']}")
        package = ref["ObjectPath"].rsplit(".", 1)[0]
        cls = obj["Type"]
        if (not package.startswith("/Game/") or obj["Class"] != f"BlueprintGeneratedClass'{package}.{cls}'"
                or ref["ObjectName"] != f"{cls}'Default__{cls}'"):
            raise ValueError(f"Unsupported item template for {obj['Name']}: {ref}")
        if package in templates:
            continue
        stock = reader.load(package)
        parent = stock.parent
        if not parent.startswith("/Script/Voyage."):
            raise ValueError(f"Expected a direct native Voyage parent for {package}: {parent}")
        base = defaults.get(parent.split(".")[1])
        if not base:
            continue
        # If a new build removes an override the stub must return to the
        # native value, even if an older override is still saved locally.
        overrides = stock.defaults
        values = {key: overrides.get(key, value) for key, value in base.items()}
        if not all(type(v) is bool for v in values.values()):
            raise ValueError(f"Unsupported template defaults for {package}: {values}")
        templates[package] = dict(parent=parent, values=values)


def sync_templates(templates, *, author):
    """Run in the disposable editor. Reopen in a fresh cook to verify the saved defaults."""
    import unreal

    lib = unreal.EditorAssetLibrary
    for package, spec in templates.items():
        asset = lib.load_asset(package)
        if (not isinstance(asset, unreal.Blueprint) or lib.get_metadata_tag(asset, "BlueprintText.Role") != "stub"
                or asset.get_path_name().split(".")[0] != package):
            raise ValueError(f"Expected an existing Blueprint stub at {package}")
        cdo = unreal.get_default_object(asset.generated_class())
        parent = unreal.load_class(None, spec["parent"])
        if not parent or not isinstance(cdo, type(unreal.get_default_object(parent))):
            raise ValueError(f"Unexpected Blueprint parent for {package}: expected {spec['parent']}")
        changed = False
        for name, value in spec["values"].items():
            if cdo.get_editor_property(name) == value:
                continue
            if not author:
                raise ValueError(f"Incorrect saved template default: {package}.{name}")
            cdo.set_editor_property(name, value)
            changed = True
        if changed and not lib.save_loaded_asset(asset, only_if_is_dirty=False):
            raise RuntimeError(f"Cannot save item template {package}")


def provided_types(project, game):
    """Reserve the common closure of every imported item before emitting graph types."""
    if project is None or not (project.parent / ItemProfile.path).is_file():
        return set()
    from .editor_reflection import instanced_targets
    return _render(game.reflection, (), instanced_targets(game))[1]


@dataclass
class ItemProfile:
    previous: dict[Path, bytes | None]
    header: bytes
    types: set[str]
    templates: dict = field(default_factory=dict)

    path = Path("EditorSupport/Source/Voyage/VoyageItemMirrors.h")
    marker = "// Generated by voyage_tools.item_stubs. Do not edit.\n"

    @classmethod
    def pending(cls, project, game, packages, *, importing=False):
        if not packages:
            return None
        path = project.parent / cls.path
        if not (path.parent / "Voyage.Build.cs").is_file():
            return None
        old = path.read_bytes() if path.exists() else None
        # On first import, discover the class from stock. Before that, only a
        # module that includes the generated header needs it to start Unreal.
        # Unrelated DataAssets (e.g. input contexts) require no stock read
        # on an ordinary rebuild.
        if old is None and not importing and not any(
                b'"VoyageItemMirrors.h"' in source.read_bytes()
                for source in path.parent.rglob("*") if source.suffix in (".h", ".cpp")):
            return None
        defaults = for_classes(game, ITEM_FIELDS.keys()) if old is not None else None

        def stamp(values):
            return (cls.marker + f"// UE 5.8 USMAP, Steam build {game.steam_build_id}. "
                    f"Registered instance types.\n// Imports: {', '.join(sorted(packages))}\n"
                    "// Native defaults: " + json.dumps(values, sort_keys=True, separators=(",", ":")) + "\n")

        if old is not None:
            if not old.replace(b"\r\n", b"\n").startswith(cls.marker.encode()):
                raise ValueError(f"Refusing to replace handwritten item declarations: {path}")
            if old.replace(b"\r\n", b"\n").startswith(stamp(defaults).encode()):
                return None
        classes = set()
        templates = {}
        with game.open_assets() as reader:
            for package in sorted(packages):
                asset = reader.inspect(virtual_path(package))
                if asset.status != "ok" or asset.name != package:
                    raise ValueError(f"Cannot identify stock DataAsset class: {package}")
                roots = [o for o in asset.exports.values() if o["Name"] == package.rsplit("/", 1)[1]
                         and o.get("Package") == package]
                if len(roots) != 1:
                    raise ValueError(f"Expected a single stock DataAsset at {package}")
                root = roots[0]
                if any(base.name == "VoyageItem" for base in game.reflection.lineage(root["Type"])):
                    classes.add(root["Type"])
                    if defaults is None:
                        defaults = for_classes(game, ITEM_FIELDS.keys())
                    _template_defaults(reader, asset.exports.values(), defaults, templates)
        if not classes:
            if old is not None:
                raise ValueError("The imported DataAssets no longer use the generated item declarations")
            return None
        from .editor_reflection import instanced_targets
        body, types = _render(game.reflection, classes, instanced_targets(game), defaults)
        return cls({cls.path: old}, (stamp(defaults) + body).encode(), types, templates)

    def stage(self, project):
        path = project.parent / self.path
        if (path.read_bytes() if path.exists() else None) != self.previous[self.path]:
            raise RuntimeError(f"Item declarations changed during project copy: {self.path}")
        path.write_bytes(self.header)
