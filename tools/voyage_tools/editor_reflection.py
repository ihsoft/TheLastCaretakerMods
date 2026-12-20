"""Supplement AssetNav's reflected signatures with UE 5.8 editor pin information."""

from collections import defaultdict
from contextlib import contextmanager
from functools import lru_cache

from tools.asset_nav import native_fields, registration
from . import mapping_exe


def _single(rows, key):
    if len(rows) != 1:
        raise ValueError(f"Expected one registered descriptor for {key}, found {len(rows)}")
    return rows[0]


def _complete_signatures(image, functions):
    """Recover return qualifiers and unnamed built-in struct inputs and results."""
    structs = None
    ro, rw = image.ro, image.rw
    for fn in functions:
        if not fn.get("returnType"):
            continue
        record = rw.base + int(fn["dataSectionOffset"], 16)
        array, count = rw.read("24xQH", record)
        params = {p["name"]: p for p in fn["parameters"]}
        returns = []
        recovered = False
        for ptr in ro.read(f"{count}Q", array) if count else ():
            label, flags, tag = ro.read("Q8xQB", ptr)
            if not flags & 0x80:  # CPF_Parm, skip container element descriptors
                continue
            if flags & 0x400:  # CPF_ReturnParm
                returns.append(flags)
                item, field = fn, "returnType"
            else:
                item, field = params[ro.name(label)], "type"
            if item[field] == "Struct<?>" and registration._KINDS[tag & 63] == "Struct":
                # Some built-in structs lack a compiled-in name at the getter.
                # Use the same unique FStructParams match as the USMAP builder.
                if structs is None:
                    _, structs, _ = mapping_exe._descriptors(image)
                getter, = ro.read("56xQ", ptr)
                names = {structs[x] for x in mapping_exe.references(image, getter) if x in structs}
                item[field] = "Struct<" + _single(list(names), fn["name"]) + ">"
                recovered = True
        if recovered and fn.get("signature") == "partial":
            # A resolved struct does not complete another unnamed type or
            # a delegate/field path whose signature is still unavailable.
            types = [fn["returnType"], *(arg["type"] for arg in fn["parameters"])]
            if not any(mark in t for t in types for mark in ("?", "Delegate", "FieldPath")):
                fn["signature"] = "decoded"
        if fn["returnType"] != "void":
            flags = _single(returns, fn["name"])
            fn.update(returnConst=bool(flags & 2), returnReference=bool(flags & 0x8000000))


def _delegates(image, mappings, owners, types, links, selected):
    """Resolve a field's actual signature function rather than guessing from its name."""
    ro, rw = image.ro, image.rw
    found = defaultdict(list)
    def tables():
        yield from registration.property_tables(ro, owners, links, mappings.classes)
        structs = [name for name, fields in selected.items() if name not in mappings.classes
                   and any(p.type.kind == "Delegate" and p.name in fields for p in mappings.types[name].properties)]
        if structs:
            descriptors, _, _ = mapping_exe._descriptors(image)
            for name in structs:
                row = descriptors[name]
                yield name, mappings.types[name].properties, ro.read(f"{row.count}Q", row.fields)

    for owner, fields, pointers in tables():
        if owner not in selected:
            continue
        for ptr in pointers:
            label, tag = ro.read("Q16xB", ptr)
            name = ro.name(label)
            if name not in selected[owner] or name not in fields:
                continue
            storage = {"Delegate": "Delegate", "MulticastDelegate": "InlineMulticastDelegate"}.get(fields[name].type.kind)
            if storage is None:
                continue
            if tag & 63 != registration._KINDS.index(storage):
                raise ValueError(f"Unsupported delegate storage: {owner}.{name}")
            getter, = ro.read("56xQ", ptr)
            for address in set(mapping_exe.references(image, getter)):
                if not rw.contains(address, 44):
                    continue
                label, array, count, _, flags, function = rw.read("16xQQHHII", address)
                signature = ro.name(label)
                # UHT omits the property table for a parameterless void delegate.
                signature_flag = 0x10000 if storage == "InlineMulticastDelegate" else 0x100000
                if (flags != 0x45 or not function & signature_flag or not signature
                        or not signature.endswith("__DelegateSignature")
                        or not (array == count == 0 or count and ro.contains(array, count * 8))):
                    continue
                spec = registration._signature(ro, array, count, types)
                found[f"{owner}.{name}"].append((signature.removesuffix("__DelegateSignature"), spec))
    return {key: _single(rows, key) for key, rows in found.items()}


