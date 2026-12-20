"""Resolve selected Win64 constructor defaults without loading the game."""

import re
import struct

from tools.asset_nav.flow import _ALIASES

from .mapping_exe import instruction_target, instructions, references


def _offsets(ro, base):
    fields = {}
    for ptr in ro.read("Q"*base.count, base.fields):
        name, offset = ro.read("Q42xH", ptr)
        label = ro.name(name)
        if label in ("Type", "PrimaryAssetNameOverride"):
            fields[offset] = label
    if len(fields) != 2:
        raise ValueError("Missing primary asset default fields")
    return fields


def _initializer(func, entry):
    # UHT can return on a null object, otherwise forwarding the object
    # and FObjectInitializer to the actual constructor with a tail jump.
    if (len(entry) >= 7 and entry[0][2:] == ("mov", "rax, qword ptr [rcx]")
            and entry[1][2:] == ("test", "rax, rax")
            and entry[2][2:] == ("je", hex(entry[6][0]))
            and entry[3][2:] == ("mov", "rdx, rcx") and entry[4][2:] == ("mov", "rcx, rax")
            and entry[5][2] == "jmp" and entry[5][3].startswith("0x") and entry[6][2] == "ret"):
        return int(entry[5][3], 16)
    for _, _, op, arg in entry:
        if op == "jne" and arg.startswith("0x"):
            return int(arg, 16)
        if op in ("ret", "je", "call"):
            break
    return func


def _constructor(image, func):
    # The last function argument loaded before GetPrivateStaticClassBody
    # is the UHT object initializer. A tiny thunk can tail-call the base.
    targets = [r for r in references(image, func) if image.code.contains(r)]
    if not targets:
        raise ValueError("Missing native class initializer")
    func = _initializer(targets[-1], list(image.instructions(targets[-1], 24)))
    rows = list(instructions(image, func))
    if not any(op == "call" for _, _, op, _ in rows):
        raise ValueError("Unrecognized native class initializer")
    return rows


def _object_register(rows, name):
    # The vtable store identifies the object register. Ignore stack arguments.
    owners = {m[1] for _, _, op, arg in rows if op == "mov"
              and (m := re.fullmatch(r"qword ptr \[(rbx|rdi|rsi|r1[2-5])\], rax", arg))}
    if len(owners) != 1:
        raise ValueError(f"Cannot identify native object in {name}")
    return owners.pop()


def _stores(image, func, offsets, name):
    rows = _constructor(image, func)
    owner = _object_register(rows, name)
    for i, (_, _, op, arg) in enumerate(rows):
        m = re.fullmatch(r"qword ptr \[" + owner + r" \+ (0x\w+)\], (\w+)", arg)
        if not m or int(m[1], 16) not in offsets:
            continue
        field = offsets[int(m[1], 16)]
        reg = m[2]
        short = "e" + reg[1:] if reg in ("rdi", "rax", "rbx", "rsi", "rdx") else reg + "d"
        if name == "VoyageBaseDataAsset" and any(
                ins == "xor" and args in (f"{reg}, {reg}", f"{short}, {short}")
                for _, _, ins, args in rows[max(0, i-5):i]):
            yield field, None
        elif (op == "mov" and rows[i-1][2] == "mov" and rows[i-1][3].startswith(reg + ", qword ptr [rip ")
              and (source := instruction_target(rows[i-1]))):
            yield field, source
        else:
            raise ValueError(f"Unrecognized initializer for {name}.{field}")


def _names(image, slots):
    # Global FName initializers bind a wide literal and its destination.
    result = {}
    for match in re.finditer(rb"\x48\x8d\x15....\x48\x8d\x0d....\xe9", image.code.data, re.S):
        slot = image.relative(match.start() + 10)
        if slot not in slots:
            continue
        value = image.ro.name(image.relative(match.start() + 3), True)
        if not value or not value.isidentifier() or slot in result:
            raise ValueError("Ambiguous native primary asset name")
        result[slot] = value
    if result.keys() != slots:
        raise ValueError(f"Unresolved primary asset defaults: {len(slots - result.keys())}")
    return result


