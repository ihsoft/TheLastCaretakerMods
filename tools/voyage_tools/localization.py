"""Gather, validate and compile Unreal localization targets in a working copy."""

import csv
import io
import json
from pathlib import Path
import re
import shutil

from tools.UnrealEditorSupport.host import current_host

from .native import read, run_tool, write
from .project import CookedProject


def _entries(group, parent=""):
    namespace = ".".join(filter(None, (parent, group["Namespace"])))
    for entry in group.get("Children", []):
        yield namespace, entry
    for child in group.get("Subnamespaces", []):
        yield from _entries(child, namespace)


def _identity(namespace, context):
    metadata = context.get("MetaData", {}).get("Key", {})
    return namespace, context["Key"], json.dumps(metadata, sort_keys=True)


def _coverage(manifest: Path, archives: list[Path], report: Path, *, translations=None) -> dict[str, str]:
    """Check every required identity, including distinct keys sharing one source text."""
    # Unreal can write UTF-16 archives. Decode from bytes using the JSON BOM.
    required = {}
    for namespace, item in _entries(json.loads(manifest.read_bytes())):
        for context in item["Keys"]:
            if not context.get("Optional"):
                required[_identity(namespace, context)] = item["Source"]["Text"], context.get("Path", "")

    coverage = {}
    errors = []
    for archive in archives:
        culture = archive.parent.name
        entries = {_identity(ns, row): row for ns, row in _entries(json.loads(archive.read_bytes()))}
        problems = []
        for identity, (source, location) in required.items():
            entry = entries.get(identity)
            if not entry or not entry["Translation"]["Text"].strip():
                reason = "missing translation"
            elif entry["Source"]["Text"] != source:
                reason = f'stale translation (previous source: {entry["Source"]["Text"]!r})'
            else:
                if translations is not None:
                    namespace, key, metadata = identity
                    if "|" in namespace or metadata != "{}":
                        raise ValueError(f"Unsupported Localize identity: {identity!r} at {location}")
                    translations[f"{culture}|{namespace}|{key}"] = entry["Translation"]["Text"]
                continue
            namespace, key, _ = identity
            problems.append(f"  {reason}: namespace={namespace!r}, key={key!r}, source={source!r}\n"
                            f"    {location}")
        coverage[culture] = f"{len(required) - len(problems)}/{len(required)}"
        if problems:
            relative = archive.relative_to(manifest.parent)
            errors.extend([f"{culture} {coverage[culture]} - update Project/Content/Localization/"
                           f"{manifest.stem}/{relative.as_posix()}", *problems,
                           f"  Gathered archive: {report / relative}"])
    log = report / "validation.log"
    if errors:
        message = (f"Incomplete localization for {manifest.stem}:\n" + "\n".join(errors)
                   + "\nUpdate Source.Text and Translation.Text, then rebuild."
                   + "\nSee tools/voyage_tools/docs/localization.md#fix-translations")
        log.write_text(message + "\n", encoding="utf-8")
        raise ValueError(message)
    summary = ", ".join(f"{culture} {count}" for culture, count in coverage.items())
    log.write_text(f"{manifest.stem}: {summary}\n", encoding="utf-8")
    return coverage


def _gather(uproject: Path, engine: Path, name: str, report: Path, *, compile_resources=True):
    project = uproject.parent
    config = project / "Config/Localization"
    gather = config / f"{name}_Gather.ini"
    compile_ini = config / f"{name}_Compile.ini"
    scripts = [gather, compile_ini] if compile_resources else [gather]
    for path in scripts:
        if not path.is_file():
            raise FileNotFoundError(f"Missing localization input: {path}")
    output = project / "Content/Localization" / name
    manifest = output / f"{name}.manifest"
    metadata = output / f"{name}.locmeta"
    if manifest.exists() or metadata.exists() or any(output.glob(f"*/{name}.locres")):
        raise ValueError(f"Generated localization files in source project: {output}")
    run_tool(report, current_host().editor(engine),
             uproject, "-run=GatherText", "-config=" + ";".join(map(str, scripts)),
             "-unattended", "-nop4", "-nullrhi", timeout=180)
    if not manifest.is_file() or not manifest.stat().st_size:
        raise ValueError(f"Missing or empty gathered manifest: {manifest}")
    # Keep translation inputs and reports after the disposable project is removed.
    archives = sorted(output.glob(f"*/{name}.archive"))
    conflicts = output / f"{name}_Conflicts.txt"
    for file in [manifest, *archives, conflicts, output / f"{name}.csv"]:
        if file.is_file():
            copy = report / file.relative_to(output)
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, copy)
    if conflicts.is_file() and conflicts.stat().st_size:
        raise ValueError(f"Localization conflicts: {report / conflicts.name}")
    cultures = {p.parent.name for p in archives}
    if not compile_resources:
        return manifest, archives, []
    resources = sorted(output.glob(f"*/{name}.locres"))
    compiled = {p.parent.name for p in resources}
    if not cultures or compiled != cultures:
        raise ValueError(f"{name} localization cultures differ: archives {sorted(cultures)}, "
                         f"compiled {sorted(compiled)}")
    for file in [metadata, *resources]:
        if not file.is_file() or not file.stat().st_size:
            raise ValueError(f"Missing or empty localization resource: {file}")
    return manifest, archives, [metadata, *resources]


