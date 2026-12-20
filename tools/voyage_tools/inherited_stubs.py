"""Editor declarations derived from cooked parents and their component templates."""

from dataclasses import replace
import re

from .blueprint_header import _BlueprintHeader, blueprint_writable
from .native_stubs import _Declarations, _Header, _identifier
from .reflection import Properties, Property, PropertyType, Schema


def _field_type(field):
    kind = field["Type"].removesuffix("Property")
    if kind in ("Array", "Set"):
        return PropertyType(kind, arguments=(_field_type(field["Inner"]),))
    if kind == "Map":
        return PropertyType(kind, arguments=(_field_type(field["KeyProp"]), _field_type(field["ValueProp"])))
    if kind in ("Struct", "Enum"):
        name = field[kind]["ObjectName"].split("'")[1]
        if name == "PointerToUberGraphFrame" and "Transient" in field["PropertyFlags"]:
            return PropertyType("UInt64")  # Unused slot, never an executable graph.
        return PropertyType(kind, name, () if kind == "Struct" else (_field_type(field["UnderlyingProp"]),))
    return PropertyType(kind)


def _actor_schema(reader, package, name, templates):
    # A blank editor Actor Blueprint contributes DefaultSceneRoot at index zero.
    # Reproduce the remaining slots in its editor-only native base.
    fields = []
    visited = set()
    while package.startswith("/Game/"):
        if package in visited:
            raise ValueError(f"Cyclic child actor ancestry at {package}")
        visited.add(package)
        asset = reader.load(package)
        cls, = (o for o in asset.objects if o["Type"] == "BlueprintGeneratedClass")
        fields.extend(cls.get("ChildProperties", []))
        package = asset.parent.split(".")[0] if asset.parent.startswith("/Game/") else asset.parent
    if not fields or not (fields[0]["Type"] == "ObjectProperty" or
                          (fields[0]["Name"] == "UberGraphFrame" and
                           "Transient" in fields[0].get("PropertyFlags", ""))):
        raise ValueError(f"Unsupported first slot for child actor {name}")
    if any(fields[0]["Name"] in obj.get("Properties", {}) for obj in templates):
        raise ValueError(f"Child actor {name} needs its first slot for {fields[0]['Name']}")
    props = []
    for i, field in enumerate(fields[1:]):
        member = field["Name"].replace(" ", "")
        if member == "UberGraphFrame":
            member = "UnusedGraphFrame"
        props.append(Property(member, _field_type(field), i, 1))
    return Schema(name, package.split(".")[1], Properties(props), len(props)), asset


class _ParentHeader(_BlueprintHeader):
    engine_classes = dict(_Header.engine_classes, Pawn="GameFramework/Pawn.h",
                          GameUserSettings="GameFramework/GameUserSettings.h",
                          CameraComponent="Camera/CameraComponent.h", InputAction="InputAction.h",
                          InputMappingContext="InputMappingContext.h")
    engine_structs = _Header.engine_structs | {
        "Quat", "PrimaryAssetType", "SoftObjectPath", "TopLevelAssetPath", "CollisionProfileName",
        "Rotator", "Vector2D", "Vector4", "Color", "Guid", "GameplayTag", "GameplayTagContainer",
        "DateTime", "TimerHandle", "Key", "BodyInstance", "IntPoint", "FloatRange", "Vector_NetQuantize",
        "Box", "RuntimeFloatCurve",
    }

    def __init__(self, mappings, hints, profile, functions, targets):
        super().__init__(mappings, hints, targets=targets)
        self.includes.update(["Engine/EngineBaseTypes.h", "GameplayTagContainer.h"])
        self.aliases = profile.get("aliases", {})
        self.exposed = set(profile.get("blueprintFields", []))
        self.required = self.exposed | self.aliases.keys()
        self.blueprint_types = set()
        self.event_values = set()
        for key in profile.get("methods", []):
            self.select_method(key, functions)
        for key in self.events:
            # Event value pins use the reflected prefix before the native callbacks.
            result = re.fullmatch(r"Array<Struct<(\w+)>>", self.functions[key]["returnType"])
            if not result:
                continue
            item = result[1]
            self.event_values.add(item)
            self.blueprint_types.add(item)
            schema = mappings.types[item]
            props = list(schema.properties)
            while props and props[-1].type.kind == "Delegate":
                props.pop()
            mappings.types[item] = replace(schema, properties=Properties(props),
                                           slots=sum(p.array_size for p in props))
            for p in props:
                self.expose_type(p.type)
        for key in self.exposed:
            owner, field = key.split(".")
            fields = mappings.types[owner].properties
            if field not in fields:
                raise ValueError(f"Unresolved inherited field: {key}")
            self.expose_type(fields[field].type)

    def expose_type(self, t):
        if t.kind in ("Struct", "Enum"):
            self.blueprint_types.add(t.name)
        for arg in t.arguments:
            self.expose_type(arg)

    def type_name(self, name):
        if name in self.aliases:
            self.required.discard(name)
            return _identifier(self.aliases[name])
        return name

    def declare(self, name, *, is_class):
        if name == "PawnComponent":
            # The editor module has no ModularGameplay plugin. Only empty bases
            # may be collapsed without shifting the inherited field indices.
            for base in self.mappings.lineage(name):
                if base.name == "ActorComponent":
                    return super().declare(base.name, is_class=True)
                if base.slots:
                    raise ValueError(f"Cannot omit nonempty {base.name}")
        return super().declare(name, is_class=is_class)

    def enum(self, name, *, scoped=True):
        if name == "ECollisionChannel":
            return "TEnumAsByte<ECollisionChannel>"
        return super().enum(name, blueprint=name in self.blueprint_types, scoped=scoped)

    def struct_macro(self, name):
        if name in self.blueprint_types:
            return "USTRUCT(BlueprintType)"
        return super().struct_macro(name)

    def cpp(self, t, key, *, nested=False):
        if key in self.exposed and t.kind in ("Object", "SoftObject", "WeakObject"):
            return self.object_reference(*self.registered_target(t, key))
        return super().cpp(t, key, nested=nested)

    def field(self, owner, name, ctype, suffix):
        key = f"{owner}.{name}"
        self.required.discard(key)
        flags = ""
        if key in self.exposed or (owner in self.event_values and "WeakObjectPtr" not in ctype):
            prop = self.mappings.types[owner].properties[name]
            access = "BlueprintReadWrite" if blueprint_writable(prop) else "BlueprintReadOnly"
            flags = f'{access}, Category="Voyage"'
        return f"    UPROPERTY({flags}) {ctype} {name}{suffix}{{}};"


