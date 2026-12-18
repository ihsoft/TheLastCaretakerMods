"""Persist optional native evidence independently of Blueprint and USMAP coverage."""

from collections import Counter
import json
import sys

from . import delegates, dispatch, native_fields
from .registration import UnsupportedRegistration
from tools.voyage_tools.paths import REPO


VERSION = 5


def _inspect(db, path, mappings):
    # Same optional decoder environment as get_voyage_game_version.
    local = str(REPO / ".tools/energy-inspection-python")
    if local not in sys.path:
        sys.path.append(local)
    try:
        import capstone
        import pefile
    except (ImportError, OSError) as exc:
        raise UnsupportedRegistration(f"Native analysis requires pefile and capstone: {exc}") from exc
    methods = {}
    for owner, name, data in db.execute("SELECT owner,name,declaration FROM class_methods"):
        declaration = json.loads(data)
        if declaration["native"]:
            methods[owner, name] = declaration
    try:
        pe = pefile.PE(str(path), fast_load=True)
    except pefile.PEFormatError as error:
        raise UnsupportedRegistration("Cannot read native image") from error
    with pe:
        image = dispatch.Image(pe, capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64))
        thunks, owners = dispatch.dispatch_tables(image, methods)
        if not thunks:
            raise UnsupportedRegistration("No matching Win64 native dispatch tables")
        entries, targets = dispatch.entries(image, thunks)
        sites, direct = delegates.sites(image, owners, methods, targets, mappings)
        for target, keys in targets.items():
            if len(keys) == 1:
                entries[keys[0]].update(dispatch.calls(image, target, targets))
            else:
                for key in keys:
                    entries[key]["scan"] = "shared-target"
        objects = {(o, n): t for o, n, t in db.execute(
            "SELECT owner,name,target FROM class_targets WHERE kind='Object'")}
        layout, accesses = native_fields.scan(image, mappings, methods, entries, objects)
    indexed = [s for group in sites.values() for s in group]
    operations = Counter(s["operation"] for s in indexed)
    stats = dict(status="indexed", version=VERSION, nativeFunctions=len(methods), thunks=len(entries),
                 transfers=sum(map(len, targets.values())),
                 scans=dict(Counter(e.get("scan", "no-transfer") for e in entries.values())),
                 callMatches=sum(len(e.get("callMatches", ())) for e in entries.values()),
                 fieldLayouts=len(layout), fieldAccesses=dict(Counter(a["access"] for _, _, a in accesses)),
                 fieldScans={part: dict(Counter(e["fieldScan"][part] for e in entries.values()
                                               if part in e["fieldScan"])) for part in ("thunk", "target")},
                 delegateSites=dict(operations), directHelperCalls=direct,
                 inlineRemovals=sum(s["form"] == "inline" for s in indexed),
                 namedEvents=sum("event" in s for s in indexed),
                 candidateEvents=sum("eventCandidate" in s for s in indexed),
                 sourceKinds=dict(Counter(s["source"]["kind"] for s in indexed if "source" in s)),
                 weakReferences=sum("weakReference" in s for s in indexed),
                 weakFieldOffsets=sum("receiverFieldOffset" in s.get("weakReference", {}) for s in indexed),
                 counterpartPairs=sum("counterpartHint" in s and s["operation"] == "remove" for s in indexed),
                 counterpartEventHints=sum("event" in s.get("counterpartHint", {}) and "event" not in s
                                           for s in indexed))
    return stats, entries, sites, layout, accesses


def ensure(db, report, game, path, current_source):
    """A single transaction publishes the evidence and its source metadata."""
    previous = report.get("behavior", {})
    if previous.get("status") == "indexed" and previous.get("version") == VERSION:
        return False
    try:
        status, entries, sites, layout, accesses = _inspect(db, path, game.reflection)
    except UnsupportedRegistration as error:
        status, entries, sites, layout, accesses = dict(status="unavailable", reason=str(error)), {}, {}, {}, []
    if report["source"] != current_source():
        raise ValueError("Native inputs changed during indexing. Resume the build.")
    report["behavior"] = status
    with db:
        db.execute("BEGIN IMMEDIATE")
        native_fields.store(db, layout, accesses)
        db.execute("""CREATE TABLE IF NOT EXISTS native_entries(
            owner TEXT COLLATE NOCASE, name TEXT COLLATE NOCASE, evidence TEXT NOT NULL,
            PRIMARY KEY(owner,name)) WITHOUT ROWID""")
        db.execute("""CREATE TABLE IF NOT EXISTS native_sites(
            callback TEXT COLLATE NOCASE, event TEXT COLLATE NOCASE, evidence TEXT NOT NULL)""")
        db.execute("CREATE INDEX IF NOT EXISTS by_callback ON native_sites(callback)")
        db.execute("CREATE INDEX IF NOT EXISTS by_event ON native_sites(event)")
        db.execute("DELETE FROM native_entries")
        db.execute("DELETE FROM native_sites")
        db.executemany("INSERT INTO native_entries VALUES (?,?,?)",
                       ((o, n, json.dumps(e, separators=(",", ":"))) for (o, n), e in entries.items()))
        db.executemany("INSERT INTO native_sites VALUES (?,?,?)",
                       ((k, v.get("event"), json.dumps(v, separators=(",", ":")))
                        for k, group in sites.items() for v in group))
        db.execute("UPDATE reflection SET report=?", (json.dumps(report),))
    return previous != status