def read_defaults(image, native, classes):
    base = "VoyageBaseDataAsset"
    offsets = _offsets(image.ro, classes[base][1])
    assignments = {}
    for name in native.classes:
        if any(s.name == base for s in native.lineage(name)):
            assignments[name] = dict(_stores(image, classes[name][0], offsets, name))
    if assignments[base] != {"Type": None, "PrimaryAssetNameOverride": None}:
        raise ValueError("Changed VoyageBaseDataAsset default initialization")
    names = _names(image, {v for row in assignments.values() for v in row.values() if v is not None})
    names[None] = "None"
    defaults = {}
    for name in sorted(assignments):
        values = {}
        for ancestor in native.lineage(name):
            for key, slot in assignments.get(ancestor.name, {}).items():
                values.setdefault(key, names[slot])
        defaults[name] = dict(Type=dict(Name=values["Type"]), PrimaryAssetNameOverride=values["PrimaryAssetNameOverride"])
    return defaults


_WIDTHS = {"byte": 1, "word": 2, "dword": 4, "qword": 8, "xmmword": 16, "ymmword": 32}
_VECTOR_MOVES = {"movups", "movaps", "movdqa", "movdqu"}


def _vector_literal(image, rows, index, register, key):
    # Only follow an intact 128-bit load from read-only data. The compiler
    # can interleave independent immediate stores to other fields.
    for row in reversed(rows[:index]):
        op, args = row[2:]
        if op == "mov" and re.fullmatch(r"\w+ ptr \[.+\], -?(0x[\da-f]+|\d+)", args):
            continue
        if op in _VECTOR_MOVES and args.startswith(register + ", xmmword ptr [rip "):
            source = instruction_target(row)
            if source and image.ro.contains(source, 16):
                return image.ro.read("16s", source)[0]
        break
    raise ValueError(f"Unresolved native vector literal for {key}")


def _null_exit(rows, index, register):
    # A null object produces no instance. Only skip a guard on the actual
    # object register whose destination is a plain stack unwind and return.
    if index < 2 or rows[index][2] != "je" or rows[index-1][2:] != ("test", f"{register}, {register}"):
        return False
    if rows[index-2][2:] != ("mov", f"{register}, qword ptr [rcx]"):
        return False
    for start in range(index + 1, len(rows)):
        if hex(rows[start][0]) == rows[index][3]:
            return rows[-1][2] == "ret" and all(
                op == "pop" or (op == "add" and args.startswith("rsp, "))
                for _, _, op, args in rows[start:-1])
    return False


def _zero_store(rows, index, source):
    # MSVC often clears a register once and stores several widths of zero.
    # Only cross stores and independent register writes, never a call or branch.
    match = re.fullmatch(r"(?:r|e)?(ax|bx|cx|dx|di|si|bp)", source)
    if not match:
        return False
    base = match[1]
    aliases = {base, "e" + base, "r" + base}
    for _, _, op, args in reversed(rows[:index]):
        dest = args.partition(",")[0]
        if op == "mov" and " ptr [" in dest:
            continue
        if op not in ("mov", "lea", "xor") or not re.fullmatch(r"[re]?(ax|bx|cx|dx|di|si|bp)", dest):
            return False
        if dest in aliases:
            return op == "xor" and dest != base and args == f"{dest}, {dest}"
    return False


def _constant(rows, register, offset, size, key, *, inherited=False, image=None):
    """Accept a unique, unconditional constant store covering the whole field."""
    target = re.compile(r"(\w+) ptr \[" + register + r"(?: \+ (0x[\da-f]+|\d+))?\], (.+)")
    result = None
    straight = True
    bound = False
    for index, (_, _, op, args) in enumerate(rows):
        # The saved register may be reused later in the constructor. Once it
        # loses the object, a matching offset no longer identifies our field.
        dst, _, src = args.partition(", ")
        if op == "mov" and dst == f"qword ptr [{register}]" and src == "rax":
            bound = True
        if op not in ("cmp", "test", "push") and _ALIASES.get(dst, dst) == register:
            if not bound and op == "mov" and dst == register and src in ("rcx", "qword ptr [rcx]"):
                bound = True
            else:
                straight = False
        if op in ("xchg", "xadd") and _ALIASES.get(src, src) == register:
            straight = False
        # Both arms must rejoin immediately after a single optional call.
        if (op in ("je", "jne") and index + 2 < len(rows) and rows[index + 1][2] == "call"
                and args == hex(rows[index + 2][0])):
            continue
        if op.startswith(("j", "ret")) and not _null_exit(rows, index, register):
            straight = False
        match = target.fullmatch(args)
        if not match or op in ("cmp", "test"):
            continue
        width = _WIDTHS[match[1]]
        start = offset - int(match[2] or "0", 0)
        if start >= width or start + size <= 0:
            continue
        if not straight or result is not None or start < 0 or start + size > width:
            raise ValueError(f"Unsupported or ambiguous native initialization of {key}")
        if op == "mov" and re.fullmatch(r"-?(0x[\da-f]+|\d+)", match[3]):
            bits = int(match[3], 0) % (1 << (8 * width))
            raw = bits.to_bytes(width, "little")
        elif op == "mov" and _zero_store(rows, index, match[3]):
            raw = bytes(width)
        elif (image is not None and op in _VECTOR_MOVES
              and width == 16 and re.fullmatch(r"xmm\d+", match[3])):
            raw = _vector_literal(image, rows, index, match[3], key)
        else:
            raise ValueError(f"Unsupported native store for {key}")
        result = raw[start:start + size]
    if result is None and not inherited:
        raise ValueError(f"Missing native initialization of {key}")
    return result


