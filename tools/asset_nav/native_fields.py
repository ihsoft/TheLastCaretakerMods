"""Direct reads and writes of reflected Win64 fields in registered native methods."""

from collections import Counter, defaultdict
import json
import re

from . import flow, registration


_SIZES = {"Byte": 1, "Int8": 1, "Int16": 2, "UInt16": 2, "Int": 4, "UInt32": 4,
          "Int64": 8, "UInt64": 8, "Float": 4, "Double": 8, "Object": 8}
_WIDTHS = {"byte": 1, "word": 2, "dword": 4, "qword": 8}
_MEMORY = re.compile(r"(byte|word|dword|qword) ptr \[(r\w+)(?: \+ (0x[\da-f]+|\d+))?\]")
_INTEGER = re.compile(r"0x[\da-f]+|\d+")


def _boolean(image, ptr, native):
    # FBoolPropertyParams has ElementSize and SizeOfOuter in place of Offset.
    # Decode the generated SetBitFunc without invoking it.
    if not image.ro.contains(ptr, 64):
        return
    size, outer, setter = image.ro.read("HH2xQ", ptr + 50)
    if not setter or not size or not outer:
        return
    rows = iter(image.instructions(setter, 16))
    first, last = next(rows, None), next(rows, None)
    if not first or not last or last[2] != "ret":
        return
    dst, _, src = first[3].partition(", ")
    mem = _MEMORY.fullmatch(dst)
    if not mem or mem[2] != "rcx" or not mem[3] or not _INTEGER.fullmatch(src):
        return
    width, offset, mask = _WIDTHS[mem[1]], int(mem[3], 0), int(src, 0)
    if not offset or offset + width > outer:
        return
    if native and size == width == mask == 1 and first[2] == "mov":
        return offset, 1, None
    if not native and first[2] == "or" and mask.bit_count() == 1 and mask < 1 << (8 * width):
        byte, bit = divmod(mask.bit_length() - 1, 8)
        return offset + byte, 1, 1 << bit


def _layout(image, ptr, tag, offset, prop):
    kind = prop.type.kind
    code = tag & 63
    if kind == "Bool" and code == 12:
        return _boolean(image, ptr, tag & 64)
    if not offset or code >= len(registration._KINDS):
        return
    gen = registration._KINDS[code]
    if kind == "Enum" and gen in ("Byte", "Enum") and str(prop.type).endswith(", Byte>"):
        return offset, 1, None
    if kind == "Object" and gen == "Class":
        return offset, 8, None
    if kind == gen and kind in _SIZES:
        return offset, _SIZES[kind], None


def layouts(image, mappings):
    owners, _, links = registration._registrations(image.code, image.ro, image.rw, mappings)
    result = {}
    for owner, props, pointers in registration.property_tables(image.ro, owners, links, mappings.classes):
        for ptr in pointers:
            if not image.ro.contains(ptr, 52):
                continue
            label, tag, extent, offset = image.ro.read("Q16xB23xHH", ptr)
            name = image.ro.name(label)
            if name not in props or extent != 1 or props[name].array_size != 1:
                continue
            layout = _layout(image, ptr, tag, offset, props[name])
            if not layout:
                continue
            start, width, mask = layout
            item = dict(owner=owner, name=name, type=str(props[name].type), byteOffset=hex(start), width=width)
            if mask:
                item["bitMask"] = hex(mask)
            key = owner, name
            if result.setdefault(key, item) != item:
                result[key] = None
    return {key: item for key, item in result.items() if item}


def _operand(op, arg):
    left, _, right = arg.partition(", ")
    dest = _MEMORY.fullmatch(left)
    mem = dest or _MEMORY.fullmatch(right)
    if not mem:
        return
    if op in ("mov", "movss", "movsd", "movzx", "movsx", "movsxd", "movd", "movq"):
        access = "write" if dest else "read"
    elif op in ("cmp", "test", "comiss", "ucomiss", "comisd", "ucomisd"):
        access = "read"
    elif op in ("add", "sub", "and", "or", "xor", "inc", "dec", "neg", "not"):
        access = "read-write" if dest else "read"
    elif not dest and op in ("addss", "subss", "mulss", "divss", "minss", "maxss",
                              "addsd", "subsd", "mulsd", "divsd", "minsd", "maxsd"):
        access = "read"
    else:
        return  # Address formation and opaque calls do not prove a value access.
    width = _WIDTHS[mem[1]]
    bit = None
    if dest and op in ("test", "or", "and", "xor") and _INTEGER.fullmatch(right):
        bits = int(right, 0)
        if op == "and":
            bits ^= (1 << (8 * width)) - 1
        if bits.bit_count() == 1 and 0 < bits < 1 << (8 * width):
            bit = bits.bit_length() - 1
    return mem[2], int(mem[3] or "0", 0), width, access, bit


