"""Keep cooked reads and direct replacements separate from source heuristics."""

from collections import Counter
from . import schemas


def _bounded(rows, limit):
    return dict(total=len(rows), results=rows[:limit], truncated=len(rows) > limit)


def _cooked(mod, layout, limit, focus):
    # Failed exports have no objects row. A package-level error may cover
    # multiple exports, so count the missing slots from the package headers.
    count, declared, readable, unknown, errors = mod.db.execute("""
        SELECT count(*), sum(exports), sum(readable), count(*) - count(exports),
               sum(status IN ('partial','failed'))
        FROM packages WHERE ? IS NULL OR name=? COLLATE NOCASE""", (focus, focus)).fetchone()
    if not count:
        return None
    if unknown:
        declared = None
    unreadable = None if unknown else declared - readable
    if layout is None:
        evidence = dict(readable=readable, exports=None, packages=None, unmapped=None, unmappedTypes=None)
        coverage = "unavailable"
    else:
        evidence = layout.after.exports(mod.db, limit, focus)
        gaps = errors or unknown or unreadable or evidence["unmapped"]
        coverage = "complete"
        if gaps:
            coverage = "partial" if readable > evidence["unmapped"] else "unavailable"
    return dict(mod=mod.name, coverage=coverage, declared=declared, unreadable=unreadable,
                readErrorPackages=errors, unknownSizePackages=unknown, **evidence)


def review(before, after, snapshots, states, limit, *, focused=False):
    layout = None
    try:
        layout = schemas.load(before.source["steamBuildId"], after.source["steamBuildId"],
                              catalogs=(before, after))
        schema = dict(state="available", summary=layout.summary())
    except (OSError, ValueError) as exc:
        # Offline package comparison is useful even without the old USMAP.
        schema = dict(state="unavailable", reason=str(exc))

    def stock(name):
        return dict(before=layout.before.exports(before.db, limit, name),
                    after=layout.after.exports(after.db, limit, name))

    focus = next(iter(states)) if focused else None
    if focus and layout:
        schema["stock"] = stock(focus)

    errors, overrides, exposure, stale, indexed = [], [], [], [], []
    for mod in snapshots:
        if mod.info["stale"]:
            stale.append(dict(mod=mod.name, reason=mod.info["stale"]))
            continue
        indexed.append(mod.name)
        for pkg, ordinal, error, detail in mod.db.execute("""
                SELECT p.name,i.ordinal,i.error,i.detail FROM issues i
                JOIN packages p ON p.path=i.path ORDER BY p.name,i.ordinal"""):
            if not focus or pkg.casefold() == focus:
                errors.append(dict(mod=mod.name, package=pkg, ordinal=ordinal, error=error, detail=detail))
        for name, status in sorted(mod.packages.items()):
            key = name.casefold()
            if key not in states:
                continue
            row = dict(mod=mod.name, package=name, stockChange=states[key], cookedStatus=status)
            if layout and not focus:
                evidence = stock(name)
                if any(side["exports"] for side in evidence.values()):
                    row["stockSchemas"] = evidence
            overrides.append(row)
        evidence = _cooked(mod, layout, limit, focus)
        if evidence is not None:
            exposure.append(evidence)

    overrides.sort(key=lambda r: (r["cookedStatus"] not in ("partial", "failed"),
                                  r["stockChange"] == "unchanged", "stockSchemas" not in r, r["mod"], r["package"]))
    direct = _bounded(overrides, limit)
    direct["byStockChange"] = dict(Counter(r["stockChange"] for r in overrides))
    cooked = _bounded(exposure, limit)
    cooked["byCoverage"] = dict(Counter(r["coverage"] for r in exposure))
    cooked["withReadErrors"] = sum(bool(r["readErrorPackages"]) for r in exposure)
    cooked["withUnmapped"] = sum(bool(r["unmapped"]) for r in exposure) if layout else None
    cooked["withMatches"] = sum(bool(r["exports"]) for r in exposure) if layout else None
    return dict(indexedMods=indexed, staleMods=stale, readErrors=_bounded(errors, limit),
                directOverrides=direct, schemas=schema, cookedSchemas=cooked)
