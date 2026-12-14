"""Blueprint parameter declarations and expression data for local value tracing."""

import json
import zlib

from tools import asset_call_sites, asset_control, asset_kismet as kismet


def create(db):
    db.execute("""CREATE TABLE IF NOT EXISTS function_data(
        object_id INTEGER PRIMARY KEY, signature TEXT NOT NULL, body BLOB NOT NULL)""")


def _parameters(obj):
    for prop in obj.get("ChildProperties") or ():
        flags = {f.strip() for f in (prop.get("PropertyFlags") or "").split("|")}
        if "Parm" not in flags:
            continue
        const = "ConstParm" in flags
        ref = "ReferenceParm" in flags
        if "ReturnParm" in flags:
            direction = "return"
        elif const:
            direction = "in"
        elif ref:
            direction = "inout"
        elif "OutParm" in flags:
            direction = "out"
        else:
            direction = "in"
        yield dict(name=prop.get("Name"), type=prop.get("Type"), direction=direction,
                   const=const, reference=ref, out="OutParm" in flags)


def store(db, key, obj, script, entries):
    # Keep signatures cheap to read when resolving a call. Load the original
    # expressions only for functions whose values are being traced.
    signature = json.dumps(list(_parameters(obj)), separators=(",", ":"))
    body = json.dumps([script, sorted(entries)], separators=(",", ":")).encode()
    db.execute("INSERT INTO function_data VALUES (?,?,?)", (key, signature, zlib.compress(body, 3)))


def signature(db, key):
    row = db.execute("SELECT signature FROM function_data WHERE object_id=?", (key,)).fetchone()
    if not row:
        raise ValueError("Missing Blueprint declaration. Resume the AssetNav build.")
    return json.loads(row[0])


def _local(expr):
    if expr and expr.get("Token") in ("EX_LocalVariable", "EX_LocalOutVariable"):
        return kismet._field(expr)[0]


def _unwrap(node):
    while node.get("Token") in kismet.CONTEXT:
        node = node.get("ContextExpression") or {}
    return node


def _destination(node):
    if node.get("Token", "").startswith("EX_Let"):
        return node.get("Variable")
    if node.get("Token") == "EX_BindDelegate":
        return node.get("Delegate")