def _function_contexts(db, sites):
    """Match the enclosing range, independently of callback and event ownership."""
    contexts = {s["functionRva"]: dict(match="unmatched") for s in sites if "functionRva" in s}
    if not contexts:
        return contexts
    rows = db.execute("""SELECT json_extract(e.evidence,'$.targetRva'),
                               json_extract(e.evidence,'$.scan'), m.declaration
        FROM native_entries e JOIN class_methods m USING(owner,name)
        WHERE json_extract(e.evidence,'$.targetRva') IN (SELECT value FROM json_each(?))""",
                      (json.dumps(list(contexts)),))
    # _inspect marks all wrappers sharing a target before storing the index.
    for address, scan, declaration in rows:
        if scan == "shared-target":
            contexts[address] = dict(match=scan)
        elif scan in ("range", "partial"):
            contexts[address] = dict(match="unique-target", declaration=json.loads(declaration))
    return contexts


def _contained_sites(db, entry, limit):
    """Only attribute operations to a method with a unique dispatch target."""
    if entry.get("scan") not in ("range", "partial"):
        return None
    rows = db.execute("""SELECT callback,evidence FROM native_sites
        WHERE json_extract(evidence,'$.functionRva')=? ORDER BY rowid""", (entry["targetRva"],))
    sites = [dict(callback=key, **json.loads(data)) for key, data in rows]
    return dict(results=sites[:limit], total=len(sites), truncated=len(sites) > limit)


def query(db, report, args, chain, *, declarations=None):
    coverage = report.get("behavior", {})
    if coverage.get("status") != "indexed" or coverage.get("version") != VERSION:
        reason = coverage.get("reason", "Run python -m tools.asset_nav build to index native evidence.")
        raise ValueError(f"Native analysis unavailable. {reason}")
    name = args.names[-1]
    limit = args.limit or 20
    if args.action == "native-field":
        return dict(nativeCoverage=coverage, **native_fields.for_field(db, declarations, args.access, limit))
    if args.action == "native-sites" and getattr(args, "candidate_event", False):
        rows = db.execute("""SELECT callback,evidence FROM native_sites
            WHERE json_extract(evidence,'$.eventCandidate.event')=? COLLATE NOCASE ORDER BY rowid""", (name,))
    else:
        column = "event" if args.action == "native-sites" and args.event else "callback"
        rows = db.execute(f"SELECT callback,evidence FROM native_sites WHERE {column}=? ORDER BY rowid", (name,))
    sites = [dict(callback=key, **json.loads(data)) for key, data in rows]
    result = dict(nativeCoverage=coverage, evidence="static", activeSubscription="unknown")
    if args.action == "native":
        matches = []
        for item in chain:
            if not item["mapped"]:
                continue
            row = db.execute("""SELECT m.owner,m.name,m.declaration,e.evidence FROM class_methods m
                LEFT JOIN native_entries e ON e.owner=m.owner AND e.name=m.name
                WHERE m.owner=? AND m.name=?""", (item["name"], name)).fetchone()
            if not row:
                continue
            owner, method, declaration, evidence = row
            entry = json.loads(evidence) if evidence else {}
            calls = entry.pop("callMatches", [])
            declaration = json.loads(declaration)
            matches.append(dict(owner=owner, name=method, native=declaration["native"], declaration=declaration,
                                dispatch=entry or None, callMatches=calls[:limit], totalCallMatches=len(calls),
                                callsTruncated=len(calls) > limit))
        result.update(results=matches[:limit], total=len(matches), truncated=len(matches) > limit)
        for method in result["results"]:
            method["containedSites"] = _contained_sites(db, method["dispatch"] or {}, limit)
            method["fieldAccesses"] = native_fields.for_method(db, method["owner"], method["name"], limit)
        # A name alone cannot choose between callbacks on different classes.
        # Keep uncorroborated sites separate, including for a unique spelling.
        owners = {m["owner"] for m in matches}
        sites = [s for s in sites if "immediateCall" not in s or s["immediateCall"]["owner"] in owners]
        for site in sites:
            for key in ("eventCandidate", "counterpartHint"):
                if key in site and site[key]["callbackOwner"] not in owners:
                    del site[key]
    visible = sites[:limit]
    for site in visible:
        site["match"] = "same-receiver-call" if "immediateCall" in site else "name-only"
    return dict(**result, delegateSites=visible, totalSites=len(sites), sitesTruncated=len(sites) > limit,
                functionContexts=_function_contexts(db, visible))
