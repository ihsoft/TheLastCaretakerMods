"""Generate editor-only Voyage declarations. Object classes are absent from USMAP."""

from collections import defaultdict
from dataclasses import dataclass, field
import re

from .reflection import Mappings, PropertyType
from .native_defaults import is_color, resolve


# Stop at real engine types. Never emit a local imitation of an engine base.
_ENGINE_CLASSES = {
    "Object": "UObject/Object.h", "Actor": "GameFramework/Actor.h", "DataAsset": "Engine/DataAsset.h",
    "StaticMesh": "Engine/StaticMesh.h",
    **{name: f"Components/{name}.h" for name in (
        "ActorComponent", "SceneComponent", "MeshComponent", "StaticMeshComponent",
        "SphereComponent", "BoxComponent", "AudioComponent")},
}
_ENGINE_STRUCTS = {"Vector", "Vector3f", "LinearColor", "Transform", "PrimaryAssetId", "ComponentReference"}
_PRIMITIVES = {
    "Byte": "uint8", "Int": "int32", "Bool": "bool", "Double": "double", "Float": "float",
    "Name": "FName", "Str": "FString", "Text": "FText",
    **{t: t.lower() for t in ("Int8", "Int16", "Int64", "UInt16", "UInt32", "UInt64")},
}


def _identifier(name):
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", name):
        raise ValueError(f"Invalid C++ identifier: {name!r}")
    return name


@dataclass(frozen=True)
class NativeStubs:
    """Generated editor module source for Voyage Blueprints."""

    header: str
    source: str

    @classmethod
    def from_import(cls, mappings: Mappings, plan, assets, name="VoyageStubs"):
        _identifier(name)
        hints = _Declarations()
        roots = set()
        for package, bp in plan["blueprints"].items():
            parent = bp["parent"]
            seen = {package}
            while parent.startswith("/Game/"):
                base = parent.split(".")[0]
                if base in seen:
                    raise ValueError(f"Cyclic Blueprint ancestry: {base}")
                seen.add(base)
                parent = plan["blueprints"][base]["parent"]
            module, actor = parent.split(".")
            if module == "/Script/Voyage":
                roots.add(actor)
                hints.actor(mappings, actor, assets[package].objects)
            elif module != "/Script/Engine":
                raise ValueError(f"Unsupported native parent: {parent}")
            for node in bp["nodes"]:
                module, component = node["component"].split(".")
                if module == "/Script/Voyage":
                    roots.add(component)
                    hints.spawnable.add(component)
                    obj, = (o for o in assets[package].objects if o["Name"] == node["template"])
                    hints.references(mappings, component, obj.get("Properties", {}))
                elif module != "/Script/Engine":
                    raise ValueError(f"Unsupported component: {node['component']}")
        if not roots:
            raise ValueError("No Voyage classes in the imported Blueprints")
        return _Header(mappings, hints).render_module(name, roots)


