"""Persist optional native evidence independently of Blueprint and USMAP coverage."""

from collections import Counter
import json
import sys

from tools import asset_delegates, asset_dispatch
from tools.asset_registration import UnsupportedRegistration
from tools.voyage_tools.paths import REPO


VERSION = 3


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
        image = asset_dispatch.Image(pe, capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64))
        thunks, owners = asset_dispatch.dispatch_tables(image, methods)
        if not thunks:
            raise UnsupportedRegistration("No matching Win64 native dispatch tables")
        entries, targets = asset_dispatch.entries(image, thunks)
        sites, direct = asset_delegates.sites(image, owners, methods, targets, mappings)
        for target, keys in targets.items():
            if len(keys) == 1:
                entries[keys[0]].update(asset_dispatch.calls(image, target, targets))
            else:
                for key in keys:
                    entries[key]["scan"] = "shared-target"
    indexed = [s for group in sites.values() for s in group]
    operations = Counter(s["operation"] for s in indexed)
    stats = dict(status="indexed", version=VERSION, nativeFunctions=len(methods), thunks=len(entries),
                 transfers=sum(map(len, targets.values())),
                 scans=dict(Counter(e.get("scan", "no-transfer") for e in entries.values())),
                 callMatches=sum(len(e.get("callMatches", ())) for e in entries.values()),
                 delegateSites=dict(operations), directHelperCalls=direct,
                 inlineRemovals=sum(s["form"] == "inline" for s in indexed),
                 namedEvents=sum("event" in s for s in indexed),
                 candidateEvents=sum("eventCandidate" in s for s in indexed),
                 weakReferences=sum("weakReference" in s for s in indexed),
                 weakFieldOffsets=sum("receiverFieldOffset" in s.get("weakReference", {}) for s in indexed),
                 counterpartPairs=sum("counterpartHint" in s and s["operation"] == "remove" for s in indexed),
                 counterpartEventHints=sum("event" in s.get("counterpartHint", {}) and "event" not in s
                                           for s in indexed))
    return stats, entries, sites


def ensure(db, report, game, path, current_source):
    """A single transaction publishes the evidence and its source metadata."""
    previous = report.get("behavior", {})
    if previous.get("status") == "indexed" and previous.get("version") == VERSION:
        return False
    try:
        status, entries, sites = _inspect(db, path, game.reflection)
    except UnsupportedRegistration as error:
        status, entries, sites = dict(status="unavailable", reason=str(error)), {}, {}
    if report["source"] != current_source():
        raise ValueError("Native inputs changed during indexing. Resume the build.")
    report["behavior"] = status
    with db:
        db.execute("BEGIN IMMEDIATE")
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


def query(db, report, args, chain):
    coverage = report.get("behavior", {})
    if coverage.get("status") != "indexed" or coverage.get("version") != VERSION:
        reason = coverage.get("reason", "Run python -m tools.asset_nav build to index native evidence.")
        raise ValueError(f"Native analysis unavailable. {reason}")
    name = args.names[-1]
    limit = args.limit or 20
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
            matches.append(dict(owner=owner, name=method, native=json.loads(declaration)["native"],
                                dispatch=entry or None, callMatches=calls[:limit], totalCallMatches=len(calls),
                                callsTruncated=len(calls) > limit))
        result.update(results=matches[:limit], total=len(matches), truncated=len(matches) > limit)
        # A name alone cannot choose between callbacks on different classes.
        # Keep uncorroborated sites separate, including for a unique spelling.
        owners = {m["owner"] for m in matches}
        sites = [s for s in sites if "immediateCall" not in s or s["immediateCall"]["owner"] in owners]
        for site in sites:
            for key in ("eventCandidate", "counterpartHint"):
                if key in site and site[key]["callbackOwner"] not in owners:
                    del site[key]
    for site in sites:
        site["match"] = "same-receiver-call" if "immediateCall" in site else "name-only"
    return dict(**result, delegateSites=sites[:limit], totalSites=len(sites), sitesTruncated=len(sites) > limit)