def _property_links(image, owners, links, selected):
    """Include property-only classes without relaxing AssetNav's method checks."""
    missing = {ctor for ctor, cpp in owners.items()
               if ctor not in links and registration._reflected(cpp) in selected}
    if not missing:
        return links
    # The method reader requires a nonempty function table. FClassParams
    # still describes the fields of classes with no local methods.
    names, classes, _ = mapping_exe._registrations(image)
    result = dict(links)
    for ctor in missing:
        row = classes.get(ctor)
        if row and row.count and names.get(ctor) == owners[ctor]:
            result[ctor] = [(0, 0, row.fields, row.count)]
    return result


def _interface_methods(image, mappings, owners, functions, selected):
    """A Blueprint call on a concrete actor can resolve to an inherited native interface."""
    direct = {(f["owner"], f["name"]) for f in functions}
    missing = {(owner, name) for owner, fields in selected.items() if owner in mappings.classes
               for name in fields if name and name not in mappings.types[owner].properties
               and (owner, name) not in direct}
    declared = {name for name in selected if mappings.types[name].parent == "Interface"}
    if not missing and not declared:
        return [], {}
    roots = set(selected) & mappings.classes.keys() if declared else {owner for owner, _ in missing}
    bases = {s.name for owner in roots for s in mappings.lineage(owner)}
    interfaces = defaultdict(set)
    ro, rw = image.ro, image.rw
    for _, ctor, (_, info, deps, _, _, table, packed) in mapping_exe.records(ro, image.code):
        if ctor not in owners or not ro.contains(info) or not rw.contains(deps):
            continue
        cls = registration._reflected(owners[ctor])
        count = (packed >> 26) & 63
        if cls not in bases or not count or packed & 15 != 2:
            continue
        section = ro if ro.contains(table, count * 16) else rw
        if not section.contains(table, count * 16):
            continue
        for i in range(count):
            getter, = section.read("Q", table + 16 * i)
            if getter in owners:
                interface = registration._reflected(owners[getter])
                if mappings.classes[interface].parent == "Interface":
                    interfaces[cls].add(interface)
    inherited = [dict(fn, owner=owner, interface=fn["owner"]) for owner, name in sorted(missing)
                 for fn in functions if fn["name"] == name and
                 any(fn["owner"] in interfaces[s.name] for s in mappings.lineage(owner))]
    return inherited, {name: kinds & declared for name, kinds in interfaces.items() if kinds & declared}


def value_layouts(image, mappings, structs):
    """Read embedded struct offsets without rebuilding the class registration index."""
    return _value_fields(image, mappings, None, {}, structs)[1]