@dataclass
class _Declarations:
    """Combine field schemas with concrete object references from the stock exports."""

    object_types: dict[str, str] = field(default_factory=dict)
    data_assets: set[str] = field(default_factory=set)
    # Actor -> field (None for a root without a separate property) ->
    # component class, instance name, root flag, attachment parent.
    constructors: dict[str, dict[str | None, tuple[str, str, bool, str | None]]] = field(default_factory=dict)
    initializers: dict[str, dict[str, str]] = field(default_factory=dict)
    spawnable: set[str] = field(default_factory=set)

    def references(self, mappings, owner, fields):
        for prop, value in fields.items():
            if not isinstance(value, dict) or "ObjectName" not in value:
                continue
            schema, entry = mappings.find_property(owner, prop)
            if schema.name in _ENGINE_CLASSES or entry.type.kind != "Object":
                continue
            target = value["ObjectName"].split("'")[0]
            key = f"{schema.name}.{prop}"
            if self.object_types.setdefault(key, target) != target:
                raise ValueError(f"Ambiguous object type for {key}")
            if any(t.name == "DataAsset" for t in mappings.lineage(target)):
                self.data_assets.add(target)

    def actor(self, mappings, actor, exports, *, inherited=False):
        cdo, = (o for o in exports if "RF_ClassDefaultObject" in o.get("Flags", ""))
        fields = cdo.get("Properties", {})
        if not inherited:
            self.references(mappings, actor, fields)
        root = fields.get("RootComponent")
        components = {o["Name"]: o for o in exports if "RF_DefaultSubObject" in o.get("Flags", "")
                      and (not inherited or o["Outer"]["ObjectName"].endswith(f"'{cdo['Name']}'"))}
        names = {f"{obj['Type']}'{cdo['Name']}:{name}'": name for name, obj in components.items()}
        bindings = {}
        for member, ref in fields.items():
            if member == "RootComponent" or not isinstance(ref, dict):
                continue
            name = names.get(ref.get("ObjectName"))
            if name is not None:
                if name in bindings:
                    raise ValueError(f"Ambiguous component binding for {actor}.{name}")
                bindings[name] = member
        for name, obj in components.items():
            if name not in bindings:
                raise ValueError(f"Cannot resolve native component {actor}.{name}")
            member = bindings[name]
            owner, prop = mappings.find_property(actor, member)
            key = f"{owner.name}.{member}"
            if prop.type.kind != "Object" or (not inherited and self.object_types.get(key) != obj["Type"]):
                raise ValueError(f"Cannot resolve native component {key}")
            attach = obj.get("Properties", {}).get("AttachParent")
            parent = None
            if attach:
                parent = names.get(attach["ObjectName"])
                if parent not in bindings or fields.get(bindings[parent]) != attach:
                    raise ValueError(f"Unknown attachment for {key}")
                parent = bindings[parent]
            definition = (obj["Type"], _identifier(name), fields[member] == root, parent)
            members = self.constructors.setdefault(owner.name, {})
            if members.setdefault(member, definition) != definition:
                raise ValueError(f"Inconsistent native component {key}")

    def source(self, mappings, name, *, inherited=False):
        lines = [f'#include "{name}.h"', '#include "Modules/ModuleManager.h"',
                 'IMPLEMENT_MODULE(FDefaultModuleImpl, Voyage)']
        lines.extend(self.constructor_lines(mappings, inherited=inherited))
        return "\n".join(lines) + "\n"

    def constructor_lines(self, mappings, *, inherited=False, inline=False):
        def scene(field):
            return f"CastChecked<USceneComponent>({field})" if inherited else field

        prefix = "inline " if inline else ""
        for owner in sorted(self.constructors.keys() | self.initializers.keys()):
            members = self.constructors.get(owner, {})
            cpp = ("A" if any(s.name == "Actor" for s in mappings.lineage(owner)) else "U") + owner
            yield ""
            yield f"{prefix}{cpp}::{cpp}()"
            yield "{"
            for path, literal in self.initializers.get(owner, {}).items():
                yield f"    {path} = {literal};"
            attachments = []
            for prop in mappings.types[owner].properties:
                member = prop.name
                if member not in members:
                    continue
                kind, instance, root, parent = members[member]
                yield f'    {member} = CreateDefaultSubobject<U{kind}>(TEXT("{instance}"));'
                if root:
                    attachments.append(f"    SetRootComponent({scene(member)});")
                if parent:
                    attachments.append(f"    {scene(member)}->SetupAttachment({scene(parent)});")
            # A root may be owned solely through AActor.RootComponent.
            if None in members:
                kind, instance, _, _ = members[None]
                yield f'    SetRootComponent(CreateDefaultSubobject<U{kind}>(TEXT("{instance}")));'
            yield from attachments
            yield "}"


