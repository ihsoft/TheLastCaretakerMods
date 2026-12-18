"""Deterministic uncompressed USMAP v4 with ordered enum aliases, PPTH and EATR."""

import struct

from .reflection import _KINDS, Mappings


def mapping(schemas, enums):
    schemas, enums = tuple(schemas), tuple(enums)
    for rows in (schemas, enums):
        seen = set()
        for row in rows:
            key = row.package, row.name
            if not row.package or not row.name or key in seen:
                raise ValueError(f"Missing or duplicate mapping identity {key}")
            seen.add(key)
    # Match the reader's legacy short-name semantics. Never enumerate via these dictionaries.
    values = {}
    for enum in enums:
        values.setdefault(enum.name, dict(enum.entries))
    return Mappings({s.name: s for s in schemas}, values, schemas, enums)


def serialize(source):
    names = {}
    data = bytearray()

    def put(fmt, *values):
        data.extend(struct.pack("<" + fmt, *values))

    def name(value):
        put("i", -1 if value is None else names.setdefault(value, len(names)))

    def field_type(t):
        count = {"Array": 1, "Set": 1, "Map": 2, "Optional": 1, "Enum": 1}.get(t.kind, 0)
        if len(t.arguments) != count or bool(t.name) != (t.kind in ("Struct", "Enum")):
            raise ValueError(f"Invalid property type {t}")
        put("B", _KINDS.index(t.kind))
        for arg in t.arguments:
            field_type(arg)
        if t.name:
            name(t.name)

    enums, schemas = source.enum_definitions, source.schemas
    put("I", len(enums))
    for enum in enums:
        name(enum.name)
        put("H", len(enum.entries))
        for value, label in enum.entries:
            put("q", value)
            name(label)
    put("I", len(schemas))
    for schema in schemas:
        name(schema.name)
        name(schema.parent)
        put("HH", schema.slots, len(schema.properties))
        for prop in schema.properties:
            put("HB", prop.index, prop.array_size)
            name(prop.name)
            field_type(prop.type)

    put("4sBI", b"CEXT", 0, 2)
    for tag in (b"PPTH", b"EATR"):
        put("4sI", tag, 0)
        start = len(data)
        put("B", 0)
        for rows in (enums, schemas):
            put("I", len(rows))
            for row in rows:
                if tag == b"PPTH":
                    name(row.package)
                elif rows is enums:
                    put("I", row.flags)
                else:
                    put("BII", row.kind, row.flags, len(row.properties))
                    for prop in row.properties:
                        put("Q", prop.flags)
        struct.pack_into("<I", data, start - 4, len(data) - start)

    table = bytearray(struct.pack("<I", len(names)))
    for value in names:
        encoded = value.encode("utf-8")
        table.extend(struct.pack("<H", len(encoded)))
        table.extend(encoded)
    length = len(table) + len(data)
    return struct.pack("<HBiBII", 0x30C4, 4, 0, 0, length, length) + table + data