def _value_fields(image, mappings, owners, links, selected):
    """Recover native value layouts and object types omitted by USMAP."""
    ro = image.ro
    layouts, targets = {}, []
    pending = {n for n in selected if n in mappings.types and n not in mappings.classes}
    if pending:
        structs, addresses, _ = mapping_exe._descriptors(image)
        sizes = {name: image.rw.read("HHI", addr + 40)[1:] for addr, name in addresses.items()}

    def references(owner, field, stack):
        if owners is None:
            return
        for kind, ptr in stack:
            if kind not in ("Object", "Class", "WeakObject", "SoftObject", "SoftClass"):
                continue
            ctor, = ro.read("Q", ptr + (64 if kind == "Class" else 56))
            if ctor not in owners:
                raise ValueError(f"Unknown registered object type for {owner}.{field}")
            targets.append((owner, field, kind, registration._reflected(owners[ctor])))

    def fields(pointers):
        stack = []
        for ptr in pointers:
            label, tag, offset = ro.read("Q16xB25xH", ptr)
            kind = mapping_exe.TAGS[tag & 63]
            children = [stack.pop() for _ in range(mapping_exe.ARITY.get(kind, 0))]
            stack.append((ro.name(label), offset, tag, [(kind, ptr)] + [
                part for child in children for part in child[3]]))
        return stack

    for owner, props, pointers in registration.property_tables(ro, owners, links, mappings.classes):
        if owner not in selected:
            continue
        nested = {key for key in selected[owner] if key in props and
                  props[key].type.kind in ("Array", "Set", "Map", "WeakObject", "SoftObject")}
        if nested:
            for key, _, _, parts in fields(pointers):
                if key in nested:
                    references(owner, key, parts)

    while pending:
        owner = pending.pop()
        if owner in layouts:
            continue
        row = structs[owner]
        schema = mappings.types[owner]
        offsets = {}
        for key, offset, tag, parts in fields(ro.read(f"{row.count}Q", row.fields)):
            if key not in schema.properties:
                raise ValueError(f"Unexpected registered field: {owner}.{key}")
            if parts[0][0] == "Bool":
                layout = native_fields._boolean(image, parts[0][1], tag & 64)
                # AssetNav excludes offset zero for UObject members. A native
                # value struct can start with a full byte bool at offset zero.
                if not layout and not offsets and tag & 64:
                    width, outer, setter = ro.read("HH2xQ", parts[0][1] + 50)
                    if width == 1 and outer == sizes[owner][0] and setter and image.code.contains(setter, 4):
                        if image.code.read("4s", setter)[0] == b"\xc6\x01\x01\xc3":  # mov byte ptr [rcx],1; ret
                            layout = (0, 1, None)
                if not layout or layout[2] is not None:
                    raise ValueError(f"Unsupported bool layout: {owner}.{key}")
                offset = layout[0]
            offsets[key] = offset
            references(owner, key, parts)
            t = schema.properties[key].type
            for child in (t, *t.arguments):
                if child.kind == "Struct" and mappings.types[child.name].package == "/Script/Voyage":
                    pending.add(child.name)
        if list(offsets) != [p.name for p in schema.properties]:
            raise ValueError(f"Registered field order differs from USMAP: {owner}")
        layouts[owner] = (*sizes[owner], offsets)
    return targets, layouts


@contextmanager
def _registrations(game):
    try:
        pe, decoder = mapping_exe.open_executable(game)
    except ImportError as error:
        raise RuntimeError("Refreshing editor declarations requires pefile and capstone in this Python environment") from error
    try:
        image = mapping_exe.Image(pe, decoder)
        yield image, *registration._registrations(image.code, image.ro, image.rw, game.reflection)
    finally:
        pe.close()


def _direct_objects(image, mappings, owners, links, selected):
    for row in registration._object_fields(image.ro, owners, links, mappings.classes):
        owner, field, _, _ = row
        if (owner in selected and field in selected[owner]
                and mappings.types[owner].properties[field].type.kind == "Object"):
            yield row


@lru_cache(maxsize=1)
def instanced_targets(game):
    """Index direct owned objects once per game snapshot, including nested owners."""
    m = game.reflection
    selected = {name: fields for name, schema in m.classes.items() if schema.package == "/Script/Voyage"
                and (fields := {p.name for p in schema.properties if p.instanced and p.type.kind == "Object"})}
    with _registrations(game) as (image, owners, _, links):
        links = _property_links(image, owners, links, selected)
        return tuple(_direct_objects(image, m, owners, links, selected))


def declarations(game, members):
    selected = defaultdict(set)
    for key in members:
        owner, _, name = key.partition(".")
        selected[owner].add(name)
    m = game.reflection
    with _registrations(game) as (image, owners, types, links):
        functions, _ = registration._functions(image.code, image.ro, image.rw, owners, types, links)
        inherited, interfaces = _interface_methods(image, m, owners, functions, selected)
        functions += inherited
        functions = [f for f in functions if f["owner"] in selected and f["name"] in selected[f["owner"]]]
        _complete_signatures(image, functions)
        links = _property_links(image, owners, links, selected)
        targets, layouts = _value_fields(image, m, owners, links, selected)
        targets.extend(_direct_objects(image, m, owners, links, selected))
        delegates = _delegates(image, m, owners, types, links, selected)
        return functions, targets, delegates, layouts, interfaces
