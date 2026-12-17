"""Keep cooked reads and direct replacements separate from source heuristics."""

from collections import Counter
from . import schemas


def _bounded(rows, limit):
    return dict(total=len(rows), results=rows[:limit], truncated=len(rows) > limit)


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
        if layout:
            evidence = layout.after.exports(mod.db, limit, focus)
            if evidence["exports"] or evidence["unmapped"]:
                exposure.append(dict(mod=mod.name, **evidence))

    overrides.sort(key=lambda r: (r["cookedStatus"] not in ("partial", "failed"),
                                  r["stockChange"] == "unchanged", "stockSchemas" not in r, r["mod"], r["package"]))
    direct = _bounded(overrides, limit)
    direct["byStockChange"] = dict(Counter(r["stockChange"] for r in overrides))
    return dict(indexedMods=indexed, staleMods=stale, readErrors=_bounded(errors, limit),
                directOverrides=direct, schemas=schema, cookedSchemas=_bounded(exposure, limit))
