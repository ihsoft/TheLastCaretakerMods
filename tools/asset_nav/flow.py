"""Local Win64 register provenance for delegate arguments and field accesses."""

from collections import deque
from dataclasses import dataclass
from functools import cached_property
import re


PRESERVED = {"rbx", "rbp", "rdi", "rsi", "r12", "r13", "r14", "r15"}
_REGISTER = re.compile(r"r(?:[abcd]x|[sd]i|bp|[89]|1[0-5])")
_MEMBER = re.compile(r"\[(r\w+) \+ (0x[0-9a-f]+|\d+)\]")
_ALIASES = {f"r{i}{suffix}": f"r{i}" for i in range(8, 16) for suffix in ("d", "w", "b")}
for _reg in ("ax", "bx", "cx", "dx", "di", "si", "bp"):
    for _alias in ("e" + _reg, _reg, _reg.rstrip("x") + "l"):
        _ALIASES[_alias] = "r" + _reg
    if _reg.endswith("x"):
        _ALIASES[_reg[0] + "h"] = "r" + _reg


@dataclass(frozen=True)
class Value:
    # A load or call at another instruction is a different object, even
    # when it uses the same register. Never propagate heap contents.
    kind: str
    index: int
    offset: int = 0


INPUTS = ("rcx", "rdx", "r8", "r9")
_SLOT = re.compile(r"qword ptr \[rsp \+ (0x[0-9a-f]+|\d+)\]")


def object_input(method, index):
    """Map a register position after the caller has ruled out hidden result buffers."""
    if not method["static"] and index == 0:
        return dict(kind="instance", receiverType=method["owner"], register="rcx")
    slot = index if method["static"] else index - 1
    params = method["parameters"]
    if slot >= len(params):
        return
    for param in params[:slot+1]:
        typ = re.fullmatch(r"Object<(\w+)>", param["type"])
        if not typ or param["out"] or param["reference"] or "arraySize" in param:
            return
    return dict(kind="parameter", parameter=params[slot]["name"], parameterType=typ[1], register=INPUTS[index])


def _advance(state, index, op, arg):
    """Propagate pointer identities only. A stack spill expires at any possible aliasing write."""
    if op == "call":
        return {k: v for k, v in state.items() if k in PRESERVED} | {"rax": Value("call", index)}
    if op.startswith("j") or op in ("test", "cmp", "bt", "nop", "comiss", "ucomiss"):
        return state
    dst, _, src = arg.partition(", ")
    if (op not in ("mov", "movabs", "movzx", "movsx", "movsxd", "lea", "add", "sub", "inc", "dec",
                   "xor", "and", "or", "not", "neg", "shl", "shr", "sar", "bsr", "movd", "movq",
                   "push", "pop", "movaps", "movups", "movss", "movsd", "movdqa", "movdqu")
            and not op.startswith(("cmov", "set")) and not dst.startswith("xmm")):
        return {}
    if op == "movsd" and "xmm" not in arg:
        return {}  # String move implicitly writes RSI and RDI.
    if op in ("push", "pop") or dst in ("rsp", "esp", "sp", "spl") or "[" in dst:
        result = {k: v for k, v in state.items() if isinstance(k, str)}
        if op == "mov" and (slot := _SLOT.fullmatch(dst)) and src in state:
            result[int(slot[1], 0)] = state[src]
        if op == "pop":
            result.pop(_ALIASES.get(dst, dst), None)
        return result
    result = state.copy()
    result.pop(_ALIASES.get(dst, dst), None)
    if not _REGISTER.fullmatch(dst):
        return result
    if op == "mov" and src in state:
        result[dst] = state[src]
    elif op == "mov" and (slot := _SLOT.fullmatch(src)):
        key = int(slot[1], 0)
        if key in state:
            result[dst] = state[key]
    elif op == "mov" and src.startswith("qword ptr ["):
        result[dst] = Value("load", index)
    elif op == "lea" and (member := _MEMBER.fullmatch(src)) and member[1] in state:
        base = state[member[1]]
        result[dst] = Value(base.kind, base.index, base.offset + int(member[2], 0))
    elif op == "add" and dst in state and re.fullmatch(r"0x[0-9a-f]+|\d+", src):
        base = state[dst]
        result[dst] = Value(base.kind, base.index, base.offset + int(src, 0))
    return result


