"""Read UE 5.8 Win64 compiled-in reflection tables, without loading the image."""

from dataclasses import dataclass
from functools import lru_cache
import os
import re
import struct
import sys

from tools.asset_nav.dispatch import Image
from tools.asset_nav.native import EXECUTABLE
from tools.asset_nav.registration import _KINDS, _reflected
from .mapping_attributes import Attributes, Capabilities, COMPUTED, HASH, NO_DTOR
from .paths import REPO
from .reflection import Schema, Properties, Property, PropertyType, EnumDefinition
from .usmap_writer import mapping

TAGS = _KINDS + "VerseValue Utf8Str AnsiStr VerseString VerseCell VerseType VerseLegacyValue".split()
ARITY = {"Array": 1, "Set": 1, "Map": 2, "Enum": 1, "Optional": 1}
ALIASES = {"Class": "Object", "SoftClass": "SoftObject", "InlineMulticastDelegate": "MulticastDelegate",
           "SparseMulticastDelegate": "MulticastDelegate", "LargeWorldCoordinatesReal": "Double"}
RIP_LEA = re.compile(rb"[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d]")


def instruction_target(row):
    address, length, _, args = row
    match = re.search(r"\[rip ([+-]) (0x[0-9a-f]+)\]", args)
    if match:
        return address + length + int(match[1] + match[2], 16)


def instructions(image, func):
    bounds = image.bounds(func)
    if bounds and bounds[0] == func and bounds[1] - func <= 16384:
        yield from image.instructions(func, bounds[1] - func)


def references(image, func):
    for row in instructions(image, func):
        if row[2] == "lea" and (address := instruction_target(row)):
            yield address


