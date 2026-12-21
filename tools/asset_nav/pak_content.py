"""Search serialized PAK content without applying configuration or localization precedence."""

from contextlib import ExitStack
import json
from pathlib import Path, PurePosixPath
import re

from . import paks
from .native import _stamp


VERSION = 1
FORMATS = {".ini": "ini", ".json": "json", ".uproject": "plugin", ".uplugin": "plugin",
           ".upluginmanifest": "plugin", ".locres": "locres"}


def _ini(text):
    section = ""
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith((";", "#", "//")):
            continue
        if line.startswith("[") and "]" in line:
            section = line[1:line.index("]")].strip()
            continue
        name, sep, value = line.partition("=")
        if not sep:
            # FilterPlugin sections also contain bare path patterns.
            yield dict(section=section, line=number, key=None, value=line)
            continue
        op = name[:1] if name.startswith(("+", "-", "!", ".", "@", "*")) else ""
        yield dict(section=section, line=number, key=name[len(op):].strip(), operator=op, value=value.strip())


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return obj


def _json_nodes(value, pointer="", key=None):
    if isinstance(value, dict) and value:
        for field, item in value.items():
            token = field.replace("~", "~0").replace("/", "~1")
            yield from _json_nodes(item, f"{pointer}/{token}", field)
    elif isinstance(value, list) and value:
        for index, item in enumerate(value):
            yield from _json_nodes(item, f"{pointer}/{index}", key)
    else:
        yield dict(pointer=pointer, key=key, value=value)


def _localization(path, data):
    # The archive reader has already loaded the published CUE4Parse assembly.
    from CUE4Parse.UE4.Localization import FTextLocalizationResource
    from CUE4Parse.UE4.Readers import FByteArchive
    from CUE4Parse.UE4.Versions import EGame, VersionContainer
    from Newtonsoft.Json import JsonConvert
    from System import Exception as ClrError

    try:
        archive = FByteArchive(path, data, VersionContainer(EGame.GAME_UE5_8))
        try:
            encoded = JsonConvert.SerializeObject(FTextLocalizationResource(archive))
        finally:
            archive.Dispose()
    except ClrError as exc:
        raise ValueError(f"Cannot decode localization resource ({exc.GetType().Name})") from None
    for namespace, strings in json.loads(encoded, object_pairs_hook=_unique).items():
        for key, value in strings.items():
            if value is None:
                raise ValueError(f"Missing localized string for {namespace}/{key}")
            yield dict(namespace=namespace, key=key, value=value)


def _entries(reader, path, kind):
    if kind == "locres":
        return _localization(path, reader.read_bytes(path))
    text = reader.read_text(path)
    if kind == "ini":
        return _ini(text)
    if kind == "plugin":
        # UE descriptors allow trailing commas. Skip quoted strings, including escaped quotes.
        text = re.sub(r'"(?:[^"\\]|\\.)*"|,(?=\s*[\]}])', lambda m: "" if m[0] == "," else m[0], text)
    return _json_nodes(json.loads(text, object_pairs_hook=_unique))


def _record(row, kind):
    name = row["key"]
    scope = row.get("section", row.get("namespace"))
    if kind == "ini":
        name = name.casefold() if name is not None else None
        scope = scope.casefold()
    value = row["value"]
    if not isinstance(value, str):
        value = json.dumps(value, allow_nan=False)
    folded = "\n".join((scope or "", name or "", row.get("pointer", ""), value)).casefold()
    return name, scope, folded, json.dumps(row, ensure_ascii=False, separators=(",", ":"))


def _format(args):
    kinds = {args.format} if args.format else set()
    if args.section is not None:
        kinds.add("ini")
    if args.culture is not None or args.namespace is not None:
        kinds.add("locres")
    if len(kinds) > 1:
        raise ValueError("Incompatible PAK filters. Section requires INI. Culture and namespace require locres.")
    return next(iter(kinds), None)


