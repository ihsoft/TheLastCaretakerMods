"""Bounded, call-site-specific Blueprint values and possible state changes."""

from collections import Counter
from copy import copy
from dataclasses import dataclass, replace

from tools import asset_arguments, asset_call_sites, asset_conditions, asset_control, asset_values


@dataclass
class Frame:
    trace: asset_values.Trace
    inputs: dict
    active: tuple
    persistent: dict

    def control(self, pc):
        return asset_conditions.apply(asset_conditions.control(self.trace, pc), self.inputs)

    def allows(self, pc, outcome):
        return asset_conditions.allows(self.trace, self.inputs, pc, outcome)

    def operand(self, value):
        if value["kind"] == "local" and value.get("stop") == "no-definition" and value["name"] in self.persistent:
            saved = self.persistent[value["name"]]
            return dict(asset_conditions.argument(saved["value"], {}), via=value["name"], frameCopy=saved["statement"])
        return asset_conditions.argument(value, self.inputs)


def _persistent(trace, site, dest):
    """Carry only consecutive event-stub copies addressed to this exact export."""
    if dest.entry is None:
        return {}
    result = {}
    i = int(site["field"].split("/")[2])
    while i and trace.script[i].get("StatementIndex") not in trace.labels:
        i -= 1
        node = trace.script[i]
        if node["Token"] != "EX_LetValueOnPersistentFrame":
            break
        prop = node.get("DestinationProperty") or {}
        if (prop.get("Owner") or {}).get("ObjectPath") != f"{dest.package}.{dest.ordinal}":
            continue
        name = (prop.get("Property") or {}).get("Name")
        if name and name not in result:
            result[name] = dict(statement=node.get("StatementIndex"), field=f"/ScriptBytecode/{i}",
                                value=trace.value(node.get("AssignmentExpression"), i, 2))
    return result