class _Header:
    engine_classes = _ENGINE_CLASSES
    engine_structs = _ENGINE_STRUCTS

    def __init__(self, mappings, hints, *, targets=()):
        self.mappings = mappings
        self.hints = hints
        self.includes = {"Engine/EngineTypes.h"}
        self.blocks = {}
        self.forward = set()
        self.roots = set()
        self.visiting = []
        self.used = set()
        self.targets = defaultdict(list)
        for owner, field, kind, target in targets:
            self.targets[f"{owner}.{field}"].append((kind, target))

    def instanced_target(self, key, prop):
        """Use the declared class, even if the saved instance is a Blueprint subclass."""
        rows = self.targets[key]
        if (not prop.instanced or prop.array_size != 1 or prop.type.kind != "Object"
                or len(rows) != 1 or rows[0][0] != "Object" or rows[0][1] not in self.mappings.classes):
            raise ValueError(f"Expected a single instanced object: {key}, found {rows}")
        return rows[0][1]

    def inline_class(self, name):
        return bool((self.mappings.types[name].flags or 0) & 0x1000)  # CLASS_EditInlineNew

    def initialize(self, defaults):
        # Apply to this class only. A shared struct also appears in unrelated
        # templates, graph literals and Make Struct nodes.
        for owner, values in defaults.items():
            for path, value in values.items():
                t, _ = resolve(self.mappings, owner, path, projected=True)
                if t is None:
                    continue
                if t.kind == "Enum":
                    literal = f"{_identifier(t.name)}::{_identifier(value)}"
                elif t.kind == "Float":
                    literal = f"{value!r}f"
                elif is_color(t):
                    literal = "FLinearColor(" + ", ".join(f"{v!r}f" for v in value) + ")"
                elif t.kind == "Bool":
                    literal = "true" if value else "false"
                else:
                    raise ValueError(f"Unsupported native default: {owner}.{path}")
                self.hints.initializers.setdefault(owner, {})[path] = literal

    def render_inline(self, name, roots, *, structs=(), defaults=None):
        self.initialize(defaults or {})
        header = self.render(name, roots, structs=structs)
        # Emit constructors after all referenced component definitions.
        if self.hints.constructors or self.hints.initializers:
            header += "\n".join(self.hints.constructor_lines(self.mappings, inline=True)) + "\n"
        return header

    def render_module(self, name, roots, *, inherited=False):
        """Complete native layouts used by imported Blueprints and cooked parents."""
        header = self.render(name, sorted(roots))
        return NativeStubs(header, self.hints.source(self.mappings, name, inherited=inherited))

    def render(self, name, roots, *, structs=()):
        roots = tuple(roots)
        self.roots.update(roots)
        for struct in structs:
            self.declare(struct, is_class=False)
        for root in roots:
            self.declare(root, is_class=True)
        unused = set(self.hints.object_types) - self.used
        unused |= (self.hints.constructors.keys() | self.hints.initializers.keys()
                   | self.hints.spawnable | self.hints.data_assets) - self.blocks.keys()
        if unused:
            raise ValueError(f"Unused native stub hints: {sorted(unused)}")
        includes = ['#pragma once', '#include "CoreMinimal.h"']
        includes.extend(f'#include "{path}"' for path in sorted(self.includes))
        includes.append(f'#include "{name}.generated.h"')
        if self.forward:
            includes.extend(["", *(f"class {cpp};" for cpp in sorted(self.forward))])
        return "\n".join(includes) + "\n\n" + "\n\n".join(self.blocks.values()) + "\n"

    def enum(self, name, *, blueprint=False, scoped=True):
        if name == "EMouseLockMode":
            self.includes.add("Engine/EngineBaseTypes.h")
            return name
        items = []
        for number, member in self.mappings.enums[name].items():
            if member == name + "_MAX" or (not scoped and member.endswith("_MAX")):
                continue  # UHT adds its own sentinel, sometimes with a shared member prefix.
            if not 0 <= number <= 255:
                raise ValueError(f"Not a byte enum: {name}")
            separator = " = " if scoped else "="
            items.append(f"{_identifier(member)}{separator}{number}")
        macro = "UENUM(BlueprintType)" if blueprint else "UENUM()"
        kind = "enum class" if scoped else "enum"
        block = f"{macro}\n{kind} {_identifier(name)} : uint8 {{ {', '.join(items)} }};"
        if self.blocks.setdefault(name, block) != block:
            raise ValueError(f"Conflicting enum declarations for {name}")
        return name if scoped else f"TEnumAsByte<{name}>"

    def object_reference(self, kind, target):
        """USMAP Object covers both object instances and constrained class references."""
        wrappers = {"Object": "TObjectPtr", "Class": "TSubclassOf", "SoftClass": "TSoftClassPtr",
                    "WeakObject": "TWeakObjectPtr", "SoftObject": "TSoftObjectPtr"}
        if kind not in wrappers:
            raise ValueError(f"Unsupported reference to {target}: {kind}")
        cpp = self.declare(target, is_class=True) if target is not None else "UObject"
        return f"{wrappers[kind]}<{cpp}>"

    def multicast_delegate(self, name, params):
        return self.dynamic_delegate(name, params, multicast=True)

    def dynamic_delegate(self, name, params, *, multicast):
        """Emit a named signature once, including when multiple fields share it."""
        suffix = {0: "", 1: "_OneParam", 2: "_TwoParams", 3: "_ThreeParams"}.get(len(params))
        if suffix is None:
            raise ValueError(f"Unsupported delegate signature for {name}")
        cpp = "F" + _identifier(name)
        args = ", ".join([cpp, *(f"{t}, {n}" for t, n in params)])
        kind = "MULTICAST_" if multicast else ""
        block = f"DECLARE_DYNAMIC_{kind}DELEGATE{suffix}({args});"
        if self.blocks.setdefault("$" + name, block) != block:
            raise ValueError(f"Conflicting delegate signatures for {name}")
        return cpp

    def cpp(self, t: PropertyType, key: str, *, nested=False):
        kind = t.kind
        if kind in _PRIMITIVES:
            return _PRIMITIVES[kind]
        if kind == "Struct":
            return self.declare(t.name, is_class=False)
        if kind == "Enum" and t.arguments == (PropertyType("Byte"),):
            return self.enum(t.name)
        if kind in ("Object", "WeakObject", "SoftObject"):
            target = None
            if not nested and key in self.hints.object_types:
                self.used.add(key)
                target = self.hints.object_types[key]
            return self.object_reference(kind, target)
        if kind == "MulticastDelegate":
            return self.multicast_delegate("VoyageStubEvent", [])
        if kind in ("Array", "Set", "Map"):
            args = ", ".join(self.cpp(a, key, nested=True) for a in t.arguments)
            return f"T{kind}<{args}>"
        raise ValueError(f"Unsupported native stub field {key}: {t}")

    def declare(self, name, *, is_class):
        _identifier(name)
        if not is_class and name in self.engine_structs:
            return "F" + name
        schema = self.mappings.types[name]
        if (name in self.mappings.classes) != is_class:
            raise ValueError(f"Unexpected class/struct kind for {name}")
        bases = {s.name for s in self.mappings.lineage(name)}
        cpp = ("A" if "Actor" in bases else "U" if is_class else "F") + self.type_name(name)
        if is_class and name in self.engine_classes:
            self.includes.add(self.engine_classes[name])
            return cpp
        if name in self.blocks:
            return cpp
        # A value can point back to the class that embeds it. The selected
        # class will get its definition after the struct is complete.
        if (is_class and name in self.roots and self.visiting and self.visiting[-1] not in self.mappings.classes
                and any(p.type.kind == "Struct" and p.type.name in self.visiting for p in schema.properties)):
            self.forward.add(cpp)
            return cpp
        if name in self.visiting:
            if is_class:
                # Object references are indirect. Mutually referring classes
                # need a forward declaration, a class referring to itself does not.
                if self.visiting[-1] != name:
                    self.forward.add(cpp)
                return cpp
            raise ValueError(f"Cyclic stub dependency at {name}")
        self.visiting.append(name)
        if name in self.hints.data_assets:
            if "DataAsset" not in bases:
                raise ValueError(f"{name} is not a DataAsset")
            self.includes.add(_ENGINE_CLASSES["DataAsset"])
            self.blocks[name] = f"UCLASS()\nclass VOYAGE_API {cpp} : public UDataAsset\n{{\n    GENERATED_BODY()\n}};"
        else:
            if is_class:
                parent = self.declare(schema.parent, is_class=True)
                meta = ""
                if name in self.hints.spawnable:
                    if "ActorComponent" not in bases:
                        raise ValueError(f"{name} is not a component")
                    meta = ", meta=(BlueprintSpawnableComponent)"
                bases = self.class_bases(name, parent)
                lines = [self.class_macro(name, meta), f"class VOYAGE_API {cpp} : public {bases}"]
            else:
                base = self.struct_base(schema)
                lines = [self.struct_macro(name), f"struct {cpp}{base}"]
            lines.extend(["{", "    GENERATED_BODY()", "public:"])
            if name in self.hints.constructors or name in self.hints.initializers:
                lines.append(f"    {cpp}();")
            lines.extend(self.methods(name, cpp))
            if schema.parent == "MeshComponent":
                lines.append("    virtual FPrimitiveSceneProxy* CreateSceneProxy() override { return nullptr; }")
            end = 0
            for prop in schema.properties:
                if prop.index != end:
                    raise ValueError(f"Missing serialization slot {name}[{end}]")
                end += prop.array_size
                field = _identifier(prop.name)
                ctype = self.cpp(prop.type, f"{name}.{field}")
                suffix = f"[{prop.array_size}]" if prop.array_size > 1 else ""
                lines.append(self.field(name, field, ctype, suffix))
            if end != schema.slots:
                raise ValueError(f"Incomplete serialization layout for {name}")
            self.blocks[name] = "\n".join([*lines, "};"])
        self.visiting.pop()
        return cpp

    def type_name(self, name):
        return name

    def class_bases(self, name, parent):
        return parent

    def struct_base(self, schema):
        if schema.parent:
            raise ValueError(f"Struct inheritance is unsupported: {schema.name}")
        return ""

    def class_macro(self, name, meta):
        return f"UCLASS(Blueprintable{meta})"

    def field(self, owner, name, ctype, suffix):
        return f'    UPROPERTY(EditAnywhere, Category="Voyage") {ctype} {name}{suffix};'

    def struct_macro(self, name):
        return "USTRUCT()"

    def methods(self, name, cpp):
        return ()
