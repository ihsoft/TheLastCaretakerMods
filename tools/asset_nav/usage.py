"""Shared evidence handling for owner-scoped usage queries."""

from . import behavior, logic, native


def page(items, limit):
    return dict(results=items[:limit], total=len(items), truncated=len(items) > limit)


def operations(db, filters, params):
    cursor = logic.operation_rows(db, filters, params)
    columns = [c[0] for c in cursor.description]
    for row in cursor:
        yield {k: v for k, v in zip(columns, row) if k not in ("object_id", "handler", "binding", "type")}


def native_gap(report):
    coverage = report.get("behavior", {})
    if (report["status"] != "indexed" or coverage.get("status") != "indexed"
            or coverage.get("version") != behavior.VERSION):
        return report.get("reason") or coverage.get("reason") or "Missing or outdated native index"
    return None


def matches_owner(site, declaring):
    if (site["owner"] or "").casefold() != declaring["name"].casefold():
        return False
    ref = (site["reference"] or "").casefold()
    if "package" not in declaring:
        return ref.startswith("/script/")
    path, _, export = ref.rpartition(".")
    return path == declaring["package"].casefold() and export in (
        str(declaring["ordinal"]), declaring["name"].casefold())


def resolve_field(db, report, subject, name, sites, limit):
    """Select one declaration or a witnessed mod export, preserving ambiguity."""
    chain, stop = native._lineage(db, subject)
    declarations = list(native.fields(db, chain, name, targets="objectFields" in report))
    selected = {d["owner"].casefold() for d in declarations}
    others = [dict(owner=owner, name=field, type=typ) for owner, field, typ in db.execute(
        "SELECT owner,name,type FROM class_fields WHERE name=? ORDER BY owner,slot", (name,))
        if owner.casefold() not in selected]
    result = dict(evidence="static", lineage=chain, stoppedAt=stop,
                  sameNameDeclarations=page(others, limit), logicCoverage=logic.counts(db))
    # Saved and cooked mod classes can lack a stock schema. Keep exact owner
    # evidence without inferring a USMAP declaration from the spelling alone.
    observed = [item for item in chain if not item["mapped"] and "package" in item
                and any(matches_owner(site, item) for site in sites)]
    if len(declarations) + len(observed) != 1:
        return None, dict(result, status="ambiguous" if declarations or observed else "no-declaration",
                          declarations=declarations, observedOwners=observed)
    if observed:
        return observed[0], dict(result, status="observed", observedOwner=observed[0], field=name)
    field, = declarations
    declaring = next(item for item in chain if item["mapped"] and item["name"] == field["owner"])
    return declaring, dict(result, status="resolved", declaration=field)
