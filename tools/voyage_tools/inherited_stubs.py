"""Editor declarations derived from cooked parents and their component templates."""

import re

from .native_stubs import NativeStubs, _Declarations, _Header, _identifier
from .reflection import Mappings, Properties, Property, PropertyType, Schema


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


class _ParentHeader(_Header):
    engine_classes = dict(_Header.engine_classes, Pawn="GameFramework/Pawn.h",
                          GameUserSettings="GameFramework/GameUserSettings.h",
                          CameraComponent="Camera/CameraComponent.h", InputAction="InputAction.h")
    engine_structs = _Header.engine_structs | {
        "Quat", "PrimaryAssetType", "SoftObjectPath", "TopLevelAssetPath", "CollisionProfileName",
        "Rotator", "Vector2D", "Vector4", "Color", "Guid", "GameplayTag", "GameplayTagContainer",
        "DateTime", "TimerHandle", "Key", "BodyInstance", "IntPoint", "FloatRange", "Vector_NetQuantize",
        "Box", "RuntimeFloatCurve",
    }

    def __init__(self, mappings, hints, profile, events, setters):
        super().__init__(mappings, hints)
        self.includes.update(["Engine/EngineBaseTypes.h", "GameplayTagContainer.h"])
        self.aliases = profile.get("aliases", {})
        self.exposed = set(profile.get("blueprintFields", []))
        self.blueprint_types = set(profile.get("blueprintTypes", []))
        self.events = events
        self.setters = setters
        self.implementations = []
        self.required = set(self.exposed) | set(self.events) | self.blueprint_types | self.aliases.keys()
        self.required.update(setters)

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

    def enum(self, name):
        if name == "ECollisionChannel":
            return "TEnumAsByte<ECollisionChannel>"
        if name == "EMouseLockMode":
            return name
        result = super().enum(name)
        if name in self.blueprint_types:
            self.required.discard(name)
            self.blocks[name] = self.blocks[name].replace("UENUM()", "UENUM(BlueprintType)")
        return result

    def struct_macro(self, name):
        if name in self.blueprint_types:
            self.required.discard(name)
            return "USTRUCT(BlueprintType)"
        return super().struct_macro(name)

    def field(self, owner, name, ctype, suffix):
        key = f"{owner}.{name}"
        self.required.discard(key)
        expose = key in self.exposed or (owner in self.events.values() and "WeakObjectPtr" not in ctype)
        flags = 'BlueprintReadWrite, Category="Voyage"' if expose else ""
        return f"    UPROPERTY({flags}) {ctype} {name}{suffix}{{}};"

    def methods(self, name, cpp):
        for key, arg in self.setters.items():
            owner, function = key.split(".")
            if owner == name:
                self.required.discard(key)
                yield '    UFUNCTION(BlueprintCallable, Category="Input")'
                yield f"    void {_identifier(function)}(float {_identifier(arg)}) {{}}"
        for key, item in self.events.items():
            owner, function = key.split(".")
            if owner != name:
                continue
            self.required.discard(key)
            result = "TArray<" + self.declare(item, is_class=False) + ">"
            yield '    UFUNCTION(BlueprintNativeEvent, Category="Input")'
            yield f"    {result} {_identifier(function)}();"
            self.implementations.append(f"{result} {cpp}::{function}_Implementation()\n{{\n    return {{}};\n}}\n")


def _methods(requested, functions):
    """Accept only exact public instance signatures supported by this editor module."""
    events, setters = {}, {}
    for row in functions:
        key = row["owner"] + "." + row["name"]
        if key not in requested:
            continue
        if (row["signature"] != "decoded" or row["access"] != "public" or row["static"]
                or not row["native"] or key in events or key in setters):
            raise ValueError(f"Unsupported native declaration: {key}")
        args = row["parameters"]
        result = re.fullmatch(r"Array<Struct<(\w+)>>", row["returnType"])
        flags = int(row["flags"], 16)
        if result and not args and flags & 0x08000000 and not row["blueprintCallable"]:
            events[key] = result[1]
        elif (row["returnType"] == "void" and row["blueprintCallable"] and not flags & 0x58000000
              and len(args) == 1 and args[0]["type"] == "Float"
              and not any(args[0][flag] for flag in ("reference", "out", "const"))):
            setters[key] = args[0]["name"]
        else:
            raise ValueError(f"Unsupported native signature: {key}")
    missing = set(requested) - events.keys() - setters.keys()
    if missing:
        raise ValueError(f"Missing native declarations: {sorted(missing)}")
    return events, setters


def generate(mappings, reader, packages, profile, *, functions=()):
    """Use a private schema overlay. Never mutate the shared per-game mappings."""
    unknown = set(profile) - {"classes", "aliases", "childActors", "blueprintTypes",
                              "blueprintFields", "objects", "methods"}
    if unknown:
        raise ValueError(f"Unknown inherited stub options: {sorted(unknown)}")
    schemas = mappings.types.copy()
    hints = _Declarations(object_types=profile.get("objects", {}).copy())
    roots = set(profile.get("classes", []))
    child_actors = profile.get("childActors", {})
    found = {}
    # Event return pins use only the value fields before trailing callbacks.
    events, setters = _methods(profile.get("methods", []), functions)
    for item in set(events.values()):
        schema = schemas[item]
        props = list(schema.properties)
        while props and props[-1].type.kind == "Delegate":
            props.pop()
        slots = sum(p.array_size for p in props)
        schemas[item] = Schema(item, schema.parent, Properties(props), slots)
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
    layout = Mappings(schemas, mappings.enums)
    writer = _ParentHeader(layout, hints, profile, events, setters)
    header = writer.render("VoyageInherited", sorted(roots))
    if writer.required:
        raise ValueError(f"Unresolved inherited declarations: {sorted(writer.required)}")
    source = hints.source(layout, "VoyageInherited", inherited=True)
    return NativeStubs(header, source + "\n".join(["", *writer.implementations]))