def _offsets_for(image, registration, schema, roots):
    from tools.asset_nav.native_fields import _layout
    from .mapping_exe import TAGS

    offsets = {}
    for ptr in image.ro.read(f"{registration.count}Q", registration.fields):
        label, tag, extent, offset = image.ro.read("Q16xB23xHH", ptr)
        name = image.ro.name(label)
        if name not in roots:
            continue
        prop = schema.properties[name]
        if prop.type.kind == "Struct" and TAGS[tag & 63] == "Struct" and offset:
            location = offset
        elif (layout := _layout(image, ptr, tag, offset, prop)) and layout[2] is None:
            location = layout[0]
        else:
            raise ValueError(f"Unsupported field layout: {schema.name}.{name}")
        if name in offsets or extent != 1:
            raise ValueError(f"Ambiguous registration: {schema.name}.{name}")
        offsets[name] = location
    if offsets.keys() != roots:
        raise ValueError(f"Missing registrations for {schema.name}: {roots - offsets.keys()}")
    return offsets


def read_native_defaults(image, native, classes):
    from .editor_reflection import value_layouts
    from .native_defaults import FIELDS, is_color, resolve, validate

    # Resolve embedded layouts once for all requested classes.
    roots = {owner: {path.split(".")[0] for path in paths} for owner, paths in FIELDS.items()}
    types = (native.classes[owner].properties[key].type for owner, keys in roots.items() for key in keys)
    layouts = value_layouts(image, native, {t.name for t in types if t.kind == "Struct"})
    values = {}
    for owner, paths in FIELDS.items():
        func, registration = classes[owner]
        schema = native.classes[owner]
        rows = _constructor(image, func)
        register = _object_register(rows, owner)
        offsets = _offsets_for(image, registration, schema, roots[owner])
        # A generated child will inherit the same editor values. Stop for
        # review if a native subclass starts overriding one of these fields.
        children = {}
        for name, (child_func, _) in classes.items():
            if name != owner and any(s.name == owner for s in native.lineage(name)):
                child = _constructor(image, child_func)
                children[name] = child, _object_register(child, name)
        values[owner] = {}
        for path in paths:
            key = f"{owner}.{path}"
            leaf, nested = resolve(native, owner, path, layouts=layouts)
            offset = offsets[path.split(".")[0]] + nested
            if is_color(leaf):
                size, _, channels = layouts[leaf.name]
                if size != 16 or channels != dict(R=0, G=4, B=8, A=12):
                    raise ValueError(f"Unexpected FLinearColor layout for {key}")
            elif leaf.kind in ("Bool", "Enum", "Float"):
                size = 4 if leaf.kind == "Float" else 1
            else:
                raise ValueError(f"Unsupported native field: {key} ({leaf})")
            raw = _constant(rows, register, offset, size, key, image=image)
            for name, (child, reg) in children.items():
                override = _constant(child, reg, offset, size, f"{name}.{path}", inherited=True, image=image)
                if override is not None and override != raw:
                    raise ValueError(f"{name} overrides the native default for {key}")
            if is_color(leaf):
                value = list(struct.unpack("<4f", raw))
            elif leaf.kind == "Float":
                value, = struct.unpack("<f", raw)
            elif leaf.kind == "Enum":
                value = native.enums[leaf.name].get(raw[0])
            elif raw[0] in (0, 1):
                value = bool(raw[0])
            else:
                raise ValueError(f"Invalid native bool: {key}")
            values[owner][path] = value
    return validate(values, native)
