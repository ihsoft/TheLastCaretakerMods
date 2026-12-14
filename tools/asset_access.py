"""Find candidate widget access paths without assuming live object identity."""

from collections import Counter, deque
from functools import cache
import json

from tools import asset_native, asset_properties
from tools.asset_graph import package_key


def _ordinal(path, package):
    owner, _, selector = (path or "").rpartition(".")
    if owner == package and selector.isdecimal():
        return int(selector)


def _tree(db, src, package, ordinal):
    # A matching export name alone could refer to an unrelated template.
    # Follow only the selected generated class's own panel hierarchy.
    objects = {i: (name, kind, cls) for i, name, kind, cls in db.execute(
        "SELECT ordinal,name,type,class_path FROM objects WHERE src=?", (src,))}
    if objects[ordinal][1] != "WidgetBlueprintGeneratedClass":
        return
    links = {}
    for i, key, raw in db.execute("""SELECT o.ordinal,p.key,p.value FROM objects o
            JOIN properties p ON p.owner=o.id WHERE o.src=?
            AND p.key IN ('WidgetTree','RootWidget','Slots','Content')""", (src,)):
        value = json.loads(raw)
        refs = value if key == "Slots" and isinstance(value, list) else [value]
        links[i, key] = [_ordinal(ref.get("ObjectPath"), package) for ref in refs if isinstance(ref, dict)]
    queue = deque([([ordinal], "WidgetTree")])
    seen = {ordinal}
    while queue:
        path, key = queue.popleft()
        for index in links.get((path[-1], key), ()):
            if index not in objects or index in seen:
                continue
            seen.add(index)
            name, kind, cls = objects[index]
            route = path + [index]
            if key == "WidgetTree":
                if kind == "WidgetTree":
                    queue.append((route, "RootWidget"))
            elif key == "Slots":
                queue.append((route, "Content"))
            else:
                if name:
                    yield name, kind, cls, route
                queue.append((route, "Slots"))


def _children(db, src, root, fields, resolve):
    widgets = list(_tree(db, src, root["package"], root["ordinal"]))
    counts = Counter(name for name, *_ in widgets)
    for name, kind, path, route in widgets:
        field = fields.get(name)
        if (not path or counts[name] != 1 or not field or field["type"] != "Object"
                or field.get("valueKind", "Object") != "Object"):
            continue
        target = resolve(path, field.get("valueClass"))
        if not target or target["name"] != kind:
            continue
        yield dict(kind="widget", field=field, target=target,
                   match="tree-name-and-type" if "valueClass" in field else "tree-and-name",
                   template=dict(package=root["package"], ordinal=route[-1], treeExports=route),
                   requires=["field-bound", "valid-widget"])


def _entries(values):
    if not isinstance(values, list):
        return
    keys = Counter(v["Key"].casefold() for v in values if isinstance(v, dict) and isinstance(v.get("Key"), str))
    for i, pair in enumerate(values):
        if not isinstance(pair, dict) or not isinstance(pair.get("Value"), dict):
            continue
        key = pair.get("Key")
        if isinstance(key, str) and key and keys[key.casefold()] == 1:
            yield i, key, pair["Value"]


def _selections(db, src, root, fields, resolve):
    # Only suggest a lookup when the class and instance fields constrain the
    # same type. A class default supplies a possible key, never a live entry.
    for name, selection in fields.items():
        if selection.get("valueKind") != "Class":
            continue
        mapped = selection["type"].startswith("Map<")
        suffix = "Classes" if mapped else "Class"
        if not name.endswith(suffix):
            continue
        live = fields.get(name.removesuffix(suffix) + ("s" if mapped else ""))
        if (not live or live["owner"] != selection["owner"] or live.get("valueKind") != "Object"
                or live["valueClass"] != selection["valueClass"] or live["type"].startswith("Map<") != mapped):
            continue
        package = root["package"]
        default, = db.execute("SELECT default_path FROM objects WHERE src=? AND ordinal=?",
                              (src, root["ordinal"])).fetchone()
        cdo = db.execute("SELECT id FROM objects WHERE src=? AND ordinal=? AND is_default",
                         (src, _ordinal(default, package))).fetchone()
        if not cdo:
            continue
        lookup = asset_properties._lookup(db, cdo[0], name, None, True)
        if not lookup["found"]:
            continue
        entry = lookup["declarations"][0]
        evidence = dict(field=selection, source=lookup["chain"][entry["depth"]])
        value = entry["value"]
        if not mapped and isinstance(value, dict):
            target = resolve(value.get("ObjectPath"), selection["valueClass"])
            if target:
                yield dict(kind="object", field=live, target=target, selection=evidence, match="paired-fields",
                           requires=["field-assigned", "valid-object", "expected-class"])
        elif mapped:
            for i, key, ref in _entries(value):
                target = resolve(ref.get("ObjectPath"), selection["valueClass"])
                if target:
                    yield dict(kind="map", field=live, key=key, target=target, match="paired-fields",
                               selection=dict(evidence, entry=i),
                               requires=["same-key-used", "entry-present", "valid-object", "expected-class"])


def query(db, args, game, source):
    report = asset_native.checked_report(db, game, source)
    if "objectFields" not in report:
        raise ValueError("Run python -m tools.asset_nav build to index field targets.")
    root, goal = (package_key(db, name)[1] for name in args.names)

    @cache
    def lineage(package):
        return asset_native._lineage(db, package)[0]

    @cache
    def describe(package):
        item = lineage(package)[0]
        return dict(package=package, name=item["name"], ordinal=item["ordinal"],
                    status=package_key(db, package)[2])

    def resolve(path, expected):
        package, _, selector = (path or "").rpartition(".")
        if not package.startswith("/") or not selector:
            return
        row = db.execute("""SELECT p.name FROM packages p JOIN objects o ON o.src=p.id
            WHERE p.name=? AND o.default_path IS NOT NULL AND (o.ordinal=? OR o.name=?)""",
                         (package, selector, selector)).fetchall()
        if len(row) != 1:
            return
        package = row[0][0]
        item = describe(package)
        if selector not in (str(item["ordinal"]), item["name"]):
            return
        if expected and not any(c["mapped"] and c["name"] == expected for c in lineage(package)):
            return
        return item

    @cache
    def edges(package):
        fields = {}
        for field in asset_native.fields(db, lineage(package)):
            if field["arraySize"] == 1:
                fields.setdefault(field["name"], field)
        item = describe(package)
        src = package_key(db, package)[0]
        return [*_selections(db, src, item, fields, resolve), *_children(db, src, item, fields, resolve)]

    limit = args.limit or 20
    result = dict(evidence="static", liveInstance="unknown", activeSubscription="unknown",
                  root=dict(describe(root), requires=["valid-instance", "expected-class"]),
                  target=describe(goal), depth=args.depth,
                  registration=report["status"], results=[], truncated=False)
    if report["status"] != "indexed":
        result["registrationReason"] = report["reason"]
    queue = deque([(root, [], {root})])
    while queue:
        package, steps, visited = queue.popleft()
        if package == goal:
            if len(result["results"]) == limit:
                result["truncated"] = True
                break
            path = describe(root)["name"]
            for step in steps:
                path += "." + step["field"]["name"]
                if "key" in step:
                    path += "[" + json.dumps(step["key"]) + "]"
            result["results"].append(dict(candidate=path, steps=steps))
        elif len(steps) < args.depth:
            for step in edges(package):
                child = step["target"]["package"]
                if child not in visited:
                    queue.append((child, steps + [step], visited | {child}))
    return result
