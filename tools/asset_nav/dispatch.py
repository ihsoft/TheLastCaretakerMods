"""Read-only Win64 UE dispatch tables and bounded direct call evidence."""

from bisect import bisect_right
from collections import defaultdict
import re
import struct

from .registration import _Section, UnsupportedRegistration


class Image:
    """Use absolute addresses internally and publish only build-relative RVAs."""

    def __init__(self, pe, decoder):
        self.base = pe.OPTIONAL_HEADER.ImageBase
        self.decoder = decoder
        sections = {}
        for section in pe.sections:
            if section.Name.rstrip(b"\0") in (b".text", b".rdata", b".data"):
                start = self.base + section.VirtualAddress
                data = section.get_data()[:section.Misc_VirtualSize]
                # Registration pointers can refer to zero-initialized .data.
                # _Section.contains still requires actual bytes for reads.
                sections[section.Name.rstrip(b"\0")] = _Section(start, start + section.Misc_VirtualSize, data)
        self.code, self.ro, self.rw = (sections[k] for k in (b".text", b".rdata", b".data"))
        directory = pe.OPTIONAL_HEADER.DATA_DIRECTORY[3]
        if not directory.Size or directory.Size % 12:
            raise UnsupportedRegistration("Invalid Win64 exception directory")
        self.ranges = list(struct.iter_unpack("<III", pe.get_data(directory.VirtualAddress, directory.Size)))
        self.pe = pe

    def rva(self, address):
        return hex(address - self.base)

    def relative(self, pos):
        return self.code.base + pos + 4 + struct.unpack_from("<i", self.code.data, pos)[0]

    def bounds(self, address):
        # Optimized functions often split around extra saved registers.
        # Merge contiguous ranges only with an explicit chained unwind record.
        i = bisect_right(self.ranges, (address - self.base, 1 << 32)) - 1
        if i < 0:
            return None
        start, end, _ = self.ranges[i]
        if address >= self.base + end:
            return None
        j = i + 1
        while j < len(self.ranges) and self.ranges[j][0] == end:
            _, next_end, unwind = self.ranges[j]
            header = self.pe.get_data(unwind, 4)
            if len(header) != 4 or not header[0] & 0x20:
                break
            parent = self.pe.get_data(unwind + 4 + ((header[2] + 1) & ~1) * 2, 12)
            if len(parent) != 12 or struct.unpack("<III", parent) not in self.ranges[i:j]:
                break
            end = next_end
            j += 1
        return self.base + start, self.base + end

    def instructions(self, start, size):
        offset = start - self.code.base
        if self.code.contains(start):
            yield from self.decoder.disasm_lite(self.code.data[offset:offset + size], start)


# RegisterNatives: call class getter, store count, load FNameNativePtrPair
# array, store it into the preceding slot of the same stack view.
_REGISTER = re.compile(rb"\xe8....\xc7\x44\x24(.)(..\x00\x00)\x48\x8d\x0d....\x48\x89\x4c\x24(.)", re.S)


def dispatch_tables(image, methods):
    owners = defaultdict(dict)
    for key, method in methods.items():
        record = image.rw.base + int(method["dataSectionOffset"], 16)
        owner, _, label = image.rw.read("3Q", record)
        if image.ro.name(label) != key[1]:
            raise UnsupportedRegistration("Function name changed since registration indexing")
        owners[owner][label] = key
    tables = defaultdict(set)
    for match in _REGISTER.finditer(image.code.data):
        start = match.start()
        owner = image.relative(start + 1)
        count = int.from_bytes(match[2], "little")
        if owner not in owners or len(owners[owner]) != count or match[1][0] != match[3][0] + 8:
            continue
        address = image.relative(start + 16)
        if not image.ro.contains(address, count * 16):
            continue
        pairs = tuple(image.ro.read("QQ", address + 16 * i) for i in range(count))
        if {name for name, _ in pairs} == owners[owner].keys() and all(
                image.code.contains(thunk) for _, thunk in pairs):
            tables[owner].add(pairs)
    thunks = {}
    for owner, matches in tables.items():
        if len(matches) == 1:
            for label, thunk in next(iter(matches)):
                thunks[owners[owner][label]] = thunk
    return thunks, owners


_LOW_BYTE = dict(rax="al", rbx="bl", rcx="cl", rdx="dl", rsi="sil", rdi="dil", rbp="bpl")


def transfer(instructions):
    """Only accept a direct transfer immediately after advancing FFrame::Code."""
    for i, (_, _, op, arg) in enumerate(instructions):
        if op in ("ret", "int3"):
            break
        if op != "setne" or i < 2 or i + 3 >= len(instructions):
            continue
        _, _, add, pair = instructions[i + 1]
        _, _, store, dest = instructions[i + 2]
        if add != "add" or store != "mov" or not re.fullmatch(
                r"qword ptr \[r\w+ \+ 0x20\], r\w+", dest):
            continue
        slot, reg = dest.split(", ")
        if not pair.startswith(reg + ", ") or arg != _LOW_BYTE.get(reg, reg + "b"):
            continue
        source = pair.split(", ")[1]
        # MSVC can schedule argument moves between the load, test and
        # conditional increment. Do not cross a branch or a flag writer.
        tested = loaded = False
        for _, _, prior, operands in reversed(instructions[max(i-12, 0):i]):
            if prior == "test" and operands == f"{source}, {source}" and not tested:
                tested = True
            elif prior == "mov" and operands == f"{source}, {slot}":
                loaded = True
                break
            elif prior == "xor" and tested and operands == f"{reg}d, {reg}d":
                continue
            elif prior == "xor" and tested and reg.startswith("r") and operands == f"e{reg[1:]}, e{reg[1:]}":
                continue
            elif prior not in ("mov", "movzx", "lea") or operands.startswith(source + ","):
                break
        if not tested or not loaded:
            continue
        for at, _, kind, operand in instructions[i + 3:i + 7]:
            if kind in ("jmp", "call") and operand.startswith("0x"):
                return at, kind, int(operand, 16)
            if kind not in ("mov", "movzx", "movsx", "lea") or (
                    "[" in operand and not re.match(r"r\w+, .*?\[r(?:sp|bp) ", operand)):
                break
        return None


def entries(image, thunks):
    targets = defaultdict(list)
    evidence = {}
    for key, thunk in thunks.items():
        bounds = image.bounds(thunk)
        size = min(1536, bounds[1] - thunk) if bounds else 64
        result = evidence[key] = dict(thunkRva=image.rva(thunk))
        match = transfer(list(image.instructions(thunk, size)))
        if not match:
            continue
        at, kind, target = match
        if image.code.contains(target):
            result.update(transfer=kind, transferRva=image.rva(at), targetRva=image.rva(target))
            targets[target].append(key)
    return evidence, targets


def calls(image, address, targets):
    bounds = image.bounds(address)
    if not bounds or bounds[0] != address:
        return dict(scan="no-function-range")
    end = bounds[1]
    stop = address
    matches = []
    direct = indirect = 0
    for pc, size, op, operand in image.instructions(address, min(end - address, 16384)):
        stop = pc + size
        if op != "call":
            continue
        if not operand.startswith("0x"):
            indirect += 1
            continue
        direct += 1
        dest = int(operand, 16)
        options = targets.get(dest, ())
        if len(options) == 1:
            owner, name = options[0]
            matches.append(dict(callRva=image.rva(pc), targetRva=image.rva(dest), owner=owner, name=name))
    return dict(scan="range" if stop == end else "partial", directCalls=direct,
                indirectCalls=indirect, callMatches=matches)
