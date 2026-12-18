"""Join direct field evidence by declaration, preserving each site's original scope."""

import json

from . import native, native_fields
from .selection import page
from .usage import matches_owner, native_gap, operations, resolve_field


def _blueprint(sites, declaring, limit, owners):
    reads, writes, unresolved = [], [], []
    for site in sites:
        if matches_owner(site, declaring):
            (reads if site["kind"] == "read" else writes).append(site)
        elif not site["owner"] or (not site["reference"] and site["owner"].casefold() == declaring["name"].casefold()):
            unresolved.append(site)
    return dict(reads=page(reads, limit, owners), writes=page(writes, limit, owners),
                unresolved=page(unresolved, limit, owners))


def _writer_callers(db, writes, limit, owners):
    # Query all distinct writers before limiting the evidence. Alternative stores
    # in one method must not multiply its Blueprint callers.
    writers = {(s["method"]["owner"].casefold(), s["method"]["name"].casefold()) for s in writes}
    matches = []
    if writers:
        names = sorted({name for _, name in writers})
        filters = ["a.kind='call'", "a.target IN (SELECT value FROM json_each(?))",
                   "a.reference LIKE '/Script/%'", "a.owner IS NOT NULL"]
        for site in operations(db, filters, (json.dumps(names),)):
            if (site["owner"].casefold(), site["target"].casefold()) in writers:
                matches.append(site)
    return page(matches, limit, owners)


def _native(db, report, declaration, limit, owners):
    if reason := native_gap(report):
        return dict(status="unavailable", reason=reason)
    evidence = native_fields.for_field(db, [declaration], None, None)
    if evidence["status"] != "indexed":
        return dict(status=evidence["status"])
    reads = [s for s in evidence["results"] if s["access"] in ("read", "read-write")]
    writes = [s for s in evidence["results"] if s["access"] in ("write", "read-write")]
    return dict(status="indexed", layout=evidence["layout"], reads=page(reads, limit),
                writes=page(writes, limit), writerCallers=_writer_callers(db, writes, limit, owners),
                fieldScans=report["behavior"]["fieldScans"])


def query(db, args, game, source):
    report = native.checked_report(db, game, source)
    subject, name = args.names
    limit = args.limit or 20
    filters = ["a.target=?", "a.kind IN ('read','write')", "a.token='EX_InstanceVariable'"]
    sites = list(operations(db, filters, (name,)))
    declaring, result = resolve_field(db, report, subject, name, sites, limit)
    if declaring:
        owners = source.get("modOwners")
        result["blueprint"] = _blueprint(sites, declaring, limit, owners)
        result["native"] = (_native(db, report, result["declaration"], limit, owners)
                            if "declaration" in result else dict(status="no-declaration"))
    return result
