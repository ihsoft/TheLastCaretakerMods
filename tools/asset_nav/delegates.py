"""Index Win64 dynamic multicast delegate operations with local source evidence."""

from collections import Counter, defaultdict
import re
import struct

from .flow import Flow, INPUTS, PRESERVED, Value, input_field


# Load callback literal, construct FName, pass member address, receiver and
# name to a helper. Require the decoded sequence at an instruction boundary.
_SITE = re.compile(rb"\x48\x8d\x15....\x48\x8d(?:\x4c\x24.|\x4d.)\xe8...."
                   rb"(?:[\x48\x49]\x8d(?:[\x88-\x8f]....|[\x48-\x4f].)|"
                   rb"[\x48\x49]\x8b[\xd0-\xd7]|\x4c\x8b\x00){3}\xe8....", re.S)


def _operation(rows):
    # AddUnique looks up the pair, skips the append on a hit and stores
    # both halves of the 16-byte delegate. Remove matches name and object
    # before moving the last pair and decrementing the invocation count.
    ops = [row[2:] for row in rows]
    for i, item in enumerate(ops):
        if item == ("cmp", "eax, -1") and i and ops[i-1][0] == "call" and i+3 < len(ops):
            branch, arg = ops[i+1]
            if branch != "jne" or not arg.startswith("0x"):
                continue
            block = [row[2:] for row in rows[i+2:] if row[0] < int(arg, 16)]
            if (block[:2] == [("mov", "eax, dword ptr [rdi + 8]"), ("lea", "r8, [rdi + 0xc]")]
                    and ("lea", "ecx, [rax + 1]") in block
                    and ("mov", "dword ptr [rdi + 8], ecx") in block
                    and ("shl", "rdx, 4") in block
                    and ("mov", "qword ptr [rdx], rax") in block
                    and block[-1] == ("mov", "qword ptr [rdx + 8], rax")):
                return "addUnique"
    required = [("mov", "rbx, r8"), ("mov", "rsi, rdx"), ("mov", "r14, rcx"),
                ("cmp", "qword ptr [rdi + 8], rbx"), ("cmp", "rsi, rax"),
                ("add", "rdi, 0x10"), ("sar", "rdi, 4"), ("dec", "dword ptr [r14 + 8]")]
    remaining = iter(ops)
    if all(step in remaining for step in required):
        return "remove"


