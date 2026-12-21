"""Gather, validate and compile Unreal localization targets in a working copy."""

import json
from pathlib import Path
import re
import shutil

from tools.UnrealEditorSupport.host import current_host

from .native import read, run_tool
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


def _coverage(manifest: Path, archives: list[Path], report: Path) -> dict[str, str]:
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


def _gather(cook: CookedProject, name: str, report: Path):
    project = cook.project.parent
    config = project / "Config/Localization"
    gather = config / f"{name}_Gather.ini"
    compile_ini = config / f"{name}_Compile.ini"
    for path in (gather, compile_ini):
        if not path.is_file():
            raise FileNotFoundError(f"Missing localization input: {path}")
    output = project / "Content/Localization" / name
    manifest = output / f"{name}.manifest"
    metadata = output / f"{name}.locmeta"
    if manifest.exists() or metadata.exists() or any(output.glob(f"*/{name}.locres")):
        raise ValueError(f"Generated localization files in source project: {output}")
    run_tool(report, current_host().editor(cook.engine),
             cook.project, "-run=GatherText", f"-config={gather};{compile_ini}",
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
            manifest, archives, resources = _gather(cook, name, report)
        except (ValueError, OSError, RuntimeError) as error:
            error.add_note(f"Check target {name} in the project. See tools/voyage_tools/docs/localization.md#check-the-target")
            raise
        coverage[name] = _coverage(manifest, archives, report)
        for file in resources:
            files.append((file, f"Localization/{name}/{file.relative_to(manifest.parent).as_posix()}"))
    return files, coverage