def localization_files(cook: CookedProject, descriptor: Path):
    """Gather from assets and compile each target in the disposable Unreal project."""
    files = []
    coverage = {}
    targets = read(descriptor).get("LocalizationTargets", [])
    if not isinstance(targets, list):
        raise ValueError(f"Expected a LocalizationTargets array in {descriptor}."
                         "\nSee tools/voyage_tools/docs/localization.md#set-up-a-target")
    for target in targets:
        name = target.get("Name") if isinstance(target, dict) else None
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", name):
            raise ValueError(f"Invalid localization target in {descriptor}: {target!r}."
                             "\nSee tools/voyage_tools/docs/localization.md#set-up-a-target")
        report = cook.run.output / "localization" / name
        try:
            manifest, archives, resources = _gather(cook.project, cook.engine, name, report)
        except (ValueError, OSError, RuntimeError) as error:
            error.add_note(f"Check target {name} in the project. See tools/voyage_tools/docs/localization.md#check-the-target")
            raise
        coverage[name] = _coverage(manifest, archives, report)
        for file in resources:
            files.append((file, f"Localization/{name}/{file.relative_to(manifest.parent).as_posix()}"))
    return files, coverage


def _table_rows(manifest, archives, report, gather):
    # Only the current manifest owns runtime keys. Archives can retain obsolete rows.
    settings = gather.read_text(encoding="utf-8-sig")
    def values(field):
        return re.findall(rf"(?im)^[ \t]*{field}[ \t]*=[ \t]*([\w-]+)[ \t]*$", settings)

    native = values("NativeCulture")
    cultures = sorted(values("CulturesToGenerate"))
    if len(native) != 1 or native[0] not in cultures or len(set(cultures)) != len(cultures):
        raise ValueError(f"Expected one NativeCulture and distinct CulturesToGenerate including it in {gather}")
    if sorted(p.parent.name for p in archives) != cultures:
        raise ValueError(f"Expected archives for {cultures} in {manifest.parent}, got {archives}")
    rows = {}
    coverage = _coverage(manifest, archives, report, translations=rows)
    if not rows:
        raise ValueError(f"No required text gathered for Localize. Check IncludePathFilters in {gather}")
    rows.update(native=native[0], cultures=",".join(cultures))
    return rows, coverage


def gather_table(project, engine, report, package):
    """Prepare the data before the editor loads the disposable project for cook."""
    try:
        manifest, archives, _ = _gather(project, engine, "Localize", report, compile_resources=False)
        rows, coverage = _table_rows(manifest, archives, report,
                                     project.parent / "Config/Localization/Localize_Gather.ini")
    except (ValueError, OSError, RuntimeError) as error:
        error.add_note("See tools/voyage_tools/docs/localization.md#localize-for-blueprint-calls")
        raise
    write(project.parent / "localize.json", dict(package=package, rows=rows, coverage=coverage))


def _table_csv(rows):
    # UE's StringTable importer unescapes each cell after parsing CSV quoting.
    def escape(value):
        return value.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")

    stream = io.StringIO(newline="")
    writer = csv.writer(stream, quoting=csv.QUOTE_ALL, lineterminator="\n")
    writer.writerow(("Key", "SourceString"))
    writer.writerows((escape(key), escape(value)) for key, value in rows.items())
    return stream.getvalue()


def fill_table(plan, packages):
    """Runs in Unreal. Only save the generated table inside this cook's working copy."""
    import unreal

    package, rows = plan["package"], plan["rows"]
    if package not in packages:
        raise ValueError(f"Localize table is missing from cook selection: {package}")
    table = unreal.EditorAssetLibrary.load_asset(package)
    if not isinstance(table, unreal.StringTable):
        raise ValueError(f"Expected StringTable at {package}")
    api = unreal.StringTableLibrary
    table_id = api.get_table_id(table)
    if api.get_keys_from_string_table(table_id):
        raise ValueError(f"Keep {package} empty. Author translations in the project archives.")
    if not api.import_table_from_csv_string(table_id, _table_csv(rows)):
        raise ValueError(f"Could not import translations into {package}")
    for key, value in rows.items():
        if api.get_table_entry_source_string(table_id, key) != value:
            raise ValueError(f"String Table import changed {key!r} in {package}")
    if not unreal.EditorAssetLibrary.save_loaded_asset(table, False):
        raise ValueError(f"Could not save {package}")
