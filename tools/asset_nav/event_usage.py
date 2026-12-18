"""Trace one multicast delegate without treating callback names as event identities."""

import json

from . import behavior, blueprint_delegates, logic, native
from .graph import package_key
from .usage import matches_owner, native_gap, page, resolve_field


def _sites(db, name):
    # EX_BindDelegate names a handler. It cannot establish which event receives it.
    rows = logic.operation_rows(db, ["a.target=?", """(a.kind IN ('subscribe','unsubscribe','clear','broadcast')
        OR (a.kind='declaration' AND a.token='ComponentDelegateBinding'))"""], (name,))
    columns = [col[0] for col in rows.description]
    return [dict(zip(columns, row)) for row in rows]


def _component(db, site, declaring, targets):
    # ComponentDelegateBinding names a property of the subscribing Blueprint.
    # Resolve that property first, then the event on its registered object type.
    prop = site.pop("owner")
    site["componentProperty"] = prop
    if not prop or not targets:
        return "unresolved"
    try:
        chain, _ = native._lineage(db, site["package"])
        fields = list(native.fields(db, chain, prop))
        if len(fields) != 1 or fields[0].get("valueKind") != "Object":
            return "unresolved"
        site["componentField"] = fields[0]
        receiver, _ = native._lineage(db, fields[0]["valueClass"])
    except ValueError as error:
        # A missing or ambiguous generated class affects only this binding.
        site["stop"] = str(error)
        return "unresolved"
    events = list(native.fields(db, receiver, site["target"]))
    if len(events) != 1 or events[0]["type"] != "MulticastDelegate":
        return "unresolved"
    owner = next(item for item in receiver if item["mapped"] and item["name"] == events[0]["owner"])
    if owner == declaring:
        return "componentBindings"
    return None


def _blueprint(db, sites, declaring, name, args, owners, targets, limit):
    package = package_key(db, args.package)[1] if args.package else None
    groups = {key: [] for key in ("subscribe", "unsubscribe", "clear", "broadcast", "componentBindings", "unresolved")}
    for site in sites:
        if package and site["package"] != package:
            continue
        if site["kind"] == "declaration":
            if group := _component(db, site, declaring, targets):
                groups[group].append(site)
        elif matches_owner(site, declaring):
            groups[site["kind"]].append(site)
        elif not site["owner"] or not site["reference"]:
            groups["unresolved"].append(site)

    result = dict(package=package, depth=args.depth)
    resolver = blueprint_delegates.Resolver(db, args.depth) if args.depth else None
    for kind, items in groups.items():
        # Preserve package/export/statement order within each source tier.
        if owners:
            items.sort(key=lambda s: s["package"].casefold() not in owners)
        group = result[kind] = page(items, limit)
        if owners:
            group["selectedTotal"] = sum(s["package"].casefold() in owners for s in items)
        for site in group["results"]:
            key = site.pop("object_id")
            if resolver and site["kind"] in ("subscribe", "unsubscribe") and not site["handler"]:
                resolver.expand(site, key, name, limit)
    if resolver and resolver.limited:
        result["propagationLimitReached"] = True
    return result


def _native(db, report, declaring, name, limit):
    if "package" in declaring:
        return dict(status="blueprint-event")
    if reason := native_gap(report):
        return dict(status="unavailable", reason=reason)
    rows = db.execute("""SELECT callback,evidence FROM native_sites WHERE event=?
        OR json_extract(evidence,'$.eventCandidate.event')=? COLLATE NOCASE
        OR json_extract(evidence,'$.counterpartHint.event')=? COLLATE NOCASE ORDER BY rowid""",
                      (name, name, name))
    groups = {key: [] for key in ("subscribe", "unsubscribe", "candidates", "counterpartHints")}
    for callback, data in rows:
        site = dict(callback=callback, **json.loads(data))
        if site.get("event"):
            identity = site
            group = "unsubscribe" if site["operation"] == "remove" else "subscribe"
        elif site.get("eventCandidate"):
            identity = site["eventCandidate"]
            group = "candidates"
        else:
            identity = site["counterpartHint"]
            group = "counterpartHints"
        if (identity["event"].casefold() != name.casefold()
                or identity["eventOwner"].casefold() != declaring["name"].casefold()):
            continue
        site["callbackMatch"] = "same-receiver-call" if "immediateCall" in site else "name-only"
        groups[group].append(site)
    visible = [site for items in groups.values() for site in items[:limit]]
    return dict(status="indexed", functionContexts=behavior._function_contexts(db, visible),
                **{key: page(items, limit) for key, items in groups.items()})


def query(db, args, game, source):
    report = native.checked_report(db, game, source)
    subject, name = args.names
    limit = args.limit or 20
    sites = _sites(db, name)
    declaring, result = resolve_field(db, report, subject, name, sites, limit)
    result["activeSubscription"] = "unknown"
    if not declaring:
        return result
    if "declaration" in result and result["declaration"]["type"] != "MulticastDelegate":
        return dict(result, status="not-multicast")
    blueprint = _blueprint(db, sites, declaring, name, args, source.get("modOwners"), "objectFields" in report, limit)
    return dict(result, blueprint=blueprint,
                native=_native(db, report, declaring, name, limit))
