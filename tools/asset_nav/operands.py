"""Join Blueprint call operands to the resolved declaration and inspect local definitions."""

from collections import Counter

from . import call_sites, calls, control, native as asset_native, values as asset_values
from .graph import package_key
from .selection import PackagePage


ACTIONS = {"arguments": "Map incoming Blueprint calls to parameters and output destinations",
           "origins": "Trace a Blueprint parameter or local slot",
           "effects": "Trace potential Blueprint writes and event operations through calls",
           "flow": "Inspect Blueprint branches or conditions to reach a statement"}


def arguments(command):
    for action, title in ACTIONS.items():
        cmd = command(action, title, "asset function variable" if action == "origins" else "asset function")
        if action in ("arguments", "origins"):
            cmd.option("caller_package", help="restrict incoming calls to a source package")
            cmd.option("caller", help="restrict incoming calls to an exact function name")
        if action in ("origins", "effects"):
            cmd.option("hops", type=int, choices=range(9), default=3 if action == "effects" else 0,
                       help="Blueprint call boundaries (default 3 for effects, 0 for origins)")
        if action == "effects":
            cmd.option("target", help="only show changes to this field, output slot or event")
        if action != "arguments":
            cmd.option("entry", type=int, help="event offset inside ExecuteUbergraph")
        if action in ("origins", "flow"):
            cmd.option("at", type=int, help="inspect control or reaching writes before this statement offset")
        depth = 5 if action == "effects" else 3
        cmd.option("depth", type=int, choices=range(1, 9), default=depth,
                   help=f"maximum local definition and call input expansions (default {depth})")


def incoming(graph, target, skipped, caller_package=None, caller_name=None):
    source = package_key(graph.db, caller_package)[1] if caller_package else None
    rows = graph.db.execute("""SELECT o.id,p.name,o.ordinal,o.name,s.state,a.field,a.statement,a.token,
            a.reference,i.receiver,i.entry FROM operations a JOIN objects o ON o.id=a.object_id
            JOIN packages p ON p.id=o.src JOIN scripts s ON s.object_id=o.id
            LEFT JOIN call_info i USING(object_id,field)
            WHERE a.kind='call' AND a.target=? AND (? IS NULL OR p.name=?)
            AND (? IS NULL OR o.name=? COLLATE NOCASE) ORDER BY p.name,o.ordinal,a.rowid""",
                            (target.name, source, source, caller_name, caller_name))
    for key, package, ordinal, name, state, field, pc, token, ref, receiver, entry in rows:
        caller = calls.Function(key, package, ordinal, name, state, package, None)
        dest, match = graph.resolve(caller, token, target.name, ref, receiver, entry)
        if not dest or dest.key != target.key:
            skipped["other-implementation" if dest else match] += 1
            continue
        yield caller, dict(field=field, statement=pc, token=token), match, dest


def incoming_page(graph, target, skipped, limit, owners, *filters):
    hits = PackagePage(limit, owners)
    for hit in incoming(graph, target, skipped, *filters):
        hits.add(hit[0].package, hit)
    return hits.result()


def map_operands(trace, site, signature, selected, depth):
    field = site["field"]
    i = int(field.split("/")[2])
    call, _ = call_sites._call(trace.script, field)
    operands = call.get("Parameters") or []
    inputs = [p for p in signature if p["direction"] != "return"]
    if len(inputs) != len(operands):
        return dict(stop="argument-count", expected=len(inputs), actual=len(operands))
    values = {}
    for index, (p, expr) in enumerate(zip(inputs, operands)):
        if selected and p != selected:
            continue
        value = values[p["name"]] = dict(index=index, direction=p["direction"])
        if p["direction"] != "out":
            value["value"] = trace.value(expr, i, depth)
        if p["direction"] in ("out", "inout"):
            value["destination"] = trace.destination(expr, i)
    for param in signature:
        if param["direction"] != "return" or (selected and param != selected):
            continue
        node = trace.script[i]
        result = values[param["name"]] = dict(direction="return")
        if asset_values._unwrap(node.get("Expression") or {}) is call and asset_values._destination(node):
            result["destination"] = trace.destination(node["Variable"], i)
        else:
            result["stop"] = "no-direct-assignment"
    return dict(arguments=values)


