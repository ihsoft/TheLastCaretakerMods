"""Trace delegate inputs back to Blueprint binds, retaining the caller at every hop."""

from collections import Counter
from dataclasses import dataclass

from tools import asset_arguments, asset_call_sites, asset_calls, asset_conditions, asset_values


@dataclass
class Hop:
    trace: asset_values.Trace
    site: dict
    match: str
    destination: asset_calls.Function
    operands: dict
    control: tuple


def _route(chain, sink, handler, evidence):
    # The same wrapper may be called with different switches and handlers.
    # Substitute each caller's arguments only along its own chain.
    inputs, calls = {}, []
    receiver = None
    for hop, parameter in reversed(chain):
        caller = receiver or hop.trace.fn
        receiver = hop.destination
        match = hop.match
        if caller.receiver != hop.trace.fn.package:
            # An inherited wrapper can dispatch a self call to a child override.
            # Never attach its handler to the base implementation in that case.
            for edge, dest in hop.trace.graph.edges(caller, None):
                if edge["site"]["field"] == hop.site["field"]:
                    if not dest or dest.key != receiver.key:
                        return None
                    match, receiver = edge["match"], dest
                    break
        context = asset_conditions.apply(hop.control, inputs)
        if context is None:
            return
        calls.append(dict(**caller.describe(), site=hop.site, match=match, parameter=parameter, control=context))
        values = hop.operands.get("arguments", {})
        inputs = {name: asset_conditions.argument(arg["value"], inputs)
                  for name, arg in values.items() if "value" in arg}
    context = asset_conditions.apply(sink, inputs)
    if context is not None:
        return dict(handler=handler, calls=calls, control=context, **evidence)


class Resolver:
    """Query-only expansion of sites without a locally indexed handler."""

    def __init__(self, db, depth):
        self.graph = asset_calls.Graph(db)
        self.depth = depth
        self.traces = {}
        self.callers = {}
        self.limited = False

    def _trace(self, fn):
        if fn not in self.traces:
            self.traces[fn] = asset_values.Trace(self.graph, fn, native=False)
        return self.traces[fn]

    def _incoming(self, fn):
        if fn not in self.callers:
            signature = asset_values.signature(self.graph.db, fn.key)
            sites, skipped = [], Counter()
            for caller, site, match, dest in asset_arguments.incoming(self.graph, fn, skipped):
                trace = self._trace(caller)
                data = asset_arguments.map_operands(trace, site, signature, None, 4)
                sites.append(Hop(trace, site, match, dest, data, asset_conditions.control(trace, site["statement"])))
            self.callers[fn] = sites, skipped
        return self.callers[fn]

    def _follow(self, trace, value, chain, seen, sink, skipped):
        source = value.get("source")
        while source and source["kind"] == "assignment":
            value = source["value"]
            source = value.get("source")
        origin = asset_conditions.operand_source(value)
        if origin["kind"] == "delegate" and origin.get("name"):
            binding = dict(**trace.fn.describe())
            if source and source["kind"] == "bind":
                i = int(source["field"].split("/")[2])
                binding.update(field=source["field"], statement=source["statement"],
                               receiver=trace.value(trace.script[i].get("ObjectTerm"), i, 0))
            else:
                binding.update(receiver=dict(kind="self"))
            yield _route(chain, sink, origin["name"], dict(binding=binding))
            return
        name = origin.get("name")
        param = trace.params.get(name)
        key = trace.fn.key, name
        if (origin["kind"] != "parameter" or not param or param["type"] != "DelegateProperty"
                or param["direction"] != "in"):
            yield _route(chain, sink, None, dict(stop=origin.get("stop", "unknown-delegate"),
                                                 operand=asset_conditions.argument(origin, {})))
        elif key in seen or len(chain) >= self.depth:
            yield _route(chain, sink, None, dict(stop="cycle" if key in seen else "depth"))
        else:
            sites, omissions = self._incoming(trace.fn)
            skipped.update(omissions)
            if not sites:
                yield _route(chain, sink, None, dict(stop="no-caller"))
            for hop in sites:
                path = chain + [(hop, name)]
                if "stop" in hop.operands:
                    yield _route(path, sink, None, dict(stop=hop.operands["stop"]))
                else:
                    yield from self._follow(hop.trace, hop.operands["arguments"][name]["value"], path,
                                            seen | {key}, sink, skipped)

    def expand(self, row, key, target, limit):
        fn = asset_calls.Function(key, row["package"], row["ordinal"], row["source"],
                                  "decoded", row["package"], None)
        trace = self._trace(fn)
        field = row["field"]
        node, _ = asset_call_sites._call(trace.script, field)
        value = trace.value(node.get("Delegate"), int(field.split("/")[2]), 4)
        sink = asset_conditions.control(trace, row["statement"])
        by_event = (row["target"] or "").casefold() == target.casefold()
        skipped, routes = Counter(), []
        total = unresolved = 0
        for i, route in enumerate(self._follow(trace, value, [], set(), sink, skipped)):
            if i >= 10000:
                self.limited = True
                skipped["route-limit"] += 1
                break
            if not route or not (by_event or (route["handler"] or "").casefold() == target.casefold()):
                continue
            total += 1
            unresolved += route["handler"] is None
            if len(routes) < limit:
                routes.append(route)
        if by_event or total:
            row["propagation"] = dict(evidence="static", total=total, unresolved=unresolved, routes=routes,
                                      skipped=skipped, truncated=total > limit or bool(skipped["route-limit"]))
            return True
        return False
