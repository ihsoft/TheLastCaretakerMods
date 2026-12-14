"""Local Win64 register provenance for delegate arguments in decoded functions."""

from dataclasses import dataclass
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


class Flow:
    """Walk backwards along fallthrough edges. Stop at joins and unknown writes."""

    def __init__(self, rows):
        self.rows = rows
        self.joins = {int(arg, 16) for _, _, op, arg in rows if op.startswith("j") and arg.startswith("0x")}
        self.cache = {}

    def before(self, index, register):
        key = (index, register)
        if key not in self.cache:
            self.cache[key] = self._trace(index, register)
        return self.cache[key]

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
