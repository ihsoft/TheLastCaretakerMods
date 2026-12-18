"""UE 5.8 shipping reflection flags. Never invoke C++ constructors."""

from dataclasses import dataclass, replace

from .reflection import Properties

ZERO, POD, NO_DTOR, HASH = 0x200, 0x40000000, 0x1000000000, 0x8000000000000
COMPUTED = ZERO | POD | NO_DTOR | HASH
STRUCT_BITS = ((0x8000, ZERO), (0x4000, NO_DTOR), (0x2000, POD))
LIMITS = {"structFlags": ["STRUCT_ZeroConstructor"], "propertyFlags": ["CPF_ZeroConstructor"],
          "reason": "No runtime zero-initialization probe. Unconfirmed bits are clear."}


@dataclass(frozen=True)
class Capabilities:
    """Class.h FCapabilities, without the editor-only bitfields."""
    properties: int
    traits: int

    def has(self, index):
        return bool(self.traits & (1 << index))

    def flags(self, declared):
        # Class.cpp UScriptStruct::PrepareCppStructOps. Each pair is the bit
        # index in FCapabilities and the corresponding EStructFlags mask.
        result = declared | 1
        for bit, mask in (
            (3, 0x800), (4, 0x800), (5, 0x40000), (9, 0x200000), (6, 0x400),
            (8, 0x100000), (1, 0x8000), (15, 2), (18, 0x40), (16, 0x10000),
            (17, 0x20000), (19, 0x80000), (20, 0x80000), (26, 0x4000000)
        ):
            if self.has(bit):
                result |= mask
        if self.has(6) and self.has(7):
            result |= 0x400000
        if self.has(10):
            result |= 0x6000
        else:
            if self.has(13):
                result |= 0x1000
            if self.has(14):
                result |= 0x10000000
            if not self.has(2):
                result |= 0x4000
        return result


class Attributes:
    def __init__(self, capabilities):
        self.ops = capabilities
        self.structs = {}
        self.linked = {}
        self.active = set()
        self.references = {}
        self.overrides = {}

    def struct_flags(self, key):
        if key in self.linked:
            return self.linked[key]
        if key in self.active:
            raise ValueError(f"Recursive inline struct {key}")
        self.active.add(key)
        schema = self.structs[key]
        if key in self.ops:
            flags = self.ops[key].flags(schema.flags)
        else:
            # UScriptStruct::Link infers these bits from all fields, including inherited ones.
            flags = schema.flags | 0xe000
            if schema.parent:
                flags &= self.struct_flags(schema.parent) | ~0xe000
            for prop in schema.properties:
                bits = prop.flags | self._field_flags(schema, prop)
                for mask, value in STRUCT_BITS:
                    if not bits & value:
                        flags &= ~mask
        self.active.remove(key)
        self.linked[key] = flags
        return flags

    def property_flags(self, t, target=None):
        kind = t.kind
        if kind == "Struct":
            flags = self.struct_flags(target or t.name)
            bits = self.ops[t.name].properties if t.name in self.ops else HASH
            for mask, value in STRUCT_BITS:
                if flags & mask:
                    bits |= value
            return bits
        if kind == "Optional":
            inner, = t.arguments
            intrusive = inner.kind in ("Str", "Text", "Name") or (
                inner.kind == "Struct" and inner.name in self.ops and self.ops[inner.name].has(22))
            return (self.property_flags(inner, target) & ~ZERO) | (0 if intrusive else ZERO)
        if kind in ("Map", "Text"):
            return 0
        if kind in ("Array", "Set", "MulticastDelegate"):
            return ZERO
        if kind in ("SoftObject", "FieldPath"):
            return HASH
        if kind in ("Object", "Delegate"):
            return HASH | NO_DTOR | ZERO
        if kind in ("Str", "Utf8Str", "AnsiStr"):
            return HASH | ZERO
        if kind == "LazyObject":
            return HASH | NO_DTOR | POD
        if kind in ("Bool", "Int", "Int64", "Int8", "UInt64", "UInt32", "UInt16", "Int16",
                    "Float", "Double", "Byte", "WeakObject", "Interface", "Name", "Enum"):
            return COMPUTED
        raise ValueError(f"Unsupported computed flags for {t}")

    def _field_flags(self, schema, prop):
        key = schema.package, schema.name, prop.name
        if key in self.overrides:
            return self.overrides[key]
        # Cooked FArrayProperty does not use the native UHT constructor.
        if prop.type.kind == "Array" and not schema.package.startswith("/Script/"):
            return 0
        return self.property_flags(prop.type, self.references.get(key))

    def link(self, schemas, overrides=None):
        if overrides:
            self.overrides.update(overrides)
        # USMAP references are short names. Preserve every declaration, including
        # per-asset generated structs sharing a name.
        for s in schemas:
            if s.kind == 1:
                self.structs.setdefault(s.name, s)
                if not s.package.startswith("/Script/"):
                    self.structs[s.package, s.name] = s
        for s in schemas:
            flags = s.flags
            if s.kind == 1:
                key = s.name if s.package.startswith("/Script/") else (s.package, s.name)
                flags = self.struct_flags(key)
            fields = []
            for p in s.properties:
                bits = self._field_flags(s, p)
                fields.append(replace(p, flags=p.flags | bits))
            yield replace(s, flags=flags, properties=Properties(fields))
