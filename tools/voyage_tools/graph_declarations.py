"""Sparse /Script/Voyage mirrors for authored Blueprint graphs, never for stock deserialization."""

from collections import defaultdict
from dataclasses import replace
import re

from .native_stubs import _Declarations, _Header, _identifier, _PRIMITIVES
from .reflection import Properties


def _one(rows, key):
    if len(rows) != 1:
        raise ValueError(f"Expected one native registration for {key}, found {len(rows)}")
    return rows[0]


def _member(key):
    if not isinstance(key, str) or key.count(".") != 1:
        raise ValueError(f"Expected Owner.Member: {key!r}")
    return tuple(_identifier(part) for part in key.split("."))


def validate_profile(profile):
    if not isinstance(profile, dict) or profile.get("schema") != 1 or set(profile) != {"schema", "members"}:
        raise ValueError("Expected only schema 1 and members in the editor declaration profile")
    members = profile["members"]
    if not isinstance(members, list) or not all(isinstance(k, str) for k in members):
        raise ValueError("Expected a list of Owner.Member declarations")
    if len(set(members)) != len(members):
        raise ValueError("Expected unique declarations in members")
    for key in members:
        _member(key)


class _GraphHeader(_Header):
    engine_classes = dict(_Header.engine_classes, Character="GameFramework/Character.h",
                          Pawn="GameFramework/Pawn.h", HUD="GameFramework/HUD.h",
                          BlueprintFunctionLibrary="Kismet/BlueprintFunctionLibrary.h",
                          UserWidget="Blueprint/UserWidget.h", ProgressBar="Components/ProgressBar.h",
                          Widget="Components/Widget.h", TickableWorldSubsystem="Subsystems/WorldSubsystem.h",
                          DeveloperSettings="Engine/DeveloperSettings.h")

    def __init__(self, mappings, profile, functions, targets, delegates=None):
        # Project selected members onto a private view. The existing writer still
        # checks its complete local layout and orders declarations by dependency.
        super().__init__(replace(mappings, types=mappings.types.copy()), _Declarations())
        self.targets = defaultdict(list)
        for owner, field, kind, target in targets:
            self.targets[f"{owner}.{field}"].append((kind, target))
        self.delegates = delegates or {}
        self.exposed = set(profile["members"])
        self.roots = set()
        self.functions = {}
        self.config = set()
        selected = defaultdict(set)
        for key in sorted(self.exposed):
            owner, field = _member(key)
            schema = mappings.types.get(owner)
            if schema is None or schema.package != "/Script/Voyage":
                raise ValueError(f"Unknown Voyage declaration owner: {owner}")
            if owner in mappings.classes:
                self.roots.add(owner)
            if field not in schema.properties:
                if key in self.delegates or owner not in mappings.classes:
                    raise ValueError(f"Unknown field: {key}")
                fn = _one([f for f in functions if f["owner"] == owner and f["name"] == field], key)
                if fn["access"] != "public" or not fn["native"] or not fn["blueprintCallable"]:
                    raise ValueError(f"Unsupported editor function: {key}")
                if fn.get("signature") == "unavailable":
                    raise ValueError(f"Unavailable editor signature for {key}: {fn.get('reason')}")
                self.functions[key] = fn
            elif schema.properties[field].type.kind == "MulticastDelegate":
                if key not in self.delegates:
                    raise ValueError(f"Missing registered delegate signature for {key}")
            elif key in self.delegates:
                raise ValueError(f"Expected a multicast delegate: {key}")
            selected[owner].add(field)

        # Classes expose only requested properties. For named reads of a
        # struct retain the prefix through the last requested field. Referenced
        # value types without an explicit projection keep their entire layout.
        for name, schema in mappings.types.items():
            if schema.package != "/Script/Voyage":
                continue
            fields = selected.get(name, set())
            props = [p for p in schema.properties if p.name in fields]
            if name in mappings.classes:
                props = [replace(p, index=i) for i, p in enumerate(props)]
                if any((p.flags or 0) & 0x4000 for p in props):
                    self.config.add(name)
            elif props:
                props = [p for p in schema.properties if p.index <= props[-1].index]
            else:
                continue
            self.mappings.types[name] = replace(schema, properties=Properties(props), slots=len(props))
        self.struct_roots = selected.keys() - self.roots

    def declare(self, name, *, is_class):
        if name not in (self.engine_classes if is_class else self.engine_structs):
            schema = self.mappings.types.get(name)
            if not schema or schema.package != "/Script/Voyage":
                raise ValueError(f"Missing engine include or unsupported native type: {name}")
        return super().declare(name, is_class=is_class)

    def class_macro(self, name, meta):
        return "UCLASS(BlueprintType, Config=Game)" if name in self.config else "UCLASS(BlueprintType)"

    def struct_macro(self, name):
        return "USTRUCT(BlueprintType)"

    def cpp(self, t, key, *, nested=False):
        if t.kind == "Object":
            kind, target = _one(self.targets[key], key)
            if kind != "Object":
                raise ValueError(f"Expected an object reference for {key}")
            return f"TObjectPtr<{self.declare(target, is_class=True)}>"
        if t.kind == "MulticastDelegate":
            name, spec = self.delegates[key]
            _identifier(name)
            if spec["signature"] != "decoded" or spec["returnType"] != "void" or len(spec["parameters"]) != 1:
                raise ValueError(f"Unsupported delegate signature for {key}")
            arg, = spec["parameters"]
            if arg.get("arraySize", 1) != 1:
                raise ValueError(f"Unsupported delegate array parameter for {key}")
            param = self.function_type(arg["type"])
            if arg["const"] and arg["reference"] and arg["out"] and arg["type"].startswith("Struct<"):
                param = f"const {param}&"
            elif arg["const"] or arg["reference"] or arg["out"] or not param.endswith("*"):
                raise ValueError(f"Unsupported delegate parameter for {key}")
            self.blocks["$" + name] = (f"DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(F{name}, "
                                       f"{param}, {_identifier(arg['name'])});")
            return "F" + name
        if t.kind in ("WeakObject", "SoftObject", "Set", "Enum") or (
                t.kind == "Map" and str(t) not in ("Map<Name, Object>", "Map<Str, Object>")):
            raise ValueError(f"Unsupported graph field {key}: {t}")
        return super().cpp(t, key, nested=nested)

    def field(self, owner, name, ctype, suffix):
        key = f"{owner}.{name}"
        prop = self.mappings.types[owner].properties[name]
        if suffix:
            raise ValueError(f"Unsupported static array: {key}")
        tags = []
        if (prop.flags or 0) & 0x4000:
            tags.append("Config")
        if key in self.exposed:
            tags += ["BlueprintAssignable" if key in self.delegates else "BlueprintReadOnly", 'Category="Voyage"']
        default = " = 0" if ctype in ("int32", "int64", "uint32", "float", "bool") else ""
        return f"    UPROPERTY({', '.join(tags)}) {ctype} {name}{default};"

    def function_type(self, desc):
        if desc == "void" or desc in _PRIMITIVES:
            return _PRIMITIVES.get(desc, desc)
        if match := re.fullmatch(r"(Struct|Object|Byte)<(\w+)>", desc):
            kind, name = match.groups()
            if kind == "Byte":
                entries = self.mappings.enums[name]
                if name not in self.blocks:
                    values = []
                    for n, label in entries.items():
                        if label.endswith("_MAX"):
                            continue
                        if not 0 <= n <= 255:
                            raise ValueError(f"Invalid byte enum {name}")
                        values.append(f"{_identifier(label)}={n}")
                    self.blocks[name] = f"UENUM(BlueprintType)\nenum {_identifier(name)} : uint8 {{ {', '.join(values)} }};"
                return f"TEnumAsByte<{name}>"
            return self.declare(name, is_class=kind == "Object") + ("*" if kind == "Object" else "")
        if match := re.fullmatch(r"Map<Str, (Struct<\w+>)>", desc):
            return f"TMap<FString, {self.function_type(match[1])}>"
        raise ValueError(f"Unresolved or unsupported reflected type: {desc}")

    def methods(self, name, cpp):
        for key, fn in self.functions.items():
            if fn["owner"] != name:
                continue
            params = []
            for arg in fn["parameters"]:
                if arg.get("arraySize", 1) != 1 or arg["reference"]:
                    raise ValueError(f"Unsupported reference parameter in {key}")
                t = self.function_type(arg["type"])
                params.append(f"{'const ' if arg['const'] else ''}{t}{'&' if arg['out'] else ''} {_identifier(arg['name'])}")
            desc = fn.get("returnType")
            if not desc:
                raise ValueError(f"Unknown return type for {key}")
            result = self.function_type(desc)
            flags = int(fn["flags"], 16)
            # UHT implicitly treats some const methods as pure. Always mirror FUNC_BlueprintPure.
            pure = bool(flags & 0x10000000)
            spec = "BlueprintPure" if pure else "BlueprintCallable, BlueprintPure=false"
            prefix = "static " if fn["static"] else ""
            suffix = " const" if flags & 0x40000000 else ""
            body = "" if result == "void" else " return {};"
            if fn.get("returnConst") or fn.get("returnReference"):
                if not (fn["returnConst"] and fn["returnReference"] and result.startswith("TMap<")):
                    raise ValueError(f"Unsupported return qualifiers for {key}")
                body = f" static const {result} Empty; return Empty;"
                result = f"const {result}&"
            yield f'    UFUNCTION({spec}, Category="Voyage")'
            yield f"    {prefix}{result} {fn['name']}({', '.join(params)}){suffix} {{{body} }}"


def render_selection(mappings, profile, evidence):
    """Return the mirror and its generated type closure for one member selection."""
    if not profile["members"]:
        return "#pragma once\n", set()
    writer = _GraphHeader(mappings, profile, *evidence)
    for name in sorted(writer.struct_roots):
        writer.declare(name, is_class=False)
    header = writer.render("RuntimeContracts", sorted(writer.roots))
    types = {name if not name.startswith("$") else name[1:] + "__DelegateSignature"
             for name in writer.blocks}
    return header, types


def generate_header(game, profile):
    from .editor_reflection import declarations

    validate_profile(profile)
    evidence = declarations(game, profile["members"]) if profile["members"] else ()
    return render_selection(game.reflection, profile, evidence)[0]