def generate(mappings, reader, packages, profile, *, functions=(), targets=()):
    """Use a private schema overlay. Never mutate the shared per-game mappings."""
    unknown = set(profile) - {"classes", "aliases", "childActors", "blueprintFields", "methods"}
    if unknown:
        raise ValueError(f"Unknown inherited stub options: {sorted(unknown)}")
    schemas = mappings.types.copy()
    hints = _Declarations()
    roots = set(profile.get("classes", []))
    for key in (*profile.get("blueprintFields", ()), *profile.get("methods", ())):
        owner, _ = key.split(".")
        if owner in mappings.classes:
            roots.add(owner)
    child_actors = profile.get("childActors", {})
    found = {}
    for package in packages:
        asset = reader.load(package)
        if not asset.parent.startswith("/Script/Voyage."):
            raise ValueError(f"Expected a native Voyage parent for {package}")
        actor = asset.parent.split(".")[1]
        roots.add(actor)
        hints.actor(mappings, actor, asset.objects, inherited=True)
        for path in sorted(reader.export_classes(package)):
            if path.startswith("/Script/Voyage."):
                roots.add(path.split(".")[1])
            if not path.startswith("/Game/") or path.startswith(package + "."):
                continue
            dependency = path.split(".")[0]
            short = dependency.rsplit("/", 1)[1]
            if short in child_actors:
                name = _identifier(child_actors[short])
                if found.get(short, dependency) != dependency or (name in schemas and short not in found):
                    raise ValueError(f"Conflicting child actor declaration {name}")
                templates = [o for o in asset.objects if o["Type"] == short + "_C"]
                schemas[name], base = _actor_schema(reader, dependency, name, templates)
                found[short] = dependency
                roots.add(name)
                hints.actor(mappings, base.parent.split(".")[1], base.objects, inherited=True)
            else:
                parent = reader.load(dependency).parent
                if not parent.startswith("/Script/"):
                    raise ValueError(f"Missing child actor declaration for {dependency}")
                roots.add(parent.split(".")[1])
    if found.keys() != child_actors.keys():
        raise ValueError(f"Missing child actor templates: {sorted(child_actors.keys() - found.keys())}")
    # Generic reflected object slots still need concrete constructor types.
    for members in hints.constructors.values():
        roots.update(kind for kind, _, _, _ in members.values())
    layout = replace(mappings, types=schemas)
    writer = _ParentHeader(layout, hints, profile, functions, targets)
    module = writer.render_module("VoyageInherited", roots, inherited=True)
    missing = writer.required | {key for key, fn in writer.functions.items() if fn["owner"] not in writer.blocks}
    if missing:
        raise ValueError(f"Unresolved inherited declarations: {sorted(missing)}")
    return module