def _member_offsets(image, owners, classes):
    # Reconcile FClassParams with the owning registration and USMAP.
    # A serialization slot is never a native byte offset.
    delegates, pointers, weak = defaultdict(set), defaultdict(set), defaultdict(set)
    types = {ctor: next(iter(labels.values()))[0] for ctor, labels in owners.items()}
    ro = image.ro
    for i, (ctor,) in enumerate(struct.iter_unpack("<Q", memoryview(ro.data)[:len(ro.data)//8*8])):
        if ctor not in owners or not ro.contains(ro.base + i*8, 60):
            continue
        labels = owners[ctor]
        owner = next(iter(labels.values()))[0]
        if owner not in classes:
            continue
        funcs, props, _, bits = ro.read("3QI", ro.base + i*8 + 32)
        count, nprops = (bits >> 4) & 2047, (bits >> 15) & 2047
        if not (count and nprops and ro.contains(funcs, count*16) and ro.contains(props, nprops*8)):
            continue
        if not labels.keys() <= {ro.read("Q", funcs + j*16 + 8)[0] for j in range(count)}:
            continue
        for j in range(nprops):
            ptr, = ro.read("Q", props + j*8)
            if not ro.contains(ptr, 64):
                continue
            label, tag, offset, target = ro.read("Q16xB25xH4xQ", ptr)
            if tag & 63 not in (14, 18, 27, 28) or not offset:
                continue
            name = ro.name(label)
            properties = classes[owner].properties
            if name not in properties:
                continue
            kind = properties[name].type.kind
            if tag & 63 == 18 and kind == "Object" and target in types:
                pointers[owner, offset].add((name, types[target]))
            elif tag & 63 == 14 and kind == "WeakObject" and target in types:
                weak[owner, offset].add((name, types[target]))
            elif tag & 63 in (27, 28) and "Multicast" in kind:
                delegates[owner, offset].add(name)
    return tuple({k: next(iter(v)) for k, v in table.items() if len(v) == 1}
                 for table in (delegates, pointers, weak))


def _weak_getter(rows):
    """Win64 FWeakObjectPtr::Get checks both index and serial before returning an object."""
    ops = [r[2:] for r in rows]
    if ops[:2] != [("mov", "r9d, dword ptr [rcx + 4]"), ("test", "r9d, r9d")]:
        return False
    if len(ops) < 12 or ops[2][0] != "je":
        return False
    failure = ops[2][1]
    if ops[3:6] != [("mov", "eax, dword ptr [rcx]"), ("test", "eax, eax"), ("js", failure)]:
        return False
    end = next((i for i, (op, _) in enumerate(ops) if op == "ret"), None)
    if end is None or ops[end-1:end+3] != [("mov", "rax, qword ptr [r8 + 8]"), ("ret", ""),
                                          ("xor", "eax, eax"), ("ret", "")]:
        return False
    serial = [("cmp", "dword ptr [r8 + 0x10], r9d"), ("jne", failure)]
    return hex(rows[end+1][0]) == failure and any(ops[i:i+2] == serial for i in range(6, end-2))


def _weak_resolvers(image, operations):
    # Re-derive the helper from the recognized add path on each build.
    targets = set()
    for address, kind in operations.items():
        if kind != "addUnique":
            continue
        start = int(address, 16)
        _, end = image.bounds(start)
        for _, _, op, arg in image.instructions(start, min(end-start, 512)):
            if op == "call" and arg.startswith("0x"):
                targets.add(arg)
    return {arg for arg in targets if _weak_getter(list(image.instructions(int(arg, 16), 128)))}


def _guard(before, after, source, targets, methods, enums):
    # Only attribute a source when a unique getter target feeds the exact
    # register used to address the delegate and a null result skips the call.
    if len(before) < 4 or source not in PRESERVED:
        return
    call, move, test, branch = before[-4:]
    if (call[2] != "call" or not call[3].startswith("0x") or move[2:] != ("mov", f"{source}, rax")
            or test[2:] != ("test", "rax, rax") or branch[2] != "je"
            or not branch[3].startswith("0x") or int(branch[3], 16) < after):
        return
    keys = targets.get(int(call[3], 16), ())
    if len(keys) != 1:
        return
    owner, name = key = keys[0]
    method = methods[key]
    obj = re.fullmatch(r"Object<(\w+)>", method.get("returnType", ""))
    if not obj:
        return
    result = dict(owner=owner, name=name, resultType=obj[1], condition="non-null")
    params = method.get("parameters", [])
    if (len(params) == 1 and not method.get("static") and len(before) >= 6
            and before[-5][2] == "mov" and re.fullmatch(r"rcx, r\w+", before[-5][3])):
        enum = re.fullmatch(r"Enum<(\w+), Byte>", params[0]["type"])
        value = re.fullmatch(r"dl, (0x[0-9a-f]+|\d+)", before[-6][3])
        if enum and value and before[-6][2] == "mov":
            number = int(value[1], 0)
            result["argument"] = dict(type=enum[1], value=number, name=enums.get(enum[1], {}).get(number))
    return result


def _seeds(image, names):
    """Anchor helpers to a decoded registration sequence and the helper's own body."""
    factories, operations, comparisons = set(), {}, set()
    checked = {}
    for match in _SITE.finditer(image.code.data):
        if image.ro.name(image.relative(match.start() + 3)) not in names:
            continue
        address = image.relative(match.end() - 4)
        if address not in checked:
            span = image.bounds(address)
            if not span or span[0] != address:
                continue
            body = list(image.instructions(address, min(span[1]-address, 512)))
            checked[address] = _operation(body), body
        kind, body = checked[address]
        if not kind:
            continue
        start = image.code.base + match.start()
        span = image.bounds(start)
        if not span or start - span[0] > 16384 or span[1] < start + len(match[0]):
            continue
        rows = list(image.instructions(span[0], start + len(match[0]) - span[0]))[-7:]
        if len(rows) != 7 or rows[0][0] != start or rows[2][2] != "call" or rows[-1][2:] != ("call", hex(address)):
            continue
        factories.add(rows[2][3])
        operations[hex(address)] = kind
        if kind == "remove":
            for i, (_, _, op, arg) in enumerate(body[:-1]):
                if op == "call" and body[i+1][2:] == ("cmp", "rsi, rax"):
                    comparisons.add(arg)
    return operations, factories, comparisons


def _functions(image, operations, comparisons):
    """Direct callers of verified helpers, including inlined pair comparisons."""
    addresses = {int(arg, 16) for arg in operations.keys() | comparisons if arg.startswith("0x")}
    if not addresses:
        return
    covered = 0
    for match in re.finditer(b"\xe8", image.code.data):
        pos = match.start()
        if pos + 5 > len(image.code.data) or image.relative(pos + 1) not in addresses:
            continue
        pc = image.code.base + pos
        span = image.bounds(pc)
        if not span or span[1] <= covered:
            continue
        # A first match can itself be in a chained suffix. Only include
        # preceding code when its unwind range explicitly covers this site.
        while span[0] > image.code.base:
            previous = image.bounds(span[0]-1)
            if not previous or previous[1] < span[1] or span[1] - previous[0] > 65536:
                break
            span = previous
        if span[1] - span[0] <= 65536:
            covered = span[1]
            yield span


def _callback(image, flow, index, factories, names):
    if index < 0 or flow.rows[index][2] != "call" or flow.rows[index][3] not in factories:
        return
    literal = flow.before(index, "rdx")
    if not literal or literal.kind != "literal" or literal.offset:
        return
    pc, size, _, _ = flow.rows[literal.index]
    name = image.ro.name(image.relative(pc + size - 4 - image.code.base))
    if name in names:
        return name, literal.index


def _direct(image, flow, i, factories, names):
    # Require the FName returned by the constructor to feed the third
    # argument. The member address may have been prepared before that call.
    rows = flow.rows
    label = flow.before(i, "r8")
    if not label or label.kind != "load" or label.offset or rows[label.index][3] != "r8, qword ptr [rax]":
        return
    result = flow.before(label.index, "rax")
    if not result or result.kind != "call" or result.offset:
        return
    callback = _callback(image, flow, result.index, factories, names)
    if not callback:
        return
    value = flow.before(i, "rcx")
    receiver = next(((op, arg[5:]) for _, _, op, arg in reversed(rows[result.index+1:i])
                     if arg.startswith("rdx, ")), None)
    if not value or not value.offset or not receiver:
        return
    op, operand = receiver
    if op == "mov" and operand in PRESERVED:
        return callback, value, operand
    if (op == "mov" and operand.startswith("qword ptr [")) or (op == "lea" and operand.startswith("[")):
        return callback, value, operand


def _inline(image, flow, i, factories, names):
    """Validate a name/object search and its matched branch to a count decrement."""
    rows = flow.rows
    if i < 5 or i + 6 >= len(rows):
        return
    check = re.fullmatch(r"(r\w+), rax", rows[i+1][3])
    if not check or rows[i+1][2] != "cmp" or rows[i+2][2] != "je" or check[1] not in PRESERVED:
        return
    iterator = rows[i-1][3].removeprefix("rcx, ")
    if rows[i-1][2:] != ("mov", f"rcx, {iterator}") or rows[i+3][2:] != ("add", f"{iterator}, 0x10"):
        return
    # The iterator's second word is the name. A mismatch must advance
    # the loop, and a match on both values must lead to the erase path.
    compare = next((j for j in range(i-2, max(i-8, -1), -1)
                    if rows[j][2:] == ("cmp", f"qword ptr [{iterator} + 8], rbx")), None)
    if (compare is None or rows[compare+1][2:] != ("jne", hex(rows[i+3][0]))
            or rows[i+5][2:] != ("jne", hex(rows[compare][0]))):
        return
    setup = next((j for j in range(compare-1, max(compare-21, -1), -1) if rows[j][2] == "call"), -1)
    callback = _callback(image, flow, setup, factories, names)
    if not callback:
        return
    prefix = rows[setup+1:compare]
    label = flow.before(compare-1, "rbx")
    if (not label or label.kind != "load" or rows[label.index][3] != "rbx, qword ptr [rax]"
            or flow.before(label.index, "rax") != Value("call", setup)):
        return
    count = next((j for j in range(setup+1, compare) if rows[j][2] == "movsxd"), None)
    if count is None:
        return
    member = re.fullmatch(r"(r\w+), dword ptr \[(r\w+) \+ (0x[0-9a-f]+|\d+)\]", rows[count][3])
    if not member or member[2] not in PRESERVED:
        return
    length, reg, disp = member.groups()
    if not any(r[2:] == ("shl", f"{length}, 4") for r in prefix):
        return
    erase = next((j for j in range(i+6, min(i+96, len(rows))) if hex(rows[j][0]) == rows[i+2][3]), None)
    if (erase is None or rows[erase][2] != "sub" or not rows[erase][3].startswith(iterator + ", ")
            or not any(r[2:] == ("sar", f"{iterator}, 4") for r in rows[erase+1:erase+4])):
        return
    # The erased index must be relative to the same array that the loop
    # traverses. Its data pointer immediately precedes its count.
    root = rows[erase][3].split(", ")[1]
    data_offset = int(disp, 0) - 8
    address = f"[{reg} + {hex(data_offset)}]" if data_offset else f"[{reg}]"
    if (not any(r[2:] == ("mov", f"{root}, qword ptr {address}") for r in prefix)
            or not any(r[2:] == ("mov", f"{iterator}, {root}") for r in prefix)):
        return
    dec = next((j for j in range(erase+2, min(erase+32, len(rows)))
                if rows[j][2:] == ("dec", f"dword ptr [{reg} + {disp}]")), None)
    if dec is None or any(r[2] in ("jmp", "ret") for r in rows[erase:dec]):
        return
    value = flow.before(count, reg)
    if not value:
        value = Value("unknown", count)
    value = Value(value.kind, value.index, value.offset + data_offset)
    if value.offset > 0:
        return callback, value, check[1], (count, reg, data_offset), dec


def _source(image, flow, index, literal, value, targets, methods, mappings):
    # Keep the guarded getter as the strongest local evidence. An earlier
    # instance call can also establish a type without establishing a guard.
    if value.kind == "call" and value.index == literal-4:
        move = flow.rows[literal-3][3].split(", ")[0]
        pc, size, _, _ = flow.rows[index]
        guard = _guard(flow.rows[:literal], pc + size, move, targets, methods, mappings.enums)
        if guard:
            guard.update(kind="return", callRva=image.rva(flow.rows[literal-4][0]),
                         nullCheckRva=image.rva(flow.rows[literal-1][0]))
            return guard
    return flow.source(index, value, targets, methods, image)


def _member(typ, mappings, fields, offset):
    while typ in mappings.classes:
        event = fields.get((typ, offset))
        if event:
            return typ, event
        typ = mappings.classes[typ].parent


def _input_source(keys, methods, index):
    """Only infer Win64 argument positions for unambiguous reflected pointer inputs."""
    if len(keys) != 1:
        return
    owner, name = keys[0]
    method = methods[keys[0]]
    if method.get("signature") != "decoded" or method.get("returnType") not in ("void", "Bool"):
        return  # Avoid hidden result buffers and unknown argument layouts.
    if not method["static"] and index == 0:
        return dict(kind="instance", owner=owner, name=name, receiverType=owner, register="rcx")
    slot = index if method["static"] else index - 1
    params = method["parameters"]
    if slot >= len(params):
        return
    for param in params[:slot+1]:
        typ = re.fullmatch(r"Object<(\w+)>", param["type"])
        if not typ or param["out"] or param["reference"] or "arraySize" in param:
            return
    return dict(kind="parameter", owner=owner, name=name, parameter=params[slot]["name"],
                parameterType=typ[1], register=INPUTS[index])


def _field_source(base, keys, methods, mappings, table, weak):
    origin = _input_source(keys, methods, base.index)
    if not origin:
        return
    typ = origin.get("parameterType") or origin.get("receiverType")
    field = _member(typ, mappings, table, base.offset)
    if field:
        owner, (name, target) = field
        return dict(kind="field", base=origin, fieldOwner=owner, field=name, fieldType=target,
                    fieldOffset=hex(base.offset), fieldKind="WeakObject" if weak else "Object")


def _object_origin(flow, use, local, keys, methods, mappings, resolvers, pointers, weak):
    value = flow.site_origin(use, local)
    if not value:
        return local, None, None
    if value.kind == "input":
        return value, _input_source(keys, methods, value.index), None
    is_weak = value.kind == "call" and flow.rows[value.index][3] in resolvers
    base = input_field(flow.rows, flow.incoming, value, is_weak)
    source = _field_source(base, keys, methods, mappings, weak if is_weak else pointers, is_weak) if base else None
    return value, source, base


def _candidate(classes, mappings, pointers, fields, offset, displacement):
    # Only the callback name suggests the receiver class. Even two matching
    # fields cannot establish the live receiver's identity.
    choices = set()
    for owner in classes:
        source = _member(owner, mappings, pointers, offset)
        if source:
            declaring, (field, target) = source
            event = _member(target, mappings, fields, displacement)
            if event:
                choices.add((owner, declaring, field, target, *event))
    if len(choices) == 1:
        owner, declaring, field, target, event_owner, event_name = choices.pop()
        return dict(callbackOwner=owner, fieldOwner=declaring, field=field, fieldOffset=hex(offset),
                    fieldType=target, eventOwner=event_owner, event=event_name)


def _compatible(left, right):
    # Reject conflicting local evidence even when name and displacement match.
    a, b = (s.get("eventCandidate", s) for s in (left, right))
    for key in ("eventOwner", "event", "fieldOffset", "fieldType"):
        if key in a and key in b and a[key] != b[key]:
            return False
    offsets = {s.get("weakReference", {}).get("receiverFieldOffset") for s in (left, right)}
    if None not in offsets and len(offsets) > 1:
        return False
    x, y = (s.get("source", {}) for s in (left, right))
    return "argument" not in x or "argument" not in y or x["argument"] == y["argument"]


def _counterparts(sites, names):
    """Link unique opposite operations without transferring source or event identity."""
    for name, group in sites.items():
        if len(names[name]) != 1:
            continue
        owner, = names[name]
        by_offset = defaultdict(list)
        for site in group:
            by_offset[site["memberOffset"]].append(site)
        for pair in by_offset.values():
            if len(pair) != 2 or {s["operation"] for s in pair} != {"addUnique", "remove"}:
                continue
            if not _compatible(*pair):
                continue
            first, second = pair
            for site, other in ((first, second), (second, first)):
                hint = dict(callbackOwner=owner, operation=other["operation"], siteRva=other["siteRva"])
                if "event" in other:
                    hint.update(eventOwner=other["eventOwner"], event=other["event"])
                site["counterpartHint"] = hint


def sites(image, owners, methods, targets, mappings):
    fields, pointers, weak = _member_offsets(image, owners, mappings.classes)
    names = defaultdict(set)
    for owner, name in methods:
        names[name].add(owner)
    operations, factories, comparisons = _seeds(image, names)
    resolvers = _weak_resolvers(image, operations)
    candidates, direct = defaultdict(list), Counter()
    seen = set()
    for start, end in _functions(image, operations, comparisons):
        rows = list(image.instructions(start, end-start))
        if not rows:
            continue
        flow = Flow(rows, complete=rows[-1][0] + rows[-1][1] == end)
        keys = targets.get(start, ())
        for i, (pc, _, op, arg) in enumerate(rows):
            if op != "call":
                continue
            if arg in operations:
                direct[operations[arg]] += 1
                match = _direct(image, flow, i, factories, names)
                if not match:
                    continue
                (name, literal), value, receiver = match
                use = (i, "rcx", 0)
                site = dict(operation=operations[arg], helperRva=image.rva(int(arg, 16)),
                            siteRva=image.rva(pc), form="direct")
            elif arg in comparisons:
                match = _inline(image, flow, i, factories, names)
                if not match:
                    continue
                (name, literal), value, receiver, use, dec = match
                site = dict(operation="remove", siteRva=image.rva(rows[dec][0]),
                            comparisonRva=image.rva(pc), form="inline")
            else:
                continue
            if site["siteRva"] in seen:
                raise ValueError("Duplicate native delegate site in overlapping function ranges")
            seen.add(site["siteRva"])
            site.update(functionRva=image.rva(start), memberOffset=hex(value.offset))
            site["receiverRegister" if receiver in PRESERVED else "receiverOperand"] = receiver
            operation_index = i if site["form"] == "direct" else dec
            source = _source(image, flow, operation_index, literal, value, targets, methods, mappings)
            value, origin, base = _object_origin(flow, use, value, keys, methods, mappings, resolvers, pointers, weak)
            source = source or origin
            same_base = base and flow.incoming.get(i, {}).get(receiver) == Value("input", base.index)
            is_weak = value.kind == "call" and rows[value.index][3] in resolvers
            offset = base.offset if same_base else None
            if is_weak:
                getter = rows[value.index]
                weak_ref = site["weakReference"] = dict(callRva=image.rva(getter[0]),
                                                        getterRva=image.rva(int(getter[3], 16)))
                offset = offset or flow.weak_field(i, value.index, receiver)
                if offset:
                    weak_ref["receiverFieldOffset"] = hex(offset)
            elif not offset:
                offset = flow.receiver_field(i, value, receiver)
            if source:
                site["source"] = source
                typ = (source.get("resultType") or source.get("receiverType")
                       or source.get("parameterType") or source.get("fieldType"))
                event = _member(typ, mappings, fields, value.offset)
                if event:
                    site["eventOwner"], site["event"] = event
            elif offset:
                candidate = _candidate(names[name], mappings, weak if is_weak else pointers, fields, offset, value.offset)
                if candidate:
                    if is_weak:
                        candidate["fieldKind"] = "WeakObject"
                    site["eventCandidate"] = candidate
            following = rows[i+1:i+3]
            if (receiver in PRESERVED and site["form"] == "direct" and len(following) == 2
                    and following[0][2:] == ("mov", f"rcx, {receiver}")
                    and following[1][2] == "call" and following[1][3].startswith("0x")):
                dest = int(following[1][3], 16)
                called = targets.get(dest, ())
                if len(called) == 1 and called[0][1] == name:
                    site["immediateCall"] = dict(owner=called[0][0], name=name, callRva=image.rva(following[1][0]),
                                                 targetRva=image.rva(dest))
            candidates[name].append(site)
    _counterparts(candidates, names)
    return candidates, dict(direct)
