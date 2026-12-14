"""Evaluate required Blueprint branch outcomes against one call's arguments."""

from tools import asset_kismet


def operand_source(value):
    while value.get("source", {}).get("kind") in ("assignment", "bind"):
        value = value["source"]["value"]
    return value


def argument(value, inputs):
    origin = operand_source(value)
    if origin["kind"] == "parameter" and origin["name"] in inputs:
        return inputs[origin["name"]]
    result = {key: origin[key] for key in ("kind", "name", "value", "stop") if key in origin}
    if value["kind"] == "local" and value is not origin:
        result["via"] = value["name"]
    return result


def _test(trace, condition):
    """Recognize direct booleans and the byte comparison used by compiled enum switches."""
    value = condition["value"]
    basic = operand_source(value)
    if basic["kind"] in ("literal", "parameter"):
        return basic, None
    source = value.get("source")
    if not source or source["kind"] != "assignment":
        return value, None
    i = int(source["field"].split("/")[2])
    expr = trace.script[i].get("Expression") or {}
    params = expr.get("Parameters") or []
    comparison = ("NotEqual_ByteByte", "KismetMathLibrary", "/Script/Engine")
    if (expr.get("Token") == "EX_CallMath" and len(params) == 2
            and asset_kismet._target(expr.get("Function")) == comparison
            and params[1].get("Token") == "EX_ByteConst" and type(params[1].get("Value")) is int):
        return trace.value(params[0], i, 1), params[1]["Value"]
    return value, None


def control(trace, pc):
    control = trace.control(pc, 2)
    checks = []
    for condition in control.pop("required", []):
        value, byte = _test(trace, condition)
        checks.append((condition["statement"], condition["when"], value, byte))
    return control, checks


def allows(trace, inputs, pc, outcome):
    if outcome is None:
        return True
    value, byte = _test(trace, trace.condition(pc, 2))
    return apply(({}, [(pc, outcome, value, byte)]), inputs) is not None


def apply(control, inputs):
    """Discard only contradictions. Keep uncertain guards with their evidence."""
    info, checks = control
    if info.get("reachable") is False:
        return None
    required = []
    for pc, when, value, byte in checks:
        arg = argument(value, inputs)
        check = dict(statement=pc, when=when, argument=arg)
        if value["kind"] == "parameter":
            check["parameter"] = value["name"]
        if byte is not None:
            check["notEqualByte"] = byte
        literal = arg.get("value") if arg["kind"] == "literal" else None
        if byte is not None:
            literal = literal != byte if type(literal) is int else None
        if type(literal) is bool:
            if literal != when:
                return None
            check["matched"] = True
        required.append(check)
    return dict(info, required=required)
