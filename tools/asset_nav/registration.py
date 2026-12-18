"""Read UE 5.8 Win64 reflected declarations from the shipping image's data tables.

Layouts follow UObjectBase.h (compiled-in registrations), UObjectGlobals.h
(UECodeGen_Private) and Class.h (FClassFunctionLinkInfo). Never execute the image.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
import struct


class UnsupportedRegistration(ValueError):
    """The image does not establish the expected registration layout."""


@dataclass(frozen=True)
class _Section:
    base: int
    end: int
    data: bytes

    def contains(self, address, size=1):
        return self.base <= address and address + size <= self.base + len(self.data)

    def read(self, fmt, address):
        if not self.contains(address, struct.calcsize("<" + fmt)):
            raise UnsupportedRegistration("Registration record outside section")
        return struct.unpack_from("<" + fmt, self.data, address - self.base)

    def name(self, address, wide=False):
        if not self.contains(address):
            return None
        start = address - self.base
        raw = self.data[start:start + (2048 if wide else 1024)]
        if wide:
            text = raw.decode("utf-16-le", errors="replace")
            return text.partition("\0")[0] if "\0" in text else None
        value, end, _ = raw.partition(b"\0")
        if end and value and value.isascii() and value.decode().isprintable():
            return value.decode()


def _sections(path):
    with path.open("rb") as file:
        def take(offset, fmt):
            file.seek(offset)
            size = struct.calcsize("<" + fmt)
            data = file.read(size)
            if len(data) != size:
                raise UnsupportedRegistration("Truncated PE header")
            return struct.unpack("<" + fmt, data)

        pe, = take(60, "I")
        magic, machine, count, optional = take(pe, "4sHH12xH")
        kind, base = take(pe + 24, "H22xQ")
        if (magic, machine, kind) != (b"PE\0\0", 0x8664, 0x20B) or count > 96 or optional < 32:
            raise UnsupportedRegistration("Expected a Win64 PE32+ executable")
        sections = {}
        for i in range(count):
            name, size, rva, raw, offset = take(pe + 24 + optional + i * 40, "8sIIII")
            name = name.rstrip(b"\0")
            if name not in (b".text", b".rdata", b".data"):
                continue
            length = min(size, raw) if name != b".text" else 0
            if name in sections or length > 256 * 1024 * 1024 or not size:
                raise UnsupportedRegistration("Unexpected PE section layout")
            file.seek(offset)
            data = file.read(length)
            if len(data) != length:
                raise UnsupportedRegistration("Truncated registration data")
            sections[name] = _Section(base + rva, base + rva + size, data)
        if len(sections) != 3:
            raise UnsupportedRegistration("Missing Win64 registration sections")
        return sections[b".text"], sections[b".rdata"], sections[b".data"]


def _reflected(cpp):
    return cpp[1:].removeprefix("DEPRECATED_")


def _registrations(code, ro, rw, mappings):
    # Both class descriptors and function descriptors refer to the same
    # registration function. Match pointers, never adjacent strings.
    owners, types, links = {}, {}, defaultdict(list)
    classes = mappings.classes
    data = ro.data
    for offset in range(0, len(data) - 63, 8):
        ctor, = struct.unpack_from("<Q", data, offset)
        if not code.base <= ctor < code.end:
            continue
        second, third, fourth = struct.unpack_from("<3Q", data, offset + 8)
        if rw.base <= third < rw.end and ro.contains(second):
            name = ro.name(second, wide=True)
            if name and name[0] in "UAI" and _reflected(name) in classes:
                if ctor in owners and owners[ctor] != name:
                    raise UnsupportedRegistration("Conflicting registered class names")
                owners[ctor] = name
                types[ctor] = _reflected(name)
            elif name in mappings.enums:
                types[ctor] = name
        # FStructRegisterCompiledInInfo has an additional C++ ops callback.
        if rw.base <= fourth < rw.end and ro.contains(third) and (
                not second or code.base <= second < code.end):
            name = ro.name(third, wide=True)
            if name in mappings.types and name not in classes:
                types[ctor] = name
        if not (ro.contains(third) and rw.contains(fourth)):
            continue
        funcs, props, interfaces, bits = struct.unpack_from("<3QI", data, offset + 32)
        nfunc = (bits >> 4) & 2047
        if ((bits & 15) in (1, 2) and nfunc and ro.contains(funcs, 16 * nfunc)
                and bool(props) == bool((bits >> 15) & 2047) and bool(interfaces) == bool(bits >> 26)):
            links[ctor].append((funcs, nfunc, props, (bits >> 15) & 2047))
    if not owners or len({_reflected(n) for n in owners.values()}) != len(owners):
        raise UnsupportedRegistration("Missing or ambiguous compiled-in class registrations")
    return owners, types, links


# EPropertyGenFlags, distinct from the USMAP property tags.
_KINDS = """Byte Int8 Int16 Int Int64 UInt16 UInt32 UInt64 - - Float Double Bool
SoftClass WeakObject LazyObject SoftObject Class Object Interface Name Str Array
Map Set Struct Delegate InlineMulticastDelegate SparseMulticastDelegate Text Enum
FieldPath LargeWorldCoordinatesReal Optional""".split()
_NAMED = {"Byte", "SoftClass", "WeakObject", "LazyObject", "SoftObject", "Class",
          "Object", "Interface", "Struct", "Enum"}


def _signature(ro, props, count, types):
    # UHT emits inner descriptors before the container. ConstructFProperty
    # consumes them backwards (map key, then value). Only CPF_Parm rows
    # represent actual arguments or the return value.
    stack, params, result = [], [], None
    partial = False
    for i in range(count):
        ptr, = ro.read("Q", props + 8 * i)
        field, flags, tag, extent = ro.read("Q8xQB23xH", ptr)
        tag &= 0x3F
        name = ro.name(field)
        if not name or tag >= len(_KINDS) or _KINDS[tag] == "-":
            raise UnsupportedRegistration("Unrecognized reflected parameter")
        kind = _KINDS[tag]
        args = []
        if kind in _NAMED:
            type_ptr, = ro.read("Q", ptr + (64 if kind == "Class" else 56))
            if type_ptr or kind != "Byte":
                args.append(types.get(type_ptr, "?"))
                partial |= type_ptr not in types
        elif "Delegate" in kind or kind == "FieldPath":
            partial = True
        arity = {"Array": 1, "Set": 1, "Map": 2, "Enum": 1, "Optional": 1}.get(kind, 0)
        if len(stack) < arity:
            raise UnsupportedRegistration("Missing container element descriptor")
        args.extend(stack.pop() for _ in range(arity))
        label = kind + ("<" + ", ".join(args) + ">" if args else "")
        if not flags & 0x80:
            stack.append(label)
            continue
        if stack:
            raise UnsupportedRegistration("Unpaired parameter descriptors")
        item = dict(name=name, type=label, const=bool(flags & 2), out=bool(flags & 0x100),
                    reference=bool(flags & 0x8000000))
        if extent > 1:
            item["arraySize"] = extent
        if flags & 0x400:
            if result is not None:
                raise UnsupportedRegistration("Duplicate return parameter")
            result = label
        else:
            params.append(item)
    if stack:
        raise UnsupportedRegistration("Dangling property descriptors")
    return dict(parameters=params, returnType=result or "void", signature="partial" if partial else "decoded")


def _functions(code, ro, rw, owners, types, links):
    wanted = {}
    for ctor, tables in links.items():
        if ctor not in owners or len(tables) != 1:
            continue
        table, count, _, _ = tables[0]
        for i in range(count):
            factory, label = ro.read("QQ", table + i * 16)
            name = ro.name(label)
            if name and code.base <= factory < code.end:
                wanted[ctor, label] = name

    # FFunctionBaseParams in the shipping build uses
    # RF_Public | RF_Transient | RF_MarkAsNative. Require an exact class
    # and name pointer match in its FClassFunctionLinkInfo array.
    records = defaultdict(list)
    pos = 35
    while (pos := rw.data.find(b"\x45\0\0\0", pos + 1)) >= 0:
        start = pos - 36
        if start % 8 or start + 48 > len(rw.data):
            continue
        outer, _, label, array, count, _, _, flags = struct.unpack_from("<4QHHII", rw.data, start)
        key = outer, label
        if key in wanted:
            records[key].append((start, array, count, flags))

    functions = []
    access = {0x20000: "public", 0x40000: "private", 0x80000: "protected"}
    for key, name in wanted.items():
        if len(records[key]) != 1:
            continue
        offset, array, count, flags = records[key][0]
        visibility = access.get(flags & 0xE0000)
        if not visibility or bool(count) != bool(array) or (count and not ro.contains(array, count * 8)):
            continue
        try:
            sig = _signature(ro, array, count, types)
        except UnsupportedRegistration as exc:
            sig = dict(signature="unavailable", reason=str(exc))
        functions.append(dict(owner=_reflected(owners[key[0]]), name=name, access=visibility,
                              native=bool(flags & 0x400), static=bool(flags & 0x2000),
                              blueprintCallable=bool(flags & 0x4000000), flags=hex(flags),
                              dataSectionOffset=hex(offset), **sig))
    if not functions:
        raise UnsupportedRegistration("No corroborated UE 5.8 function registrations")
    return functions, dict(linkedNames=len(wanted), unmatchedLinks=len(wanted) - len(functions),
                           signatures=dict(Counter(f["signature"] for f in functions)))


def property_tables(ro, owners, links, classes):
    """Accept only one registration table per class known to the mapping."""
    for ctor, tables in links.items():
        if ctor not in owners or len(tables) != 1:
            continue
        owner = _reflected(owners[ctor])
        properties = classes[owner].properties
        _, _, props, count = tables[0]
        if not count or not ro.contains(props, 8 * count):
            continue
        yield owner, properties, ro.read(f"{count}Q", props)


def _object_fields(ro, owners, links, classes):
    """Read direct object fields and string/name map values on linked classes."""
    for owner, properties, pointers in property_tables(ro, owners, links, classes):
        for i, ptr in enumerate(pointers):
            if not ro.contains(ptr, 52):
                continue
            label, tag, extent, offset = ro.read("Q16xB23xHH", ptr)
            name = ro.name(label)
            if not offset or extent != 1 or name not in properties:
                continue
            typ = str(properties[name].type)
            if typ in ("Map<Str, Object>", "Map<Name, Object>"):
                if tag & 63 != 23 or i < 2:
                    continue
                # The map descriptor follows its value and key descriptors.
                ptr, key = pointers[i-2:i]
                if not ro.contains(key, 52) or not ro.contains(ptr, 52):
                    continue
                key_tag, key_offset = ro.read("B25xH", key + 24)
                value_label, tag, value_offset = ro.read("Q16xB25xH", ptr)
                if (key_tag & 63 != (20 if typ == "Map<Name, Object>" else 21)
                        or key_offset != 0 or value_offset != 1 or ro.name(value_label) != name):
                    continue
            elif typ != "Object":
                continue
            kind = {17: "Class", 18: "Object"}.get(tag & 63)
            target = ptr + (64 if kind == "Class" else 56)
            if kind and ro.contains(target, 8):
                address, = ro.read("Q", target)
                if address in owners:
                    yield owner, name, kind, _reflected(owners[address])


def registrations(path, mappings):
    code, ro, rw = _sections(path)
    owners, types, links = _registrations(code, ro, rw, mappings)
    functions, coverage = _functions(code, ro, rw, owners, types, links)
    fields = list(_object_fields(ro, owners, links, mappings.classes))
    return {_reflected(cpp): cpp for cpp in owners.values()}, functions, fields, coverage
