"""Resolve the two VoyageBaseDataAsset FNames from Win64 static class registrations."""

import re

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


def _constructor(image, func):
    # The last function argument loaded before GetPrivateStaticClassBody
    # is the UHT object initializer. A tiny thunk can tail-call the base.
    targets = [r for r in references(image, func) if image.code.contains(r)]
    if not targets:
        raise ValueError("Missing native class initializer")
    func = targets[-1]
    for _, _, op, arg in image.instructions(func, 24):
        if op == "jne" and arg.startswith("0x"):
            func = int(arg, 16)
            break
        if op in ("ret", "je", "call"):
            break
    rows = list(instructions(image, func))
    if not any(op == "call" for _, _, op, _ in rows):
        raise ValueError("Unrecognized primary asset initializer")
    return rows


def _stores(image, func, offsets, name):
    rows = _constructor(image, func)
    # The vtable store identifies the object register. Ignore stack arguments.
    owners = {m[1] for _, _, op, arg in rows if op == "mov"
              and (m := re.fullmatch(r"qword ptr \[(rbx|rdi|rsi|r1[2-5])\], rax", arg))}
    if len(owners) != 1:
        raise ValueError(f"Cannot identify primary asset object in {name}")
    owner = owners.pop()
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