def records(section, code):
    # Aligned UECodeGen_Private descriptors begin with a function pointer.
    start, end = code.base, code.end
    data = section.data
    for i, (func,) in enumerate(struct.iter_unpack("<Q", memoryview(data)[:(len(data)-56)//8*8])):
        if start <= func < end:
            yield section.base + 8*i, func, struct.unpack_from("<7Q", data, 8*i + 8)


@dataclass(frozen=True)
class Declaration:
    package: int
    parent: int
    fields: int
    count: int
    flags: int
    ops: int = 0


def _unique(table, key, value):
    if table.setdefault(key, value) != value:
        raise ValueError(f"Ambiguous UE registration for {key}")


def _registrations(image):
    """UObjectBase.h compiled-in names and UObjectGlobals.h FClassParams."""
    ro, rw, code = image.ro, image.rw, image.code
    # Registration records live in the zero-filled tail beyond SizeOfRawData.
    end = rw.base + next(s.Misc_VirtualSize for s in image.pe.sections if s.Name.rstrip(b"\0") == b".data")
    names, classes, struct_names = {}, {}, []
    for _, func, (second, info, deps, methods, fields, interfaces, packed) in records(ro, code):
        if rw.base <= info < end and ro.contains(second):
            name = ro.name(second, True)
            if name and name.isidentifier():
                names[func] = name
        if (not methods and rw.base <= deps < end and ro.contains(info)
                and (not second or code.contains(second))):
            name = ro.name(info, True)
            if name and name.isidentifier():
                struct_names.append((func, name, second))
        if not ro.contains(info) or not rw.contains(deps):
            continue
        count = packed & 15
        nfunc, nprops, ninterfaces = (packed >> 4) & 2047, (packed >> 15) & 2047, (packed >> 26) & 63
        if count != 2 and not (count == 1 and not nprops):
            continue
        if not ((ro.contains(methods, nfunc*16) if nfunc else not methods)
                and (ro.contains(fields, nprops*8) if nprops else not fields)
                and bool(interfaces) == bool(ninterfaces)):
            continue
        deps = rw.read("Q"*count, deps)
        if all(code.contains(dep) for dep in deps):
            _unique(classes, func, Declaration(deps[-1], deps[0] if count == 2 else 0,
                                               fields, nprops, (packed >> 32) | 0x30400000))
    return names, classes, struct_names


def _descriptors(image):
    """Mutable FStructParams and FEnumParams with UE 5.8 object flags 0x45."""
    ro, code = image.ro, image.code
    structs, addresses, enums = {}, {}, {}
    for address, outer, (parent, ops, name, array, layout, flags, _) in records(image.rw, code):
        if parent and not code.contains(parent):
            continue
        if not ro.contains(name):
            continue
        if (flags & 0xffffffff == 0x45 and (not ops or code.contains(ops))
                and layout >> 32 in (1, 2, 4, 8, 16, 32, 64, 128)):
            count = layout & 65535
            if not (ro.contains(array, count*8) and ro.contains(ro.read("Q", array)[0]) if count else not array):
                continue
            label = ro.name(name)
            if label:
                _unique(structs, label, Declaration(outer, parent, array, count, flags >> 32, ops))
                addresses[address] = label
        elif layout & 0xffffffff == 0x45 and ro.contains(ops):
            # For enums the third pointer is NameUTF8, fourth is CppTypeUTF8.
            count = (layout >> 32) & 65535
            label = ro.name(ops)
            if label and (ro.contains(array, count*16) if count else not array):
                _unique(enums, label, Declaration(outer, 0, array, count, (layout >> 48) & 255))
    return structs, addresses, enums


def _capabilities(image, structs):
    # Class.h FStructOpsFakeVTable is constexpr. A deferred UE_IMPLEMENT_STRUCT
    # initializer references both the wide asset name and its operations table.
    ro, code = image.ro, image.code
    caps = {}

    def tables(refs, deferred=False):
        for r in refs:
            if ro.contains(r, 32):
                handlers, prop, refs_mask, traits, handler = ro.read("QQIIQ", r)
                if deferred and not (0 < handlers < 1 << 26 and code.contains(handler)):
                    continue
                if not prop & ~COMPUTED and refs_mask < 256 and traits < 1 << 29:
                    yield Capabilities(prop, traits)

    for name, row in structs.items():
        if row.ops:
            candidates = list(tables(references(image, row.ops)))
            if len(candidates) != 1:
                raise ValueError(f"Unrecognized C++ struct operations for {name}")
            caps[name] = candidates[0]

    deferred = structs.keys() - caps.keys()
    packages = {ro.base + m.start() for m in re.finditer("/Script/".encode("utf-16-le"), ro.data)}
    starts = set()
    for match in RIP_LEA.finditer(code.data):
        if image.relative(match.end()) in packages:
            bounds = image.bounds(code.base + match.start())
            if bounds and bounds[1] - bounds[0] < 1000:
                starts.add(bounds[0])
    for start in starts:
        refs = list(references(image, start))
        labels = [n for r in refs if (n := ro.name(r, True)) in deferred]
        if len(labels) == 1:
            candidates = list(tables(refs, True))
            if len(candidates) == 1:
                _unique(caps, labels[0], candidates[0])
    if not {"Vector", "Transform", "Guid"} <= caps.keys():
        raise ValueError("Missing deferred UE struct registrations")
    return caps


def enum_entries(name, raw, flags, package, used):
    """Enum.cpp SetEnums: retain aliases and suppress duplicate package MAX names."""
    entries = [(v, k.split("::")[-1]) for v, k in raw]
    used.update((package, k.casefold()) for _, k in raw)
    prefix = os.path.commonprefix([k for _, k in raw]).rpartition("_")[0] or name
    key = prefix.split("::")[-1] + "_MAX"
    namespace = raw[0][1].rpartition("::")[0] if raw else ""
    token = (package, ((namespace + "::" if namespace else "") + key).casefold())
    if token not in used and not any(k.casefold() in ("max", key.casefold()) for _, k in entries):
        maximum = max((v for v, _ in entries), default=-1)
        if flags & 1 and entries:
            maximum = 0
            for v, _ in entries:
                if not v & (v - 1):
                    maximum |= v
        entries.append((maximum + 1, key))
        used.add(token)
    return tuple(entries)


def _fields(ro, row, struct_name, enum_names, owner, overrides):
    stack = []
    for pointer in ro.read("Q"*row.count, row.fields) if row.count else ():
        label, flags, tag, extent = ro.read("Q8xQB23xH", pointer)
        name = ro.name(label)
        if not name or not extent or tag & 63 >= len(TAGS):
            raise ValueError(f"Bad reflected property in {owner}")
        kind = TAGS[tag & 63]
        count = ARITY.get(kind, 0)
        if count > len(stack):
            raise ValueError(f"Missing inner descriptors in {owner}.{name}")
        # ConstructFProperty consumes inner declarations backwards, map key first.
        args = tuple(stack.pop()[1] for _ in range(count))
        target = None
        if kind in ("Struct", "Byte", "Enum"):
            func, = ro.read("Q", pointer + 56)
            if kind == "Struct":
                target = struct_name(func)
            elif func or kind == "Enum":
                target = enum_names[func]
                if kind == "Byte":
                    kind, args = "Enum", (PropertyType("Byte"),)
        bits = None
        if kind == "Bool" and not tag & 64:
            bits = HASH | NO_DTOR
        elif kind == "SparseMulticastDelegate":
            bits = NO_DTOR
        stack.append((name, PropertyType(ALIASES.get(kind, kind), target, args), extent, flags, bits))
    fields, index = [], 0
    for name, t, size, flags, bits in stack:
        fields.append(Property(name, t, index, size, flags))
        if bits is not None:
            overrides[(*owner, name)] = bits
        index += size
    return Properties(fields), index


def extract(image):
    ro = image.ro
    names, classes, constructors = _registrations(image)
    structs, addresses, enums = _descriptors(image)
    registered = {f: n for f, n, ops in constructors if n in structs and (not ops or structs[n].ops == ops)}
    enum_names = {f: n for f, n in names.items() if n in enums}
    class_names = {f: _reflected(names[f]) for f in classes if f in names}
    if classes.keys() != class_names.keys() or len(class_names) != len(set(class_names.values())):
        raise ValueError("Missing or ambiguous class registrations")

    @lru_cache(None)
    def struct_name(func):
        if func in registered:
            return registered[func]
        candidates = {addresses[r] for r in references(image, func) if r in addresses}
        if len(candidates) != 1:
            raise ValueError("Unresolved native struct reference")
        return candidates.pop()

    @lru_cache(None)
    def package(func):
        labels = {ro.name(section.read("Q", r)[0]) for r in references(image, func)
                  for section in (ro, image.rw) if section.contains(r, 8)}
        paths = {n for n in labels if n and n.startswith("/Script/")}
        if len(paths) != 1:
            raise ValueError(f"Unresolved script module: {paths}")
        return paths.pop()

    used, definitions = set(), []
    for name in dict.fromkeys([*enum_names.values(), *enums]):
        row = enums[name]
        path = package(row.package)
        raw = []
        for i in range(row.count):
            label, value = ro.read("Qq", row.fields + 16*i)
            raw.append((value, ro.name(label)))
        definitions.append(EnumDefinition(name, enum_entries(name, raw, row.flags, path, used), path, row.flags))

    schemas, overrides = [], {}
    for table, kind in ((structs, 1), (classes, 2)):
        for key, row in table.items():
            name = key if kind == 1 else class_names[key]
            path = package(row.package)
            parent = None
            if row.parent:
                parent = struct_name(row.parent) if kind == 1 else class_names[row.parent]
            fields, slots = _fields(ro, row, struct_name, enum_names, (path, name), overrides)
            schemas.append(Schema(name, parent, fields, slots, path, kind, row.flags))
    # ObjectRedirector.h uses DECLARE_CASTED_CLASS_INTRINSIC instead of UHT.
    if "ObjectRedirector" not in class_names.values():
        schemas.append(Schema("ObjectRedirector", "Object", Properties([]), 0, "/Script/CoreUObject",
                              2, 0x104000a0))
    attrs = Attributes(_capabilities(image, structs))
    native = mapping(attrs.link(schemas, overrides), definitions)
    if len(native.classes) != len(class_names) + int("ObjectRedirector" not in class_names.values()):
        raise ValueError("Disconnected native class hierarchy")
    return native, attrs, {name: (f, classes[f]) for f, name in class_names.items()}


def open_executable(game):
    local = str(REPO / ".tools/energy-inspection-python")
    if local not in sys.path:
        sys.path.append(local)
    import capstone
    import pefile
    return pefile.PE(str(game.root / EXECUTABLE), fast_load=True), capstone.Cs(
        capstone.CS_ARCH_X86, capstone.CS_MODE_64)