def _documents(db, game, archive, args, kind, report, progress):
    """Populate only selected files. Replacing an inventory cascades to all its cached documents."""
    container = archive["container"]
    path = Path(container)
    query = """SELECT f.path,d.id FROM files f LEFT JOIN documents d
               ON d.archive=f.archive AND d.path=f.path AND d.version=?
               WHERE f.archive=? AND instr(f.folded,?)>0 ORDER BY f.path"""
    files = db.execute(query, (VERSION, container, paks._fold(args.file or ""))).fetchall()
    with ExitStack() as stack:
        reader = None
        for file, doc in files:
            mounted = PurePosixPath(file)
            fmt = FORMATS.get(mounted.suffix.lower())
            if not fmt or kind and fmt != kind:
                continue
            owner = dict(mod=archive["mod"], container=container, path=file, format=fmt)
            if fmt == "locres":
                owner["culture"] = mounted.parent.name
                if args.culture is not None and owner["culture"].casefold() != args.culture.casefold():
                    continue
            if doc is None:
                try:
                    if reader is None:
                        if progress:
                            progress(f"AssetNav: indexing PAK content in {container}")
                        reader = stack.enter_context(paks.mount(game, path, archive["mod"] is None))
                    records = [_record(row, fmt) for row in _entries(reader, file, fmt)]
                except (OSError, RuntimeError, ValueError) as exc:
                    if reader is None:
                        # A cached inventory can outlive access to the archive itself.
                        raise ValueError(f"Cannot open PAK content in {container}: {exc}") from exc
                    report["gaps"].append(dict(owner, error=str(exc)))
                    continue
                doc = db.execute("INSERT OR REPLACE INTO documents(archive,path,version) VALUES (?,?,?)",
                                 (container, file, VERSION)).lastrowid
                db.executemany("INSERT INTO content VALUES (?,?,?,?,?)", ((doc, *row) for row in records))
            yield doc, owner
        if reader is not None:
            identity, = db.execute("SELECT identity FROM archives WHERE archive=?", (container,)).fetchone()
            if _stamp(path) != json.loads(identity)["file"]:
                raise ValueError(f"PAK changed during content indexing. Retry {container}")


def _matches(db, doc, fmt, args, remaining):
    clauses = ["doc=?"]
    params = [doc]
    if args.key is not None:
        clauses.append("name=?")
        params.append(args.key.casefold() if fmt == "ini" else args.key)
    if args.section is not None or args.namespace is not None:
        clauses.append("scope=?")
        params.append(args.section.casefold() if fmt == "ini" else args.namespace)
    if args.text:
        clauses.append("instr(folded,?)>0")
        params.append(args.text.casefold())
    sql = " FROM content WHERE " + " AND ".join(clauses)
    count, = db.execute("SELECT count(*)" + sql, params).fetchone()
    rows = []
    if count and remaining:
        for encoded, in db.execute("SELECT evidence" + sql + " ORDER BY rowid LIMIT ?", (*params, remaining)):
            row = json.loads(encoded)
            value = row["value"]
            if not args.full and isinstance(value, str) and len(value) > 500:
                start = max(0, value.casefold().find((args.text or "").casefold()) - 100)
                row.update(value=value[start:start + 500], valueTruncated=True, offset=start, length=len(value))
            rows.append(row)
    return count, rows


def query(game, args, progress):
    kind = _format(args)
    combined = bool(args.mod or args.all_mods)
    results = []
    total = selected = documents = 0
    with paks.sources(game, args, progress, combined=combined) as (db, report):
        for archive in sorted(report["archives"], key=lambda a: a["mod"] is None):
            for doc, owner in _documents(db, game, archive, args, kind, report, progress):
                documents += 1
                count, rows = _matches(db, doc, owner["format"], args, (args.limit or 20) - len(results))
                total += count
                if owner["mod"] is not None:
                    selected += count
                results.extend(dict(owner, **row) for row in rows)
    coverage = report["coverage"]
    coverage.update(documents=documents, unreadableDocuments=len(report["gaps"]) - coverage["unreadable"])
    if combined:
        report["selectedTotal"] = selected
    return dict(report, results=results, total=total, truncated=total > len(results))
