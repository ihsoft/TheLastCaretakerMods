"""Static evidence in CUE4Parse's Kismet expressions and delegate tables."""

from dataclasses import dataclass
import re


CALLS = {"EX_CallMath", "EX_FinalFunction", "EX_LocalFinalFunction", "EX_VirtualFunction",
         "EX_LocalVirtualFunction"}
CONTEXT = {"EX_Context", "EX_Context_FailSilent", "EX_ClassContext"}
FALLTHROUGH = CALLS | CONTEXT | {
    "EX_Let", "EX_LetObj", "EX_LetBool", "EX_LetWeakObjPtr", "EX_LetDelegate",
    "EX_SetArray", "EX_SetSet", "EX_SetMap", "EX_BindDelegate",
    "EX_AddMulticastDelegate", "EX_RemoveMulticastDelegate",
}
EVENTS = {
    "EX_AddMulticastDelegate": ("subscribe", "MulticastDelegate"),
    "EX_RemoveMulticastDelegate": ("unsubscribe", "MulticastDelegate"),
    "EX_ClearMulticastDelegate": ("clear", "DelegateToClear"),
    "EX_CallMulticastDelegate": ("broadcast", "Delegate"),
}
BINDINGS = {
    "ComponentDelegateBinding": "ComponentDelegateBindings",
    "WidgetAnimationDelegateBinding": "WidgetAnimationDelegateBindings",
    "EnhancedInputActionDelegateBinding": "InputActionDelegateBindings",
    "InputKeyDelegateBinding": "InputKeyDelegateBindings",
    "InputTouchDelegateBinding": "InputTouchDelegateBindings",
}


@dataclass(frozen=True)
class Site:
    kind: str
    name: str | None
    owner: str | None = None
    reference: str | None = None
    handler: str | None = None
    binding: str | None = None


def _target(value):
    if isinstance(value, str):
        return value, None, None
    ref = value or {}
    match = re.fullmatch(r"[^']+'(.+)'", ref.get("ObjectName") or "")
    owner, _, name = match[1].rpartition(":") if match else ("", "", "")
    return name or None, owner or None, ref.get("ObjectPath")


def _field(node):
    # The owner of a struct member is its struct type, even for a local struct.
    key = "Property" if node.get("Token") == "EX_StructMemberContext" else "Variable"
    prop = node.get(key) or {}
    path = prop.get("Path") or []
    name = path[0] if path else (prop.get("Property") or {}).get("Name")
    owner = prop.get("ResolvedOwner") or prop.get("Owner")
    typ, _, ref = _target(owner)
    return name, typ, ref


def _expressions(value):
    if isinstance(value, (list, tuple)):
        for child in value:
            yield from _expressions(child)
    elif isinstance(value, dict):
        if "Token" in value:
            yield value
        for child in value.values():
            if isinstance(child, (list, dict)):
                yield from _expressions(child)


def _labels(script):
    # A jump can arrive from later code. Include saved continuations and
    # latent resume offsets even if the preceding statement falls through.
    labels = set()
    for expr in _expressions(script):
        if expr["Token"] == "EX_SkipOffsetConst":
            labels.add(expr.get("Value"))
        elif "CodeOffset" in expr:
            labels.add(expr["CodeOffset"])
        elif "PushingAddress" in expr:
            labels.add(expr["PushingAddress"])
    labels.discard(None)
    return labels


def _slot(expr):
    if expr and expr.get("Token") == "EX_LocalVariable":
        return _field(expr)[0]


def entry_points(package):
    """Mark explicit entry offsets passed by event stubs to the local ubergraph."""
    entries = {}
    for obj in package.exports.values():
        script = obj.get("ScriptBytecode")
        if obj.get("Type") != "Function" or not isinstance(script, list):
            continue
        for node in script:
            if not isinstance(node, dict) or node.get("Token") != "EX_LocalFinalFunction":
                continue
            name, _, ref = _target(node.get("Function"))
            args = node.get("Parameters")
            if not ((name or "").startswith("ExecuteUbergraph_") and ref and args):
                continue
            owner, _, ordinal = ref.rpartition(".")
            if owner == package.name and ordinal.isdigit() and args[0].get("Token") == "EX_IntConst":
                entries.setdefault(int(ordinal), set()).add(args[0].get("Value"))
    return entries


