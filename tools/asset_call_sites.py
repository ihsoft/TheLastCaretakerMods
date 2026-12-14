"""Store call receivers and entry-specific routing for compiled Blueprint events."""

import json

from tools import asset_control, asset_kismet


def create(db):
    db.execute("""CREATE TABLE IF NOT EXISTS call_info(
        object_id INTEGER NOT NULL, field TEXT NOT NULL, receiver TEXT NOT NULL, entry INTEGER,
        PRIMARY KEY(object_id,field)) WITHOUT ROWID""")
    db.execute("""CREATE TABLE IF NOT EXISTS ubergraphs(
        object_id INTEGER PRIMARY KEY, instructions TEXT NOT NULL)""")


def _receiver(expr):
    if expr.get("Token") == "EX_Self":
        return "self"
    # A virtual call in a context can address another instance even if
    # its token is LocalVirtualFunction. Never infer self from that token.
    prop = (expr.get("Variable") or {}).get("Property") or {}
    cls = prop.get("PropertyClass") or {}
    return cls.get("ObjectPath") or "unknown"


def _call(script, field):
    node, receiver = script, "self"
    for part in field.split("/")[2:]:
        if isinstance(node, list):
            node = node[int(part)]
        else:
            if part == "ContextExpression" and node.get("Token") in asset_kismet.CONTEXT:
                receiver = _receiver(node.get("ObjectExpression") or {})
            node = node[part.replace("~1", "/").replace("~0", "~")]
    return node, receiver


def _instruction(node):
    token = node["Token"]
    arg = node.get("CodeOffset")
    if token == "EX_PushExecutionFlow":
        arg = node.get("PushingAddress")
    elif token == "EX_ComputedJump":
        expr = node.get("CodeOffsetExpression") or {}
        arg = asset_kismet._field(expr)[0] if expr.get("Token") == "EX_LocalVariable" else None
    return node.get("StatementIndex"), token, arg


def store(db, key, name, script, sites):
    if (name or "").startswith("ExecuteUbergraph_"):
        flow = [_instruction(node) for node in script]
        db.execute("INSERT INTO ubergraphs VALUES (?,?)", (key, json.dumps(flow, separators=(",", ":"))))
    for _, field, _, site in sites:
        if site.kind != "call" or (site.reference or "").startswith("/Script/"):
            continue
        node, receiver = _call(script, field)
        entry = None
        if (site.name or "").startswith("ExecuteUbergraph_"):
            args = node.get("Parameters")
            if args and args[0].get("Token") == "EX_IntConst" and type(args[0].get("Value")) is int:
                entry = args[0]["Value"]
        db.execute("INSERT INTO call_info VALUES (?,?,?,?)", (key, field, receiver, entry))


def reachable(instructions, entry):
    """Follow explicit VM transfers from a single event entry. Do not evaluate conditions."""
    flow = asset_control.Flow(instructions, entry)
    return set(flow.states), flow.gaps
