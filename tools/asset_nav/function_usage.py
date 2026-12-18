"""Resolve one implementation before joining its direct calls and potential effects."""

from collections import Counter
import json

from . import behavior, calls, logic, native, native_fields, operands, values
from .selection import page
from .usage import native_gap, operations


def _other_scripts(db, name, selected, limit, providers):
    rows = db.execute("""SELECT p.name,o.ordinal,o.name,s.state,o.id
        FROM scripts s JOIN objects o ON o.id=s.object_id JOIN packages p ON p.id=o.src
        WHERE o.name=? COLLATE NOCASE ORDER BY p.name,o.ordinal""", (name,))
    return page([dict(package=p, ordinal=i, function=n, state=state)
                 for p, i, n, state, key in rows if not selected or key != selected.key], limit, providers)


def _native_callers(db, owner, name, entry, limit):
    # callMatches contains only direct transfers to unique registered targets.
    # A shared thunk or a name in a delegate registration is not a call edge.
    if not entry.get("targetRva") or entry.get("scan") == "shared-target":
        return None
    rows = db.execute("""SELECT e.owner,e.name,json_extract(e.evidence,'$.scan'),
                                json_extract(c.value,'$.callRva')
        FROM native_entries e JOIN json_each(e.evidence,'$.callMatches') c
        WHERE json_extract(c.value,'$.owner')=? COLLATE NOCASE
          AND json_extract(c.value,'$.name')=? COLLATE NOCASE
          AND json_extract(c.value,'$.targetRva')=?
        ORDER BY e.owner,e.name,c.key""", (owner, name, entry["targetRva"]))
    return page([dict(owner=o, name=n, scan=scan, callRva=rva) for o, n, scan, rva in rows], limit)


def _native(db, report, declaration, limit):
    if not declaration["native"]:
        return dict(status="non-native")
    if reason := native_gap(report):
        return dict(status="unavailable", reason=reason)
    owner, name = declaration["owner"], declaration["name"]
    row = db.execute("SELECT evidence FROM native_entries WHERE owner=? AND name=?", (owner, name)).fetchone()
    if not row:
        return dict(status="no-dispatch")
    entry = json.loads(row[0])
    outgoing = entry.pop("callMatches", None)
    return dict(status="indexed", dispatch=entry, scans=report["behavior"]["scans"],
                callers=_native_callers(db, owner, name, entry, limit),
                calls=page(outgoing, limit) if outgoing is not None else None,
                writes=native_fields.for_method(db, owner, name, limit, writes_only=True),
                delegateOperations=behavior._contained_sites(db, entry, limit))


def _blueprint(graph, fn, limit, providers):
    scope, gaps = graph.scope(fn)
    if fn.entry is not None and gaps and not scope:
        raise ValueError("Cannot trace entry: " + ", ".join(sorted(gaps)))
    skipped = Counter()
    incoming = []
    for caller, site, match, dest in operands.incoming(graph, fn, skipped):
        if fn.entry is not None and dest.entry != fn.entry:
            skipped["other-entry" if dest.entry is not None else "missing-entry"] += 1
            continue
        incoming.append(dict(source=caller.describe(), site=site, match=match, target=dest.describe()))
    outgoing = [edge for edge, _ in graph.edges(fn, scope)]
    writes, delegates = [], []
    rows = graph.db.execute("""SELECT statement,field,token,kind,target,owner,reference,handler,binding
        FROM operations WHERE object_id=? AND kind IN ('write','subscribe','unsubscribe','clear','broadcast')
        ORDER BY rowid""", (fn.key,))
    for pc, field, token, kind, target, owner, ref, handler, binding in rows:
        if scope is not None and pc not in scope:
            continue
        site = dict(statement=pc, field=field, token=token, kind=kind, target=target, owner=owner, reference=ref)
        if kind == "write":
            writes.append(site)
        else:
            delegates.append(dict(site, handler=handler, binding=binding))
    body = dict(**fn.describe(), state=fn.state, parameters=values.signature(graph.db, fn.key),
                gaps=sorted(gaps), calls=page(outgoing, limit),
                writes=page(writes, limit), delegateOperations=page(delegates, limit))
    callers = page(incoming, limit, providers, lambda row: row["source"]["package"])
    return dict(status="resolved", blueprint=body, blueprintCallers=callers,
                skippedCallers=dict(skipped), native=dict(status="blueprint-implementation"))


def query(db, args, game, source):
    report = native.checked_report(db, game, source)
    subject, name = args.names
    limit = args.limit or 20
    providers = source.get("modOwners")
    chain, stop = native._lineage(db, subject)
    graph = calls.Graph(db)
    fn = reason = None
    if "package" in chain[0]:
        fn, reason = graph.lookup(chain[0]["package"], name, args.entry)
    declarations = list(native._methods(db, None, name)) if report["status"] == "indexed" else []
    by_owner = {d["owner"].casefold(): d for d in declarations}
    matches = [by_owner[c["name"].casefold()] for c in chain
               if c["mapped"] and c["name"].casefold() in by_owner]
    others = [dict(owner=d["owner"], name=d["name"]) for d in declarations if d not in matches]
    result = dict(evidence="static", lineage=chain, stoppedAt=stop, logicCoverage=logic.counts(db),
                  reflection=report["status"], declarations=matches, sameNameDeclarations=page(others, limit),
                  sameNameBlueprints=_other_scripts(db, name, fn, limit, providers))
    if reason == "ambiguous-function":
        return dict(result, status="ambiguous", reason=reason)
    if bool(fn and fn.name.startswith("ExecuteUbergraph_")) != (args.entry is not None):
        raise ValueError("Use --entry only for ExecuteUbergraph, where an event offset is required")
    if fn:
        # A registered base event can have a Blueprint override. Its native body
        # and direct callers belong to the base, even when the names agree.
        return dict(result, **_blueprint(graph, fn, limit, providers))
    if len(matches) > 1:
        return dict(result, status="ambiguous")
    filters = ["a.kind='call'", "a.target=?", "a.reference LIKE '/Script/%'", "a.owner IS NOT NULL"]
    owners = {c["name"].casefold() for c in chain if c["source"] == "USMAP"}
    sites = [s for s in operations(db, filters, (name,)) if s["owner"].casefold() in owners]
    if not matches:
        return dict(result, status="no-declaration", observedCalls=page(sites, limit, providers),
                    native=dict(status="unavailable", reason=native_gap(report) or "No registered declaration"))
    declaration, = matches
    callers = [s for s in sites if s["owner"].casefold() == declaration["owner"].casefold()]
    return dict(result, status="resolved", blueprintCallers=page(callers, limit, providers),
                native=_native(db, report, declaration, limit))