class Fields:
    def __init__(self, layout, classes, objects):
        self.classes = classes
        self.objects = objects
        self.members = defaultdict(list)
        for field in layout.values():
            self.members[field["owner"], int(field["byteOffset"], 16)].append(field)

    def match(self, owner, offset, width, bit):
        # The declaring class may be a base of the statically known object.
        found = []
        seen = set()
        while owner in self.classes and owner not in seen:
            seen.add(owner)
            for field in self.members.get((owner, offset), ()):
                if "bitMask" not in field and field["width"] == width:
                    found.append(field)
            if bit is not None:
                byte, shift = divmod(bit, 8)
                for field in self.members.get((owner, offset + byte), ()):
                    if field.get("bitMask") == hex(1 << shift):
                        found.append(field)
            owner = self.classes[owner].parent
        if len(found) == 1:
            return found[0]

    def _source(self, image, rows, incoming, inputs, base):
        if base.kind == "input":
            return inputs.get(base.index)
        # A single pointer load is useful for widgets and components. Do not
        # follow weak pointers, class references, containers or deeper chains.
        origin = flow.input_field(rows, incoming, base, weak=False)
        if not origin or origin.index not in inputs:
            return
        parent = inputs[origin.index]
        owner = parent.get("receiverType") or parent["parameterType"]
        field = self.match(owner, origin.offset, 8, None)
        if field and field["type"] == "Object":
            target = self.objects.get((field["owner"], field["name"]))
            if target:
                return dict(kind="field", base=parent, field=field, receiverType=target,
                            loadRva=image.rva(rows[base.index][0]))

    def accesses(self, image, rows, incoming, inputs, part):
        for i, (pc, _, op, arg) in enumerate(rows):
            operand = _operand(op, arg)
            if not operand:
                continue
            register, displacement, width, access, bit = operand
            base = incoming.get(i, {}).get(register)
            if not base:
                continue
            source = self._source(image, rows, incoming, inputs, base)
            if not source:
                continue
            owner = source.get("receiverType") or source["parameterType"]
            field = self.match(owner, base.offset + displacement, width, bit)
            if field:
                if "bitMask" in field and op in ("or", "and"):
                    access = "write"  # Set or clear only the selected bit.
                yield dict(field=field, source=source, access=access, part=part, partRva=image.rva(rows[0][0]),
                           siteRva=image.rva(pc), instruction=f"{op} {arg}")


def _body(image, start):
    bounds = image.bounds(start)
    if bounds:
        if bounds[0] != start or bounds[1] - start > 16384:
            return
        rows = list(image.instructions(start, bounds[1] - start))
        if rows and rows[-1][0] + rows[-1][1] == bounds[1]:
            return rows
    else:
        # Small Win64 leaf getters often have no unwind record. Stop at the
        # first return and reject any transfer to a different block.
        rows = []
        for row in image.instructions(start, 128):
            if row[2].startswith("j") or row[2] in ("call", "int3", "ud2"):
                break
            rows.append(row)
            if row[2] == "ret":
                return rows


def _inputs(method, part):
    if part == "thunk":
        # The other wrapper registers hold the Unreal frame and result buffer.
        if not method["static"]:
            return {0: flow.object_input(method, 0)}
        return {}
    result = method.get("returnType", "")
    if method.get("signature") != "decoded" or not (
            result in ("void", "Bool") or result in _SIZES or result.startswith("Object<")):
        return {}
    return {i: item for i in range(len(flow.INPUTS)) if (item := flow.object_input(method, i))}