class Trace:
    """Trace local definitions while preserving the selected event entry."""

    def __init__(self, graph, fn, native, *, sites=False):
        self.graph, self.fn, self.native = graph, fn, native
        db = graph.db
        self.params = {p["name"]: p for p in signature(db, fn.key)}
        body, = db.execute("SELECT body FROM function_data WHERE object_id=?", (fn.key,)).fetchone()
        self.script, entries = json.loads(zlib.decompress(body))
        self.labels = kismet._labels(self.script).union(entries)
        code = [asset_call_sites._instruction(node) for node in self.script]
        event = fn.name.startswith("ExecuteUbergraph_")
        self.flow = asset_control.Flow(code, fn.entry, event=event)
        self.resumes = asset_control.resume_sites(self.script, fn.name) if event else {}
        self.entries = sorted(set(entries).union(self.resumes))
        self.events = None
        self.calls = {}
        self.sites = {} if sites else None
        self.by_field = {} if sites else None
        self.priors = {}
        self.targets = {}
        self.outputs = {}
        self.writes = {}
        for edge, dest in graph.edges(fn, None):
            field = edge["site"]["field"]
            call, _ = asset_call_sites._call(self.script, field)
            if sites:
                self.sites[id(call)] = edge, dest
                self.by_field[field] = edge, dest
            params = self._inputs(edge, dest)
            args = call.get("Parameters") or []
            if params is not None and len(params) == len(args):
                self.calls[id(call)] = params
                if dest:
                    self.targets[id(call)] = dict(match=edge["match"], **dest.describe())
                i = int(field.split("/")[2])
                node = self.script[i]
                root = node.get("Expression") if node["Token"].startswith("EX_Let") else node
                if _unwrap(root or {}) is not call:
                    continue
                seen = set()
                for p, arg in zip(params, args):
                    slot = _local(arg)
                    if slot and p["direction"] in ("out", "inout"):
                        # Two outputs aliased to a single local have no unique source.
                        if slot in seen:
                            self.outputs.pop((i, slot), None)
                        else:
                            self.outputs[i, slot] = (call, p, field)
                            seen.add(slot)
        for i, node in enumerate(self.script):
            slot = _local(_destination(node))
            if slot:
                self.writes[i, slot] = node
                self.outputs.pop((i, slot), None)
        self.slots = {slot.casefold(): slot for _, slot in self.writes.keys() | self.outputs.keys()}

    def _inputs(self, edge, dest):
        if dest:
            return [p for p in signature(self.graph.db, dest.key) if p["direction"] != "return"]
        if not self.native or edge["match"] != "native":
            return
        target = edge["target"]
        row = self.graph.db.execute("SELECT declaration FROM class_methods WHERE owner=? AND name=?",
                                    (target["owner"], target["function"])).fetchone()
        if row:
            method = json.loads(row[0])
            if method.get("signature") == "decoded":
                return [dict(name=p["name"], direction="in" if p["const"] else
                             "inout" if p["reference"] else "out" if p["out"] else "in")
                        for p in method["parameters"]]

    def definition(self, i, slot, depth):
        node = self.script[i]
        result = dict(statement=node.get("StatementIndex"), field=f"/ScriptBytecode/{i}")
        if (i, slot) in self.outputs:
            call, param, field = self.outputs[i, slot]
            value = self.value(call, i, depth)
            return dict(result, kind=param["direction"], field=field, output=param["name"], value=value)
        if node["Token"] == "EX_BindDelegate":
            return dict(result, kind="bind", value=dict(kind="delegate", name=node.get("FunctionName")))
        return dict(result, kind="assignment", value=self.value(node.get("Expression"), i, depth))

    def definitions(self, slot, depth, parameter, indices=None):
        for i, name in sorted(self.writes.keys() | self.outputs.keys()):
            if name.casefold() == slot.casefold() and (indices is None or i in indices):
                yield self.definition(i, name, depth)
        if indices is None and parameter and parameter["direction"] == "return":
            for i, node in enumerate(self.script):
                expr = node.get("Expression")
                if (node["Token"] == "EX_Return" and expr and expr["Token"] != "EX_Nothing"
                        and _local(expr) != parameter["name"]):
                    yield dict(kind="return", field=f"/ScriptBytecode/{i}", statement=node.get("StatementIndex"),
                               value=self.value(expr, i, depth))

    def destination(self, expr, i):
        slot = _local(expr)
        if slot:
            return dict(kind="parameter" if slot in self.params else "local", name=slot)
        return self.value(expr, i, 0)

    def condition(self, pc, depth):
        i = self.flow.index[pc]
        return dict(statement=pc, field=f"/ScriptBytecode/{i}/BooleanExpression",
                    value=self.value(self.script[i].get("BooleanExpression"), i, depth))

    def control(self, pc, depth):
        flow = self.flow
        context = {}
        if "missing-entry" in flow.gaps:
            if self.events is None:
                self.events = {entry: asset_control.Flow(flow.code, entry) for entry in self.entries}
            matches = [entry for entry, event in self.events.items() if pc in event.states]
            gaps = {gap for event in self.events.values() for gap in event.gaps}
            if len(matches) != 1 or gaps:
                if len(matches) != 1:
                    gaps.add("multiple-entries" if matches else "missing-entry")
                return dict(gaps=sorted(gaps), entries=matches,
                            resumeEntries=[entry for entry in matches if entry in self.resumes])
            # These conditions start at the known entry. A latent callback
            # does not prove that its scheduling site ran or that it resumed.
            context["entry"] = matches[0]
            flow = self.events[matches[0]]
            if matches[0] in self.resumes:
                context["resumeSites"] = self.resumes[matches[0]]
        if flow.gaps:
            return dict(gaps=sorted(flow.gaps))
        if pc not in flow.states:
            return dict(reachable=False)
        return dict(**context, reachable=True, required=[
            dict(when=outcome, **self.condition(branch, depth)) for branch, outcome in flow.required(pc)])

    def reaching(self, pc, slot, allow=None):
        if self.flow.gaps:
            return [], sorted(self.flow.gaps)
        if pc not in self.flow.states:
            return [], ["unreachable"]
        slot = self.slots.get(slot.casefold(), slot)

        def classify(j):
            if (j, slot) in self.writes or (j, slot) in self.outputs:
                return "write"
            node = self.script[j]
            if node["Token"] in asset_control.BRANCHES and _local(node.get("BooleanExpression")):
                return None
            # A by-reference argument, nested assignment or container
            # update can replace the value without a known whole-slot write.
            if self._possible_write(node, slot):
                return "possible-write"

        if allow:
            return self.flow.reaching(pc, classify, allow)
        if (pc, slot) not in self.priors:
            self.priors[pc, slot] = self.flow.reaching(pc, classify)
        return self.priors[pc, slot]

    def _possible_write(self, node, slot):
        # An ordinary input passed by value cannot replace the local slot.
        # Keep nested aliases, mutable references and unknown signatures opaque.
        reads = set()
        for expr in kismet._expressions(node):
            # Reading the object to address its fields cannot replace the
            # object pointer. Copying a slot on the RHS is also a read.
            if expr["Token"] in kismet.CONTEXT:
                reads.add(id(expr.get("ObjectExpression")))
            elif expr["Token"].startswith("EX_Let"):
                reads.add(id(expr.get("Expression")))
            if id(expr) in self.calls:
                for arg, param in zip(expr.get("Parameters") or (), self.calls[id(expr)]):
                    if param["direction"] == "in" and _local(arg) == slot:
                        reads.add(id(arg))
            if _local(expr) == slot and id(expr) not in reads:
                return True
        return False

    def _prior(self, i, slot, depth):
        pc = self.script[i].get("StatementIndex")
        if not self.flow.gaps and pc in self.flow.states:
            slot = self.slots.get(slot.casefold(), slot)
            indices, stops = self.reaching(pc, slot)
            if len(indices) == 1 and not stops:
                return dict(source=self.definition(indices[0], slot, depth))
            if indices:
                return dict(stop="entry-or-join", candidates=[self.flow.code[j][0] for j in indices],
                            gaps=stops)
            return dict(stop=stops[0] if len(stops) == 1 else "entry-or-join", gaps=stops)
        # Without an event entry or complete transfers, retain local evidence only.
        for j in range(i-1, -1, -1):
            if self.script[j+1].get("StatementIndex") in self.labels:
                return dict(stop="entry-or-join")
            node = self.script[j]
            if node["Token"] not in kismet.FALLTHROUGH:
                return dict(stop="control-flow")
            if (j, slot) in self.writes or (j, slot) in self.outputs:
                return dict(source=self.definition(j, slot, depth))
            # A call can mutate its arguments. Do not propagate through
            # unknown aliases, nested writes or partial container updates.
            if any(_local(e) == slot for e in kismet._expressions(node)):
                return dict(stop="possible-write")
        return dict(stop="no-definition")

    def value(self, expr, i, depth):
        if not expr:
            return dict(kind="unknown")
        token = expr.get("Token")
        slot = _local(expr)
        if slot:
            param = self.params.get(slot)
            value = dict(kind="parameter" if param else "local", name=slot)
            if param:
                value["direction"] = param["direction"]
            if not param or param["direction"] != "in":
                value.update(self._prior(i, slot, depth-1) if depth else dict(stop="depth"))
            return value
        if token in ("EX_True", "EX_False"):
            return dict(kind="literal", value=token == "EX_True")
        if token in ("EX_IntZero", "EX_IntOne"):
            return dict(kind="literal", value=int(token == "EX_IntOne"))
        if token in ("EX_NoObject", "EX_NoInterface"):
            return dict(kind="literal", value=None)
        if "Const" in (token or "") and "Value" in expr:
            return dict(kind="literal", value=expr["Value"])
        if token == "EX_Self":
            return dict(kind="self")
        if token == "EX_InstanceDelegate":
            return dict(kind="delegate", name=expr.get("FunctionName"))
        if token in ("EX_InstanceVariable", "EX_DefaultVariable", "EX_StructMemberContext"):
            name, owner, ref = kismet._field(expr)
            result = dict(kind="member", name=name, owner=owner, reference=ref)
            if "StructExpression" in expr:
                result["base"] = self.value(expr["StructExpression"], i, depth)
            return result
        if token in kismet.CONTEXT:
            result = self.value(expr.get("ContextExpression"), i, depth)
            result["receiver"] = self.value(expr.get("ObjectExpression"), i, depth)
            return result
        if token in kismet.CALLS:
            name, owner, ref = kismet._target(expr.get("Function"))
            result = dict(kind="call", name=name, owner=owner, reference=ref)
            if self.sites is not None and id(expr) in self.sites:
                result["site"] = self.sites[id(expr)][0]["site"]
            if id(expr) in self.targets:
                result["implementation"] = self.targets[id(expr)]
            params = self.calls.get(id(expr))
            if depth and params is not None:
                result["inputs"] = {p["name"]: self.value(arg, i, depth-1)
                                    for arg, p in zip(expr.get("Parameters") or [], params)
                                    if p["direction"] != "out"}
            else:
                result["stop"] = "unknown-signature" if depth else "depth"
            return result
        if token in ("EX_DynamicCast", "EX_Cast") and expr.get("Target"):
            return dict(kind="cast", value=self.value(expr["Target"], i, depth))
        return dict(kind="unknown", token=token)