def _bindings(script, entries):
    """Map direct event operations to the last proven bind in the same block."""
    if not any(n["Token"] == "EX_BindDelegate" for n in script):
        return {}
    labels = _labels(script).union(entries)
    active = {}
    matches = {}
    for i, node in enumerate(script):
        token = node["Token"]
        if node.get("StatementIndex") in labels:
            active.clear()
        arg = node.get("Delegate")
        slot = _slot(arg)
        event = token in ("EX_AddMulticastDelegate", "EX_RemoveMulticastDelegate")
        if active:
            # The delegate operand of Add/Remove is only read. Other uses
            # (including by-reference calls and nested assignments) may replace it.
            for expr in _expressions(node):
                if event and expr is arg:
                    continue
                if expr["Token"] in ("EX_LocalVariable", "EX_LocalOutVariable"):
                    name = _field(expr)[0]
                    if not name:
                        active.clear()
                        break
                    active.pop(name, None)
        if token == "EX_BindDelegate" and slot:
            active[slot] = i
        elif event and slot in active:
            index = active[slot]
            bind = script[index]
            if bind["Delegate"] == arg:
                matches[i] = (bind.get("FunctionName"), f"/ScriptBytecode/{index}")
        elif token not in FALLTHROUGH:
            # Branches, returns and unknown instructions end the tracked block.
            active.clear()
    return matches


def _event(node, binding):
    action, key = EVENTS[node["Token"]]
    event = node.get(key) or {}
    while event.get("Token") in CONTEXT:
        event = event.get("ContextExpression") or {}
    handler, pointer = binding or (None, None)
    if action in ("subscribe", "unsubscribe"):
        arg = node.get("Delegate") or {}
        if arg.get("Token") == "EX_InstanceDelegate":
            handler = arg.get("FunctionName")
    return Site(action, *_field(event), handler, pointer)


def _operation(node, write, binding):
    token = node.get("Token")
    if token in CALLS:
        return Site("call", *_target(node.get("Function")))
    if token in ("EX_InstanceVariable", "EX_DefaultVariable", "EX_StructMemberContext"):
        return Site("write" if write else "read", *_field(node))
    if token in EVENTS:
        return _event(node, binding)
    if token == "EX_BindDelegate":
        return Site("bind", node.get("FunctionName"))


def _destination(token, write):
    if token in CONTEXT:
        return "ContextExpression" if write else None
    if token.startswith("EX_Let"):
        return "Variable"
    return {"EX_SetArray": "AssigningProperty", "EX_SetMap": "MapProperty", "EX_SetSet": "SetProperty",
            "EX_BindDelegate": "Delegate", "EX_ArrayGetByRef": "ArrayVariable" if write else None,
            "EX_StructMemberContext": "StructExpression" if write else None}.get(token)


def _walk(node, path, statement, write=False, binding=None):
    if isinstance(node, list):
        for i, child in enumerate(node):
            yield from _walk(child, f"{path}/{i}", statement, write)
    elif isinstance(node, dict):
        token = node.get("Token", "")
        if site := _operation(node, write, binding):
            yield statement, path, token, site
        destination = _destination(token, write)
        for key, child in node.items():
            if isinstance(child, (list, dict)):
                field = key.replace("~", "~0").replace("/", "~1")
                yield from _walk(child, path + "/" + field, statement, key == destination)


def instructions(script, entries=()):
    matches = _bindings(script, entries)
    for i, node in enumerate(script):
        yield from _walk(node, f"/ScriptBytecode/{i}", node.get("StatementIndex"), binding=matches.get(i))


def declarations(obj):
    typ = obj["Type"]
    key = BINDINGS[typ]
    for i, row in enumerate((obj.get("Properties") or {}).get(key) or []):
        name, owner, ref = _target(row.get("InputAction"))
        if typ == "ComponentDelegateBinding":
            name, owner = row.get("DelegatePropertyName"), row.get("ComponentPropertyName")
        elif typ == "WidgetAnimationDelegateBinding":
            name, owner = row.get("AnimationToBind"), row.get("Action")
        elif typ == "InputKeyDelegateBinding":
            chord = row.get("InputChord") or {}
            name = (chord.get("Key") or {}).get("KeyName")
            owner = row.get("InputKeyEvent")
        elif typ == "InputTouchDelegateBinding":
            name = row.get("InputKeyEvent")
        else:
            owner = row.get("TriggerEvent")
        yield None, f"/Properties/{key}/{i}", typ, Site("declaration", name, owner, ref,
                                                       row.get("FunctionNameToBind"))
