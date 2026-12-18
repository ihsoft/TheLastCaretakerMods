"""Join direct field evidence by declaration, preserving each site's original scope."""

import json

from . import behavior, logic, native, native_fields


def _page(items, limit):
    return dict(results=items[:limit], total=len(items), truncated=len(items) > limit)


def _operations(db, filters, params):
    cursor = logic.operation_rows(db, filters, params)
    columns = [c[0] for c in cursor.description]
    for row in cursor:
        yield {k: v for k, v in zip(columns, row) if k not in ("object_id", "handler", "binding", "type")}


def _matches(site, declaring):
    if (site["owner"] or "").casefold() != declaring["name"].casefold():
        return False
    ref = (site["reference"] or "").casefold()
    if "package" not in declaring:
        return ref.startswith("/script/")
    path, _, export = ref.rpartition(".")
    return path == declaring["package"].casefold() and export in (
        str(declaring["ordinal"]), declaring["name"].casefold())


def _blueprint(sites, declaring, limit):
    reads, writes, unresolved = [], [], []
    for site in sites:
        if _matches(site, declaring):
            (reads if site["kind"] == "read" else writes).append(site)
        elif not site["owner"] or (not site["reference"] and site["owner"].casefold() == declaring["name"].casefold()):
            unresolved.append(site)
    return dict(reads=_page(reads, limit), writes=_page(writes, limit),
                unresolved=_page(unresolved, limit))


def _writer_callers(db, writes, limit):
    # Query all distinct writers before limiting the evidence. Alternative stores
    # in one method must not multiply its Blueprint callers.
    writers = {(s["method"]["owner"].casefold(), s["method"]["name"].casefold()) for s in writes}
    matches = []
    if writers:
        names = sorted({name for _, name in writers})
        filters = ["a.kind='call'", "a.target IN (SELECT value FROM json_each(?))",
                   "a.reference LIKE '/Script/%'", "a.owner IS NOT NULL"]
        for site in _operations(db, filters, (json.dumps(names),)):
            if (site["owner"].casefold(), site["target"].casefold()) in writers:
                matches.append(site)
    return _page(matches, limit)


def _native(db, report, declaration, limit):
    coverage = report.get("behavior", {})
    if (report["status"] != "indexed" or coverage.get("status") != "indexed"
            or coverage.get("version") != behavior.VERSION):
        reason = report.get("reason") or coverage.get("reason") or "Missing or outdated native index"
        return dict(status="unavailable", reason=reason)
    evidence = native_fields.for_field(db, [declaration], None, None)
    if evidence["status"] != "indexed":
        return dict(status=evidence["status"])
    reads = [s for s in evidence["results"] if s["access"] in ("read", "read-write")]
    writes = [s for s in evidence["results"] if s["access"] in ("write", "read-write")]
    return dict(status="indexed", layout=evidence["layout"], reads=_page(reads, limit),
                writes=_page(writes, limit), writerCallers=_writer_callers(db, writes, limit),
                fieldScans=coverage["fieldScans"])


def query(db, args, game, source):
    report = native.checked_report(db, game, source)
    subject, name = args.names
    limit = args.limit or 20
    chain, stop = native._lineage(db, subject)
    declarations = list(native.fields(db, chain, name, targets="objectFields" in report))
    selected = {d["owner"].casefold() for d in declarations}
    others = [dict(owner=owner, name=field, type=typ) for owner, field, typ in db.execute(
        "SELECT owner,name,type FROM class_fields WHERE name=? ORDER BY owner,slot", (name,))
        if owner.casefold() not in selected]
    result = dict(evidence="static", lineage=chain, stoppedAt=stop,
                  sameNameDeclarations=_page(others, limit), logicCoverage=logic.counts(db))
    filters = ["a.target=?", "a.kind IN ('read','write')", "a.token='EX_InstanceVariable'"]
    sites = list(_operations(db, filters, (name,)))
    # Saved and cooked mod classes can lack a stock schema. Keep exact owner
    # evidence without inferring a USMAP declaration from the spelling alone.
    observed = [item for item in chain if not item["mapped"] and "package" in item
                and any(_matches(site, item) for site in sites)]
    if len(declarations) + len(observed) != 1:
        return dict(result, status="ambiguous" if declarations or observed else "no-declaration",
                    declarations=declarations, observedOwners=observed)
    if observed:
        return dict(result, status="observed", observedOwner=observed[0], field=name,
                    blueprint=_blueprint(sites, observed[0], limit), native=dict(status="no-declaration"))
    field, = declarations
    declaring = next(item for item in chain if item["mapped"] and item["name"] == field["owner"])
    return dict(result, status="resolved", declaration=field,
                blueprint=_blueprint(sites, declaring, limit), native=_native(db, report, field, limit))