def scan(image, mappings, methods, entries, objects):
    layout = layouts(image, mappings)
    fields = Fields(layout, mappings.classes, objects)
    wrappers = Counter(e["thunkRva"] for e in entries.values())
    accesses = []
    for key, entry in entries.items():
        scanned = entry["fieldScan"] = {}
        for part, addr in (("thunk", entry["thunkRva"]), ("target", entry.get("targetRva"))):
            if not addr:
                continue
            if ((part == "target" and (entry["scan"] == "shared-target" or addr in wrappers))
                    or (part == "thunk" and wrappers[addr] != 1)):
                scanned[part] = "shared"
                continue
            inputs = _inputs(methods[key], part)
            if not inputs:
                scanned[part] = "no-typed-input"
                continue
            rows = _body(image, image.base + int(addr, 16))
            if not rows:
                scanned[part] = "no-complete-range"
                continue
            incoming = flow.origins(rows)
            if not incoming:
                scanned[part] = "unsupported-control-flow"
                continue
            scanned[part] = "scanned"
            accesses.extend((*key, item) for item in fields.accesses(image, rows, incoming, inputs, part))
    return layout, accesses


def store(db, layout, accesses):
    db.execute("""CREATE TABLE IF NOT EXISTS native_layout(
        owner TEXT COLLATE NOCASE, name TEXT COLLATE NOCASE, layout TEXT NOT NULL,
        PRIMARY KEY(owner,name)) WITHOUT ROWID""")
    db.execute("""CREATE TABLE IF NOT EXISTS native_accesses(
        owner TEXT COLLATE NOCASE, name TEXT COLLATE NOCASE,
        field_owner TEXT COLLATE NOCASE, field_name TEXT COLLATE NOCASE,
        access TEXT NOT NULL, evidence TEXT NOT NULL)""")
    db.execute("CREATE INDEX IF NOT EXISTS by_native_field ON native_accesses(field_owner,field_name)")
    db.execute("CREATE INDEX IF NOT EXISTS by_native_method ON native_accesses(owner,name)")
    db.execute("DELETE FROM native_layout")
    db.execute("DELETE FROM native_accesses")
    db.executemany("INSERT INTO native_layout VALUES (?,?,?)",
                   ((o, n, json.dumps(item)) for (o, n), item in layout.items()))
    db.executemany("INSERT INTO native_accesses VALUES (?,?,?,?,?,?)",
                   ((o, n, r["field"]["owner"], r["field"]["name"], r["access"], json.dumps(r))
                    for o, n, r in accesses))


def _evidence(data):
    """Expose only the constant stored by this instruction, independent of reachability."""
    site = json.loads(data)
    if site["access"] == "write" and site["field"].get("type") == "Bool":
        op, _, operands = site["instruction"].partition(" ")
        immediate = operands.partition(", ")[2]
        if "bitMask" in site["field"] and op in ("or", "and"):
            # accesses() classified these as writes only for a single selected bit.
            site["writtenValue"] = op == "or"
        elif op == "mov" and immediate in ("0", "1"):
            site["writtenValue"] = immediate == "1"
    return site


def for_method(db, owner, name, limit, *, writes_only=False):
    rows = db.execute("""SELECT evidence FROM native_accesses
        WHERE owner=? AND name=? AND (NOT ? OR access IN ('write','read-write'))
        ORDER BY rowid""", (owner, name, writes_only)).fetchall()
    return dict(results=[_evidence(r[0]) for r in rows[:limit]], total=len(rows), truncated=len(rows) > limit)


def for_field(db, declarations, access, limit):
    """Resolve the declaration first. A name alone is insufficient for an offset lookup."""
    result = dict(evidence="static", total=0, results=[], truncated=False)
    if not declarations:
        return dict(result, status="no-declaration")
    if len(declarations) != 1:
        return dict(result, status="ambiguous", declarations=declarations)
    result["declaration"] = field = declarations[0]
    key = field["owner"], field["name"]
    row = db.execute("SELECT layout FROM native_layout WHERE owner=? AND name=?", key).fetchone()
    if not row:
        return dict(result, status="no-layout")
    rows = db.execute("""SELECT a.owner,a.name,m.declaration,a.evidence FROM native_accesses a
        JOIN class_methods m USING(owner,name) WHERE field_owner=? AND field_name=?
        AND (? IS NULL OR a.access IN (?, 'read-write')) ORDER BY a.owner,a.name,a.rowid""",
                      (*key, access, access)).fetchall()
    hits = []
    for owner, name, data, evidence in rows[:limit]:
        method = json.loads(data)
        hits.append(dict(method=dict(owner=owner, name=name, access=method["access"],
                                     blueprintCallable=method["blueprintCallable"]), **_evidence(evidence)))
    return dict(result, status="indexed", layout=json.loads(row[0]), results=hits,
                total=len(rows), truncated=limit is not None and len(rows) > limit)
