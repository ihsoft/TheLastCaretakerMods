"""Read Voyage's uncompressed USMAP v4 schemas without mounting game containers."""

from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path
import struct


@dataclass(frozen=True, slots=True)
class PropertyType:
    kind: str
    name: str | None = None
    arguments: tuple["PropertyType", ...] = ()

    def __str__(self):
        params = ([self.name] if self.name else []) + list(map(str, self.arguments))
        return self.kind + ("<" + ", ".join(params) + ">" if params else "")


@dataclass(frozen=True, slots=True)
class Property:
    name: str
    type: PropertyType
    index: int
    array_size: int
    flags: int | None = None

    @property
    def instanced(self) -> bool:
        return bool((self.flags or 0) & 0x80000)  # CPF_InstancedReference


class Properties:
    """Local declarations in serialization order. A static array is one declaration."""

    def __init__(self, fields):
        self._fields = {field.name: field for field in sorted(fields, key=lambda f: f.index)}
        if len(self._fields) != len(fields):
            raise ValueError("Duplicate property name")

    def __getitem__(self, name: str) -> Property:
        return self._fields[name]

    def __contains__(self, name: str) -> bool:
        return name in self._fields

    def __iter__(self):
        return iter(self._fields.values())

    def __len__(self):
        return len(self._fields)


@dataclass(frozen=True, slots=True)
class Schema:
    name: str
    parent: str | None
    properties: Properties
    slots: int
    package: str | None = None
    kind: int | None = None
    flags: int | None = None


@dataclass(frozen=True, slots=True)
class EnumDefinition:
    name: str
    entries: tuple[tuple[int, str], ...]
    package: str | None = None
    flags: int | None = None


@dataclass
class Mappings:
    types: dict[str, Schema]
    enums: dict[str, dict[int, str]]
    # Short-name lookups above retain their historical collision behavior.
    schemas: tuple[Schema, ...] = ()
    enum_definitions: tuple[EnumDefinition, ...] = ()

    @classmethod
    def for_build(cls, steam_build_id: str) -> "Mappings":
        from .assets import mappings
        return cls.read(mappings(steam_build_id))

    @classmethod
    def read(cls, path: Path) -> "Mappings":
        try:
            return _Reader(path.read_bytes()).parse()
        except (ValueError, struct.error, IndexError) as error:
            raise ValueError(f"Invalid USMAP {path}: {error}") from error

    def lineage(self, name: str):
        """Yield the type, then its ancestors. Never silently truncate a missing base."""
        seen = set()
        while name is not None:
            if name in seen:
                raise ValueError(f"Cyclic inheritance at {name}")
            seen.add(name)
            schema = self.types[name]
            yield schema
            name = schema.parent

    @cached_property
    def classes(self) -> dict[str, Schema]:
        """Only proven Object descendants. Old dumps contain unrelated self-parenting types."""
        children = {}
        for schema in self.types.values():
            children.setdefault(schema.parent, []).append(schema.name)
        classes = {}
        pending = ["Object"]
        while pending:
            name = pending.pop()
            if name in classes:
                raise ValueError(f"Cyclic inheritance at {name}")
            classes[name] = self.types[name]
            pending.extend(children.get(name, ()))
        return classes

    def find_property(self, name: str, field: str) -> tuple[Schema, Property]:
        for schema in self.lineage(name):
            if field in schema.properties:
                return schema, schema.properties[field]
        raise KeyError(f"{name}.{field}")


# Serialized EPropertyType numbers. Struct and enum references are name table indices.
_KINDS = """Byte Bool Int Float Object Name Delegate Double Array Struct Str Text Interface
MulticastDelegate WeakObject LazyObject AssetObject SoftObject UInt64 UInt32 UInt16 Int64
Int16 Int8 Map Set Enum FieldPath Optional Utf8Str AnsiStr Class MulticastInlineDelegate
SoftClass VerseString VerseDynamic VerseFunction""".split()
_SIMPLE = {kind: PropertyType(kind) for kind in _KINDS + ["Unknown"]}


