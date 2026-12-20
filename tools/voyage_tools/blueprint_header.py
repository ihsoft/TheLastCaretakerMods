"""Blueprint member contracts shared by full and projected editor mirrors."""

import re

from .native_stubs import _Header, _identifier, _PRIMITIVES
from .reflection import Property


def blueprint_writable(prop: Property) -> bool:
    # CPF_BlueprintVisible and not CPF_BlueprintReadOnly. CPF_Edit only
    # controls editing defaults and instances in the details panel.
    flags = prop.flags or 0
    return bool(flags & 0x04) and not flags & 0x10


def _one(rows, key):
    if len(rows) != 1:
        raise ValueError(f"Expected one native registration for {key}, found {len(rows)}")
    return rows[0]


class _BlueprintHeader(_Header):
    def __init__(self, mappings, hints, *, targets=(), callbacks=()):
        super().__init__(mappings, hints, targets=targets)
        self.events = set()
        self.functions = {}
        self.callbacks = set(callbacks)

    def registered_target(self, t, key):
        kind, target = _one(self.targets[key], key)
        storage = {"Class": "Object", "SoftClass": "SoftObject"}.get(kind, kind)
        if storage != t.kind or not target:
            raise ValueError(f"Unsupported object registration for {key}: {kind} {target}")
        return kind, target

    def select_method(self, key, functions):
        owner, field = map(_identifier, key.split("."))
        fn = _one([f for f in functions if f["owner"] == owner and f["name"] == field], key)
        if key in self.callbacks:
            if (fn["access"] != "private" or not fn["native"] or fn["blueprintCallable"]
                    or fn["static"] or fn.get("returnType") != "void" or fn.get("signature") != "decoded"
                    or fn.get("parameters") != [] or int(fn["flags"], 16) & 0x10000040):  # pure or networked
                raise ValueError(f"Expected a private native callback: {key}")
        elif not fn["native"] or (not fn.get("interface") and int(fn["flags"], 16) & 0x08000000):
            # A cooked parent's override needs its BlueprintImplementableEvent
            # declaration even when Blueprint cannot call it directly.
            flags = int(fn["flags"], 16)
            if (fn["access"] != "public" or fn["static"] or fn.get("signature") != "decoded"
                    or flags & 0x08000800 != 0x08000800 or flags & 0x10000040):
                raise ValueError(f"Unsupported editor event: {key}")
            self.events.add(key)
        elif fn["access"] != "public" or not fn["blueprintCallable"]:
            raise ValueError(f"Unsupported editor function: {key}")
        if fn.get("signature", "decoded") != "decoded":
            raise ValueError(f"Unavailable editor signature for {key}: {fn.get('reason')}")
        self.functions[key] = fn

    def function_type(self, desc):
        if desc == "void" or desc in _PRIMITIVES:
            return _PRIMITIVES.get(desc, desc)
        if match := re.fullmatch(r"Class<(\w+)>", desc):
            return self.object_reference("Class", match[1])
        if match := re.fullmatch(r"(Struct|Object|Byte)<(\w+)>", desc):
            kind, name = match.groups()
            if kind == "Byte":
                return self.enum(name, scoped=False)
            return self.declare(name, is_class=kind == "Object") + ("*" if kind == "Object" else "")
        if match := re.fullmatch(r"Enum<(\w+), Byte>", desc):
            return self.enum(match[1])
        if match := re.fullmatch(r"Array<(.+)>", desc):
            return f"TArray<{self.function_type(match[1])}>"
        if match := re.fullmatch(r"Map<([^,]+), (.+)>", desc):
            return f"TMap<{self.function_type(match[1])}, {self.function_type(match[2])}>"
        raise ValueError(f"Unresolved or unsupported reflected type: {desc}")

    def parameter(self, arg, key, *, delegate=None):
        if arg.get("arraySize", 1) != 1:
            raise ValueError(f"Unsupported array parameter in {key}")
        t = self.function_type(arg["type"])
        if arg["reference"] and not (arg["const"] and arg["out"]):
            raise ValueError(f"Unsupported reference parameter in {key}")
        # Both delegate macros split commas. Only single-cast delegates
        # can also pass a result back to their caller through an out pin.
        if delegate and ("," in t or (delegate == "MulticastDelegate" and arg["out"] and not arg["reference"])):
            raise ValueError(f"Unsupported delegate parameter for {key}")
        return f"{'const ' if arg['const'] else ''}{t}{'&' if arg['out'] else ''}", _identifier(arg["name"])

    def methods(self, name, cpp):
        for key, fn in self.functions.items():
            if fn["owner"] != name:
                continue
            params = []
            for arg in fn["parameters"]:
                t, param = self.parameter(arg, key)
                params.append(f"{t} {param}")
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
            if fn.get("returnConst") and not fn.get("returnReference") and result.endswith("*"):
                result = f"const {result}"
            elif fn.get("returnConst") or fn.get("returnReference"):
                if not (fn["returnConst"] and fn["returnReference"] and result.startswith("TMap<")):
                    raise ValueError(f"Unsupported return qualifiers for {key}")
                body = f" static const {result} Empty; return Empty;"
                result = f"const {result}&"
            signature = f"({', '.join(params)}){suffix}"
            if key in self.callbacks:
                yield "    // Private in Voyage. Exposed explicitly for this editor project."
            if key in self.events:
                callable_tag = "BlueprintCallable, " if fn["blueprintCallable"] else ""
                event = "BlueprintNativeEvent" if fn["native"] else "BlueprintImplementableEvent"
                yield f'    UFUNCTION({callable_tag}{event}, Category="Voyage")'
                yield f"    {result} {fn['name']}{signature};"
                if fn["native"] and self.mappings.types[name].parent != "Interface":
                    yield f"    virtual {result} {fn['name']}_Implementation{signature} {{{body} }}"
            elif fn.get("interface"):
                if not flags & 0x8000000 or fn["static"]:
                    raise ValueError(f"Unsupported interface method: {key}")
                yield f'    UFUNCTION({spec}, BlueprintNativeEvent, Category="Voyage")'
                yield f"    {result} {fn['name']}{signature};"
                yield f"    virtual {result} {fn['name']}_Implementation{signature} {{{body} }}"
            else:
                yield f'    UFUNCTION({spec}, Category="Voyage")'
                yield f"    {prefix}{result} {fn['name']}{signature} {{{body} }}"