class Analysis:
    def __init__(self, graph, native, args):
        self.graph, self.native, self.args = graph, native, args
        self.limit = args.limit or 20
        self.cache = {}
        self.joins = set()
        self.stops = Counter()
        self.skipped = Counter()
        self.remaining = 4096
        self.truncated = False

    def trace(self, fn):
        # Event entries share the same decoded body, but never share reachability.
        key = replace(fn, entry=None) if fn.entry is not None else fn
        if key not in self.cache:
            self.cache[key] = asset_values.Trace(self.graph, key, self.native, sites=True)
        trace = self.cache[key]
        if fn.entry is None:
            return trace
        event = copy(trace)
        event.fn = fn
        event.flow = asset_control.Flow(trace.flow.code, fn.entry)
        event.priors = {}
        return event

    def stop(self, reason):
        self.stops[reason] += 1
        return reason

    def enter(self, frame, dest, site, values):
        if dest in frame.active:
            return None, self.stop("cycle")
        if len(frame.active) > self.args.hops:
            return None, self.stop("hops")
        if dest.state != "decoded":
            return None, self.stop(dest.state)
        if dest.name.startswith("ExecuteUbergraph_") and dest.entry is None:
            return None, self.stop("missing-entry")
        if self.remaining <= 0:
            self.truncated = True
            return None, self.stop("expansion-limit")
        self.remaining -= 1
        inputs = {name: frame.operand(value) for name, value in values.items()}
        saved = _persistent(frame.trace, site, dest)
        return Frame(self.trace(dest), inputs, frame.active + (dest,), saved), None

    def definition(self, frame, row):
        control = frame.control(row["statement"])
        if control is not None:
            return dict(row, control=control, value=self.value(frame, row["value"], row.get("output")))

    def outputs(self, frame, param):
        """An earlier write overwritten on all paths cannot supply a call result."""
        trace, name = frame.trace, param["name"]
        rows, seen, gaps = [], set(), set(trace.flow.gaps)
        for i, node in enumerate(trace.script):
            if node["Token"] != "EX_Return" or frame.control(node["StatementIndex"]) is None:
                continue
            expr = node.get("Expression")
            if (param["direction"] == "return" and expr and expr["Token"] != "EX_Nothing"
                    and asset_values._local(expr) != name):
                rows.append(dict(kind="return", statement=node["StatementIndex"], field=f"/ScriptBytecode/{i}",
                                 value=trace.value(expr, i, self.args.depth)))
                continue
            indices, stops = trace.reaching(node["StatementIndex"], name, frame.allows)
            gaps.update(stops)
            for j in indices:
                if j not in seen:
                    rows.append(trace.definition(j, name, self.args.depth))
                    seen.add(j)
        results = []
        for row in rows:
            if len(results) >= self.limit:
                self.truncated = True
                break
            if result := self.definition(frame, row):
                results.append(result)
        if not results and not gaps:
            gaps.add("no-reaching-write")
        self.stops.update(gaps)
        return dict(output=name, definitions=results, gaps=sorted(gaps))

    def value(self, frame, value, output=None):
        result = dict(value)
        kind = value["kind"]
        if kind == "parameter" and value.get("name") in frame.inputs and not value.get("source"):
            if value.get("direction") == "in" or value.get("stop") == "no-definition":
                result["argument"] = frame.inputs[value["name"]]
        if kind == "local" and value.get("stop") == "no-definition" and value["name"] in frame.persistent:
            result["frameCopy"] = frame.persistent[value["name"]]
            result.pop("stop")
            result.pop("gaps", None)
        for key in ("base", "receiver", "value"):
            if key in value and (key != "value" or kind == "cast"):
                result[key] = self.value(frame, value[key])
        if "source" in value:
            src = value["source"]
            result["source"] = dict(src, value=self.value(frame, src["value"], src.get("output")))
        if self.args.action == "origins" and value.get("candidates") and kind in ("local", "parameter"):
            result["alternatives"] = self.alternatives(frame, value)
        if kind != "call" or "site" not in value:
            return result
        site = value["site"]
        edge, dest = frame.trace.by_field[site["field"]]
        inputs = value.get("inputs", {})
        result["inputs"] = {name: self.value(frame, arg) for name, arg in inputs.items()}
        # Effects traverse the calls themselves. Expanding the same callee
        # backwards for every write can consume the budget before the next site.
        if self.args.action == "effects":
            if not dest:
                result["boundary"] = edge["match"]
            return result
        if not dest:
            result["boundary"] = self.stop(edge["match"])
        elif "stop" in value:
            result["boundary"] = self.stop(value["stop"])
        else:
            child, reason = self.enter(frame, dest, site, inputs)
            if child is None:
                result["boundary"] = reason
            else:
                params = child.trace.params
                selected = params.get(output) if output else next(
                    (p for p in params.values() if p["direction"] == "return"), None)
                if selected:
                    result["result"] = self.outputs(child, selected)
                else:
                    result["boundary"] = self.stop("no-return")
        return result

    def alternatives(self, frame, value):
        """Keep each possible definition and the original gaps at a control-flow join."""
        trace, slot = frame.trace, value["name"]
        rows = []
        for pc in value["candidates"]:
            key = trace.fn, pc, slot
            if key in self.joins:
                rows.append(dict(statement=pc, stop=self.stop("loop")))
                continue
            if len(self.joins) >= self.args.depth or len(rows) >= self.limit or self.remaining <= 0:
                self.truncated = True
                self.stop("alternative-limit")
                break
            self.remaining -= 1
            self.joins.add(key)
            row = trace.definition(trace.flow.index[pc], slot, self.args.depth)
            if result := self.definition(frame, row):
                rows.append(result)
            self.joins.remove(key)
        return rows

    def incoming(self, frame, param, root=False):
        trace = frame.trace
        filters = (self.args.caller_package, self.args.caller) if root else ()
        rows, total = [], 0
        for caller, site, match, _ in asset_arguments.incoming(self.graph, trace.fn, self.skipped, *filters):
            total += 1
            if len(rows) >= self.limit:
                self.truncated = True
                continue
            row = dict(caller=caller.describe(), site=site, match=match)
            rows.append(row)
            if caller in frame.active or len(frame.active) > self.args.hops or self.remaining <= 0:
                reason = "cycle" if caller in frame.active else "hops" if self.remaining else "expansion-limit"
                row["stop"] = self.stop(reason)
                self.truncated |= self.remaining <= 0
                continue
            self.remaining -= 1
            parent = Frame(self.trace(caller), {}, frame.active + (caller,), {})
            context = parent.control(site["statement"])
            if context is None:
                row["stop"] = self.stop("unreachable")
                continue
            row["control"] = context
            data = asset_arguments.map_operands(parent.trace, site, list(trace.params.values()), param, self.args.depth)
            if "stop" in data:
                row.update(data)
                self.stop(data["stop"])
                continue
            value = data["arguments"][param["name"]]["value"]
            row["value"] = self.value(parent, value)
            source = asset_conditions.operand_source(value)
            if source["kind"] == "parameter" and source.get("direction") == "in":
                row["forwarded"] = self.incoming(parent, parent.trace.params[source["name"]])
        if not total:
            self.stop("no-caller")
        return dict(total=total, results=rows, truncated=total > len(rows))

    def origins(self, root):
        args, trace = self.args, root.trace
        slot = args.names[2]
        param = next((p for p in trace.params.values() if p["name"].casefold() == slot.casefold()), None)
        if param and param["direction"] == "in":
            if args.at is not None or args.entry is not None:
                raise ValueError("Input parameters use incoming callers. Omit --at and --entry.")
            return dict(mode="incoming", variable=slot, **self.incoming(root, param, True))
        if args.caller or args.caller_package:
            raise ValueError("Caller filters apply only to incoming arguments.")
        info = dict(mode="definitions", variable=slot, gaps=sorted(trace.flow.gaps))
        indices = None
        if args.at is not None:
            if args.at not in trace.flow.index:
                raise ValueError(f"No statement at bytecode offset {args.at}")
            indices, stops = trace.reaching(args.at, slot)
            self.stops.update(stops)
            info.update(at=args.at, control=root.control(args.at))
        rows = [row for row in trace.definitions(slot, args.depth, param, indices)
                if root.control(row["statement"]) is not None]
        return dict(info, total=len(rows), results=[self.definition(root, row) for row in rows[:self.limit]],
                    truncated=len(rows) > self.limit)

    def changes(self, frame):
        trace = frame.trace
        rows = self.graph.db.execute("""SELECT statement,field,kind,target,owner,reference,handler
            FROM operations WHERE object_id=? AND kind IN ('write','subscribe','unsubscribe','clear','broadcast')
            ORDER BY rowid""", (trace.fn.key,))
        for pc, field, kind, name, owner, ref, handler in rows:
            if not self.matches(name):
                continue
            control = frame.control(pc)
            if control is None:
                continue
            i = int(field.split("/")[2])
            row = dict(kind=kind, target=name, owner=owner, reference=ref, field=field, statement=pc, control=control)
            if kind == "write":
                node, _ = asset_call_sites._call(trace.script, field)
                base = node
                while base.get("Token") == "EX_StructMemberContext":
                    base = base.get("StructExpression") or {}
                if asset_values._local(base):
                    param = trace.params.get(asset_values._local(base))
                    if not param or param["direction"] not in ("out", "inout"):
                        continue
                statement = asset_values._unwrap(trace.script[i])
                row["destination"] = trace.destination(asset_values._destination(statement) or node, i)
                if statement.get("Expression"):
                    row["value"] = self.value(frame, trace.value(statement["Expression"], i, self.args.depth))
            else:
                row["handler"] = handler
            yield row
        for name, param in trace.params.items():
            if param["direction"] in ("out", "inout") and self.matches(name):
                for row in trace.definitions(name, self.args.depth, param):
                    if result := self.definition(frame, row):
                        yield dict(result, target=name, kind="output", direction=param["direction"])

    def matches(self, name):
        return not self.args.target or (name or "").casefold() == self.args.target.casefold()

    def effects(self, frame, path):
        trace = frame.trace
        self.stops.update(trace.flow.gaps)
        for change in self.changes(frame):
            yield dict(change, function=trace.fn.describe(), path=path)
        for edge, dest in trace.by_field.values():
            site = edge["site"]
            control = frame.control(site["statement"])
            if control is None:
                continue
            if not dest:
                self.stop(edge["match"])
                continue
            params = asset_values.signature(self.graph.db, dest.key)
            data = asset_arguments.map_operands(trace, site, params, None, self.args.depth)
            if "stop" in data:
                self.stop(data["stop"])
                continue
            inputs = {name: arg["value"] for name, arg in data["arguments"].items() if "value" in arg}
            child, _ = self.enter(frame, dest, site, inputs)
            if child is None:
                continue
            for name, arg in inputs.items():
                if arg["kind"] == "local" and arg.get("stop") == "no-definition" and arg["name"] in frame.persistent:
                    data["arguments"][name]["value"] = self.value(frame, arg)
            step = dict(edge, source=trace.fn.describe(), control=control, arguments=data["arguments"])
            if child.persistent:
                step["frameCopies"] = child.persistent
            yield from self.effects(child, path + [step])


def query(db, args, game, source):
    graph, target, native, result = asset_arguments.prepare(db, args, game, source)
    analysis = Analysis(graph, native, args)
    root = Frame(analysis.trace(target), {}, (target,), {})
    if target.name.startswith("ExecuteUbergraph_") and target.entry is None:
        raise ValueError("Select an ExecuteUbergraph event with --entry")
    if target.entry is not None and not root.trace.flow.states:
        raise ValueError("Cannot trace entry: " + ", ".join(sorted(root.trace.flow.gaps)))
    if args.action == "origins":
        result.update(analysis.origins(root))
    else:
        rows = []
        total = 0
        for change in analysis.effects(root, []):
            total += 1
            if total <= analysis.limit:
                rows.append(change)
        result.update(total=total, truncated=total > len(rows), results=rows)
    result.update(hops=args.hops, stops=dict(analysis.stops), skipped=dict(analysis.skipped))
    result["truncated"] |= analysis.truncated
    return result