def _tail_call(rows, i):
    if i != len(rows) - 1 or not re.fullmatch(r"qword ptr \[r\w+ \+ (0x[0-9a-f]+|\d+)\]", rows[i][3]):
        return False
    j = i - 1
    while j >= 0 and rows[j][2] == "pop" and rows[j][3] in PRESERVED:
        j -= 1
    return j >= 0 and j < i - 1 and rows[j][2] == "add" and rows[j][3].startswith("rsp, ")


def origins(rows):
    """Keep the same definition and displacement on every incoming edge, including back edges."""
    if not rows:
        return {}
    positions = {row[0]: i for i, row in enumerate(rows)}
    incoming = {0: {reg: Value("input", i) for i, reg in enumerate(INPUTS)}}
    pending = deque([0])
    while pending:
        i = pending.popleft()
        _, _, op, arg = rows[i]
        if op.startswith("loop") or op == "xbegin":
            return {}
        if op in ("ret", "int3", "ud2"):
            continue
        successors = []
        if op.startswith("j"):
            if not arg.startswith("0x"):
                # An indirect tail call after the Win64 frame has been restored
                # exits this function. Do not treat a jump table as an exit.
                if op == "jmp" and _tail_call(rows, i):
                    continue
                return {}  # An indirect jump could introduce an edge anywhere.
            target = int(arg, 16)
            if target in positions:
                successors.append(positions[target])
            elif rows[0][0] <= target < rows[-1][0] + rows[-1][1]:
                return {}
        if op != "jmp" and i + 1 < len(rows):
            successors.append(i + 1)
        state = _advance(incoming[i], i, op, arg)
        for j in successors:
            if j not in incoming:
                incoming[j] = state
            else:
                prior = incoming[j]
                common = {k: v for k, v in prior.items() if state.get(k) == v}
                if len(common) == len(prior):
                    continue
                incoming[j] = common
            pending.append(j)
    return incoming


def input_field(rows, incoming, value, weak):
    """Return the incoming base and field offset for a pointer load or weak lookup."""
    state = incoming.get(value.index, {})
    if weak:
        base = state.get("rcx")
        if base and base.kind == "input" and base.offset:
            return base
    elif value.kind == "load":
        src = rows[value.index][3].partition(", qword ptr ")[2]
        member = _MEMBER.fullmatch(src)
        base = state.get(member[1]) if member else state.get(src.removeprefix("[").removesuffix("]"))
        if base and base.kind == "input":
            offset = base.offset + (int(member[2], 0) if member else 0)
            if offset:
                return Value("input", base.index, offset)