class _Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0
        self.names = []

    def take(self, fmt):
        values = struct.unpack_from(fmt, self.data, self.pos)
        self.pos += struct.calcsize(fmt)
        return values

    def name(self, *, optional=False):
        index, = self.take("<i")
        if optional and index == -1:
            return None
        if not 0 <= index < len(self.names):
            raise ValueError(f"Bad name index {index} at {self.pos - 4}")
        return self.names[index]

    def property_type(self, depth=0):
        if depth > 32:
            raise ValueError("Excessive type nesting")
        tag, = self.take("<B")
        if tag == 255:
            return _SIMPLE["Unknown"]
        if tag >= len(_KINDS):
            raise ValueError(f"Unknown property tag {tag} at {self.pos - 1}")
        kind = _KINDS[tag]
        if kind == "Struct":
            return PropertyType(kind, self.name())
        if kind == "Enum":
            underlying = self.property_type(depth + 1)
            return PropertyType(kind, self.name(), (underlying,))
        if kind in ("Array", "Set", "Optional", "Map"):
            count = 2 if kind == "Map" else 1
            return PropertyType(kind, arguments=tuple(self.property_type(depth + 1) for _ in range(count)))
        return _SIMPLE[kind]

    def schema(self):
        name = self.name()
        parent = self.name(optional=True)
        slots, count = self.take("<HH")
        fields = []
        for _ in range(count):
            index, size = self.take("<HB")
            field = self.name()
            if not size or index + size > slots:
                raise ValueError(f"Invalid array extent for {name}.{field}")
            fields.append(Property(field, self.property_type(), index, size))
        props = Properties(fields)
        end = 0
        for prop in props:
            if prop.index < end:
                raise ValueError(f"Overlapping properties in {name}")
            end = prop.index + prop.array_size
        return Schema(name, parent, props, slots), fields

    def extensions(self, enums, schemas, declarations):
        magic, version, count = self.take("<4sBI")
        if magic != b"CEXT" or version != 0:
            raise ValueError("Expected CEXT version 0")
        seen = set()
        for _ in range(count):
            tag, size = self.take("<4sI")
            end = self.pos + size
            if tag not in (b"PPTH", b"EATR") or tag in seen or end > len(self.data):
                raise ValueError(f"Invalid or unsupported extension {tag!r}")
            seen.add(tag)
            if self.take("<B") != (0,):
                raise ValueError(f"Unsupported {tag!r} version")
            for rows in (enums, schemas):
                if self.take("<I") != (len(rows),):
                    raise ValueError(f"Wrong {tag!r} record count")
                for i, row in enumerate(rows):
                    if tag == b"PPTH":
                        rows[i] = replace(row, package=self.name())
                    elif rows is enums:
                        rows[i] = replace(row, flags=self.take("<I")[0])
                    else:
                        kind, flags, n = self.take("<BII")
                        if kind > 2 or n != len(declarations[i]):
                            raise ValueError(f"Bad EATR schema for {row.name}")
                        fields = [replace(prop, flags=self.take("<Q")[0]) for prop in declarations[i]]
                        rows[i] = replace(row, kind=kind, flags=flags, properties=Properties(fields))
            if self.pos != end:
                raise ValueError(f"Wrong {tag!r} size")

    def parse(self):
        magic, version, versioned, compression, size, raw = self.take("<HBiBII")
        if (magic, version, versioned, compression) != (0x30C4, 4, 0, 0):
            raise ValueError("Expected uncompressed USMAP v4 without package versions")
        if size != raw or size != len(self.data) - self.pos:
            raise ValueError("Payload length mismatch")
        count, = self.take("<I")
        for _ in range(count):
            length, = self.take("<H")
            self.names.append(self.data[self.pos:self.pos + length].decode("utf-8"))
            self.pos += length

        definitions = []
        count, = self.take("<I")
        for _ in range(count):
            name = self.name()
            length, = self.take("<H")
            entries = []
            for _ in range(length):
                value, = self.take("<q")
                entries.append((value, self.name()))
            definitions.append(EnumDefinition(name, tuple(entries)))

        schemas, declarations = [], []
        count, = self.take("<I")
        for _ in range(count):
            schema, fields = self.schema()
            schemas.append(schema)
            declarations.append(fields)
        if self.pos < len(self.data):
            self.extensions(definitions, schemas, declarations)
        if self.pos != len(self.data):
            raise ValueError(f"Unexpected trailing data at {self.pos}")
        enums = {}
        for definition in definitions:
            enums.setdefault(definition.name, dict(definition.entries))
        return Mappings({s.name: s for s in schemas}, enums, tuple(schemas), tuple(definitions))
