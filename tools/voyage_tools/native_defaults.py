"""Native class defaults needed for editor delta serialization."""

import math

from .assets import mappings
from .native import read


# Item mirrors and projected declarations use the same native source.
ITEM_FIELDS = {
    "VoyageItem": ("bIsRecyclable",),
    "VoyageCraftingLocationValidator": ("AllowWithWater",),
    "VoyageCraftingLocationGenerator": ("bSupportsPlacementWithoutAim", "bStandOnBottom"),
}


# Only property paths belong here. Values and enum ordinals change with the game.
FIELDS = {
    **ITEM_FIELDS,
    "ModuleSocketComponent": (
        "bAutoInitialize", "bAddModuleRequirement", "Port.Type", "Port.ResourceType",
        "Port.Bandwidth.Input", "Port.Bandwidth.Output",
    ),
    "VoyageBaseInventoryComponent": ("bAllowFiltering", "bAllowNearbyQueries", "bAutoCloseHudWhenEmpty"),
    "VoyageInventoryWeightLimitedComponent": ("bAllowBeyondWeightLimit",),
    "VoyagePhysicalSnapSocketComponent": ("bEnabled",),
    "VoyageMinimapWidget": ("DefaultZoom", "PathLineColor", "PathLineThickness",
                            "ForwardLineColor", "ForwardLineThickness"),
}


def resolve(schema, owner, path, *, projected=False, layouts=None):
    """Follow a path through embedded structs, never through object references."""
    current, offset = owner, 0
    parts = path.split(".")
    for index, name in enumerate(parts):
        fields = schema.types[current].properties
        if projected and name not in fields:
            return None, None
        if name not in fields or fields[name].array_size != 1:
            raise ValueError(f"Missing or non-scalar field in {owner}.{path}")
        t = fields[name].type
        if index and layouts is not None:
            offset += layouts[current][2][name]
        if index + 1 < len(parts):
            if t.kind != "Struct":
                raise ValueError(f"Expected a struct in {owner}.{path}")
            current = t.name
    return t, offset


def is_color(t):
    return t.kind == "Struct" and t.name == "LinearColor"


def _finite(value):
    return type(value) is float and math.isfinite(value)


def validate(values, schema, owners=None):
    if owners is None:
        owners = FIELDS.keys()
    if not isinstance(values, dict) or not owners <= values.keys():
        raise ValueError("Missing native defaults. Obtain the reviewed manifest or run "
                         "python -B tools/new_voyage_mappings.py --native-defaults-only "
                         "and register the offline candidate.")
    for owner in owners:
        row = values[owner]
        if owner not in schema.classes or not isinstance(row, dict) or row.keys() != set(FIELDS[owner]):
            raise ValueError(f"Incomplete native defaults for {owner}")
        for path, value in row.items():
            t, _ = resolve(schema, owner, path)
            if t.kind == "Bool" and type(value) is bool:
                continue
            if t.kind == "Float" and _finite(value):
                continue
            if is_color(t):
                color = schema.types[t.name]
                if (color.package != "/Script/CoreUObject" or
                        [(p.name, p.type.kind, p.array_size) for p in color.properties] !=
                        [(name, "Float", 1) for name in "RGBA"]):
                    raise ValueError(f"Unexpected FLinearColor schema for {owner}.{path}")
                if isinstance(value, list) and len(value) == 4 and all(map(_finite, value)):
                    continue
            if (t.kind == "Enum" and len(t.arguments) == 1 and t.arguments[0].kind == "Byte"
                    and value in schema.enums[t.name].values()):
                continue
            raise ValueError(f"Invalid native default for {owner}.{path}: {value!r} ({t})")
    return {name: {path: values[name][path] for path in FIELDS[name]} for name in sorted(owners)}


def for_classes(game, owners):
    if not owners:
        return {}
    path = mappings(game.steam_build_id).with_name("mapping-manifest.json")
    manifest = read(path)
    if manifest["steamBuildId"] != game.steam_build_id:
        raise ValueError("Native defaults and installed Steam build differ")
    return validate(manifest.get("nativeDefaults"), game.reflection, owners)


def for_profile(game, profile):
    # Accessing an existing instance from a graph does not author a template.
    owners = set(profile.get("serialized", ())) & FIELDS.keys()
    stored = {key.split(".")[0] for key in profile.get("stored", ())}
    for owner in stored & FIELDS.keys():
        if any(owner + "." + path.split(".")[0] in profile["members"] for path in FIELDS[owner]):
            owners.add(owner)
    return for_classes(game, owners)