class Flow:
    """Recognize sites locally, then cross-check object origins across control flow."""

    def __init__(self, rows, *, complete=True):
        self.rows = rows
        self.complete = complete
        self.joins = {int(arg, 16) for _, _, op, arg in rows if op.startswith("j") and arg.startswith("0x")}
        self.cache = {}

    def before(self, index, register):
        key = (index, register)
        if key not in self.cache:
            self.cache[key] = self._trace(index, register)
        return self.cache[key]

    @cached_property
    def incoming(self):
        return origins(self.rows) if self.complete else {}

    def site_origin(self, use, local):
        """Require agreement with the displacement used to recognize the site."""
        at, register, displacement = use
        base = self.incoming.get(at, {}).get(register)
        if base and base.offset + displacement == local.offset:
            value = Value(base.kind, base.index, local.offset)
            spill = local.kind == "load" and _SLOT.fullmatch(self.rows[local.index][3].partition(", ")[2])
            if local.kind == "unknown" or local == value or spill:
                return value

    def receiver_field(self, index, value, receiver):
        """Source pointer loaded from an unchanged receiver before the site."""
        if value.kind != "load" or receiver not in PRESERVED:
            return
        load = self.rows[value.index][3]
        match = re.fullmatch(r"(\w+), qword ptr \[(\w+) \+ (0x[0-9a-f]+|\d+)\]", load)
        if not match or match[2] != receiver:
            return
        if self._stable(value.index, index, receiver):
            return int(match[3], 0)

    def _stable(self, start, end, receiver):
        # A branch to the defining instruction still executes it. A branch
        # past it can bypass it. Check the definition itself for clobbers.
        for j in range(start, end):
            pc, _, op, arg = self.rows[j]
            if (j > start and pc in self.joins) or op in ("jmp", "ret", "xchg", "xadd"):
                return False
            dst = arg.partition(", ")[0]
            if op not in ("cmp", "test", "push") and _ALIASES.get(dst, dst) == receiver:
                return False
        return True

    def weak_field(self, index, getter, receiver):
        """Require the resolver's argument to address this receiver's own field."""
        if receiver not in PRESERVED:
            return
        address = self._trace(getter, "rcx", receiver)
        if (address and address.kind == "receiver" and address.offset
                and self._stable(address.index, index, receiver)):
            return address.offset

    def _trace(self, index, reg, receiver=None):
        if not _REGISTER.fullmatch(reg):
            return None
        offset = 0
        for i in range(index-1, max(-1, index-257), -1):
            if self.rows[i+1][0] in self.joins:
                break
            _, _, op, arg = self.rows[i]
            if op == "call":
                if reg == "rax":
                    return Value("call", i, offset)
                if reg not in PRESERVED:
                    break
                continue
            if op in ("jmp", "ret", "int3", "ud2"):
                break
            if op.startswith("j") or op in ("cmp", "test", "nop", "push", "bt"):
                continue
            if op in ("xchg", "xadd", "mul", "div", "idiv", "cdq", "cqo", "cpuid") or op.startswith("rep"):
                break
            dst, _, src = arg.partition(", ")
            if _ALIASES.get(dst, dst) != reg:
                continue
            if dst != reg:
                break
            if op == "mov" and _REGISTER.fullmatch(src):
                reg = src
                if reg == receiver:
                    return Value("receiver", i, offset)
                continue
            if op == "lea" and src.startswith("[rip "):
                return Value("literal", i, offset)
            if op == "lea" and (member := _MEMBER.fullmatch(src)) and _REGISTER.fullmatch(member[1]):
                reg = member[1]
                offset += int(member[2], 0)
                if reg == receiver:
                    return Value("receiver", i, offset)
                continue
            if op == "add" and re.fullmatch(r"0x[0-9a-f]+|\d+", src):
                offset += int(src, 0)
                continue
            if op == "mov" and src.startswith("qword ptr ["):
                return Value("load", i, offset)
            break
        # Preserve a known field displacement even when the base is unknown.
        return Value("unknown", index, offset) if offset else None

    def source(self, index, value, targets, methods, image):
        """A unique object result or a prior instance call on this same value."""
        if not value or value.kind == "unknown":
            return
        origin = Value(value.kind, value.index)
        for i in range(value.index, index):
            pc, _, op, arg = self.rows[i]
            if op != "call" or not arg.startswith("0x"):
                continue
            keys = targets.get(int(arg, 16), ())
            if len(keys) != 1:
                continue
            owner, name = key = keys[0]
            method = methods[key]
            if i == value.index:
                match = re.fullmatch(r"Object<(\w+)>", method.get("returnType", ""))
                if match:
                    return dict(kind="return", owner=owner, name=name, resultType=match[1], callRva=image.rva(pc))
            elif not method.get("static") and self.before(i, "rcx") == origin:
                return dict(kind="receiver", owner=owner, name=name, receiverType=owner, callRva=image.rva(pc))
