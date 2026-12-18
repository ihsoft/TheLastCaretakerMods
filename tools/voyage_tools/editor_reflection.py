"""Supplement AssetNav's reflected signatures with UE 5.8 editor pin information."""

from collections import defaultdict

from tools.asset_nav import registration
from . import mapping_exe


def _single(rows, key):
    if len(rows) != 1:
        raise ValueError(f"Expected one registered descriptor for {key}, found {len(rows)}")
    return rows[0]


def _returns(image, functions):
    """Preserve CPF_ConstParm and CPF_ReferenceParm on reflected return descriptors."""
    structs = None
    ro, rw = image.ro, image.rw
    for fn in functions:
        if fn.get("returnType") in ("void", None):
            continue
        record = rw.base + int(fn["dataSectionOffset"], 16)
        array, count = rw.read("24xQH", record)
        rows = []
        for ptr in ro.read(f"{count}Q", array):
            flags, tag = ro.read("16xQB", ptr)
            if flags & 0x400:  # CPF_ReturnParm
                rows.append((ptr, flags, tag & 63))
        ptr, flags, tag = _single(rows, fn["name"])
        fn.update(returnConst=bool(flags & 2), returnReference=bool(flags & 0x8000000))
        if fn["returnType"] == "Struct<?>" and registration._KINDS[tag] == "Struct":
            # Some built-in structs lack a compiled-in name at the getter.
            # Use the same unique FStructParams match as the USMAP builder.
            if structs is None:
                _, structs, _ = mapping_exe._descriptors(image)
            getter, = ro.read("56xQ", ptr)
            names = {structs[x] for x in mapping_exe.references(image, getter) if x in structs}
            fn["returnType"] = "Struct<" + _single(list(names), fn["name"]) + ">"


def _delegates(image, mappings, owners, types, links, selected):
    """Resolve a field's actual signature function rather than guessing from its name."""
    ro, rw = image.ro, image.rw
    found = defaultdict(list)
    for owner, fields, pointers in registration.property_tables(ro, owners, links, mappings.classes):
        if owner not in selected:
            continue
        for ptr in pointers:
            label, tag = ro.read("Q16xB", ptr)
            name = ro.name(label)
            if name not in selected[owner] or name not in fields or fields[name].type.kind != "MulticastDelegate":
                continue
            if tag & 63 != registration._KINDS.index("InlineMulticastDelegate"):
                raise ValueError(f"Unsupported delegate storage: {owner}.{name}")
            getter, = ro.read("56xQ", ptr)
            for address in set(mapping_exe.references(image, getter)):
                if not rw.contains(address, 44):
                    continue
                label, array, count, _, flags, function = rw.read("16xQQHHII", address)
                signature = ro.name(label)
                if (flags != 0x45 or not function & 0x10000 or not signature
                        or not signature.endswith("__DelegateSignature") or not ro.contains(array, count * 8)):
                    continue
                spec = registration._signature(ro, array, count, types)
                found[f"{owner}.{name}"].append((signature.removesuffix("__DelegateSignature"), spec))
    return {key: _single(rows, key) for key, rows in found.items()}


def declarations(game, members):
    selected = defaultdict(set)
    for key in members:
        owner, name = key.split(".")
        selected[owner].add(name)
    try:
        pe, decoder = mapping_exe.open_executable(game)
    except ImportError as error:
        raise RuntimeError("Refreshing editor declarations requires pefile and capstone in this Python environment") from error
    try:
        image = mapping_exe.Image(pe, decoder)
        m = game.reflection
        owners, types, links = registration._registrations(image.code, image.ro, image.rw, m)
        functions, _ = registration._functions(image.code, image.ro, image.rw, owners, types, links)
        functions = [f for f in functions if f["owner"] in selected and f["name"] in selected[f["owner"]]]
        _returns(image, functions)
        targets = [row for row in registration._object_fields(image.ro, owners, links, m.classes)
                   if row[0] in selected and row[1] in selected[row[0]]]
        delegates = _delegates(image, m, owners, types, links, selected)
        return functions, targets, delegates
    finally:
        pe.close()
