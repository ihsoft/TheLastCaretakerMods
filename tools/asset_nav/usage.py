"""Shared evidence handling for owner-scoped usage queries."""

from . import behavior, logic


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