def _local(trace, args, result, selected, limit):
    flow = trace.flow
    if "missing-entry" in flow.gaps and (args.action == "flow" or args.at is not None):
        raise ValueError("Select an ExecuteUbergraph event with --entry")
    if trace.fn.entry is not None and not flow.states:
        raise ValueError("Cannot trace event entry: " + ", ".join(sorted(flow.gaps)))
    if args.at is not None and args.at not in flow.index:
        raise ValueError(f"No statement at bytecode offset {args.at}")
    result["gaps"] = sorted(flow.gaps)
    if trace.fn.entry in trace.resumes:
        result["resumeSites"] = trace.resumes[trace.fn.entry]
    if args.at is not None:
        result.update(at=args.at, control=trace.control(args.at, args.depth))
    if args.action == "flow":
        offsets = [args.at] if args.at is not None else [
            pc for pc, token, _ in flow.code if pc in flow.states and token in control.BRANCHES]
        rows = []
        for pc in offsets[:limit]:
            i = flow.index[pc]
            token = flow.code[i][1]
            row = dict(statement=pc, field=f"/ScriptBytecode/{i}", token=token, successors=flow.successors(pc))
            if token in control.BRANCHES:
                row["condition"] = trace.condition(pc, args.depth)
            rows.append(row)
        return dict(result, visited=len(flow.states), total=len(offsets), results=rows, truncated=len(offsets) > limit)

    indices = None
    if args.at is not None:
        indices, result["stops"] = trace.reaching(args.at, result["variable"])
    rows = list(trace.definitions(result["variable"], args.depth, selected, indices))
    if trace.fn.entry is not None and not flow.gaps:
        rows = [r for r in rows if r["statement"] in flow.states]
    for row in rows[:limit]:
        row["control"] = trace.control(row["statement"], args.depth)
    return dict(result, mode="definitions", total=len(rows), results=rows[:limit], truncated=len(rows) > limit)


def prepare(db, args, game, source):
    report = asset_native.checked_report(db, game, source)
    graph = calls.Graph(db)
    _, package, _ = package_key(db, args.names[0])
    entry = getattr(args, "entry", None)
    target, reason = graph.lookup(package, args.names[1], entry)
    if not target:
        raise ValueError(f"Cannot find Blueprint declaration: {reason} in {package}")
    if entry is not None and not target.name.startswith("ExecuteUbergraph_"):
        raise ValueError("Use --entry only for ExecuteUbergraph")
    signature = asset_values.signature(db, target.key)
    native = report["status"] == "indexed"
    result = dict(function=target.describe(), state=target.state, signature=signature,
                  evidence="static", registration=report["status"])
    return graph, target, native, result


def query(db, args, game, source):
    graph, target, native, result = prepare(db, args, game, source)
    signature = result["signature"]
    limit = args.limit or 20
    selected = None
    if args.action == "flow":
        return _local(asset_values.Trace(graph, target, native), args, result, None, limit)
    if args.action == "origins":
        slot = args.names[2]
        selected = next((p for p in signature if p["name"].casefold() == slot.casefold()), None)
        result["variable"] = slot
        if not selected or selected["direction"] != "in":
            if args.caller or args.caller_package:
                raise ValueError("Caller filters apply to incoming arguments. Use arguments for output destinations.")
            return _local(asset_values.Trace(graph, target, native), args, result, selected, limit)
        if args.at is not None or target.entry is not None:
            raise ValueError("Use --at and --entry for local definitions. Input parameters show incoming calls.")
    skipped, rows = Counter(), []
    trace = None
    hits = incoming_page(graph, target, skipped, limit, (source or {}).get("modOwners"), args.caller_package, args.caller)
    for caller, site, match, _ in hits.pop("results"):
        if trace is None or trace.fn != caller:
            trace = asset_values.Trace(graph, caller, native)
        rows.append(dict(caller=caller.describe(), site=site, match=match,
                         control=trace.control(site["statement"], args.depth),
                         **map_operands(trace, site, signature, selected, args.depth)))
    return dict(result, mode="incoming", **hits, results=rows, skipped=dict(skipped))
