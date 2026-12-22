"""Adopt an owned, manually published Nexus release without changing Nexus."""

import json
from pathlib import Path
import re
import tempfile
import time
import tomllib

from tools.coordination.locks import mutex
from tools.voyage_tools.paths import REPO
from .dependencies import definitions_for, named_ranges, version_ranges
from .match_images import match_gallery
from .page import EDITABLE, read_page, read_texts
from .planner import active_files, plan
from .release import retained
from .targets import load_config, publication_path
from .verify import public_status


HISTORICAL = {"voyageautoloader", "pearfix", "lazarusreturn"}


def find_page(api, config, release, page):
    owners = api.owners(exclude_names=HISTORICAL)
    used = {item["page"] for item in config["mods"].values()}
    if page is not None and (page not in owners or page in used):
        raise ValueError("Expected an unregistered published page owned by this account")
    matches = []
    for number in ([page] if page is not None else sorted(owners.keys() - used)):
        mod_id = owners[number]
        snapshot = api.snapshot(mod_id)
        version, chains, _ = snapshot
        if version != release.number:
            continue
        for versions in chains.values():
            for item in versions:
                if (item["category"] != "main" or item["version"] != str(version)
                        or item["size_in_bytes"] != release.size):
                    continue
                archive = api.archive(item)
                if (archive["size"] == release.size
                        and archive["hashes"]["SHA256"].lower() == release.sha256):
                    matches.append((number, mod_id, snapshot))
    if not matches:
        raise ValueError(f"No unregistered owned page matches the retained {release.mod} V{release.number} ZIP")
    if len(matches) != 1:
        raise ValueError(f"Ambiguous ZIP matches on pages {[m[0] for m in matches]}. Specify --page")
    return matches[0]


def file_bindings(active, updates, update):
    files = {}
    if update is not None and len(active) != 1:
        raise ValueError("Use --update only for a single active file")
    for fid, version in active.items():
        if not isinstance(fid, str) or not fid.isdecimal():
            raise ValueError("Invalid Nexus file ID")
        label_text = (version["description"] or "") + "\n" + (version.get("name") or "")
        labels = {int(n) for n in re.findall(r"\bUpdate\s+(\d+)\b", label_text, re.I)}
        if len(labels) > 1 or (update and labels and update not in labels):
            raise ValueError(f"Conflicting Update labels for file {fid}")
        branch = next(iter(labels), update)
        if branch is None and len(updates) == 1:
            branch = updates[0]
        if branch is None or branch not in updates or str(branch) in files:
            raise ValueError(f"Missing, unsupported or duplicate Update for file {fid}")
        files[str(branch)] = fid
    if not files or str(updates[0]) not in files:
        raise ValueError("Missing active file for the primary Update")
    return {str(u): files[str(u)] for u in updates if str(u) in files}


def dependency_names(api, active, config):
    known = named_ranges(config, config.get("dependencies", {}))
    found = None
    for version in active.values():
        definitions = definitions_for(api, f"mod-file-versions/{version['id']}/dependencies")
        names = set()
        for pair in version_ranges(definitions):
            matches = [name for name, item in known.items()
                       if (item["min_version_id"], item["max_version_id"]) == pair]
            if len(matches) != 1 or matches[0] in names:
                raise ValueError(f"Unknown, ambiguous or repeated Nexus dependency range {pair}")
            names.add(matches[0])
        if found is not None and found != names:
            raise ValueError("Active branches have different dependencies")
        found = names
    return sorted(found or [])


def publication_text(target):
    def encode(value):
        return json.dumps(value, ensure_ascii=False)

    files = ", ".join(f"{key} = {encode(fid)}" for key, fid in target["files"].items())
    lines = [f'dependencies = {encode(target["dependencies"])}', f'page = {target["page"]}',
             f"files = {{ {files} }}"]
    gallery = target.get("gallery", {})
    if "local_only" in gallery:
        lines.extend(["", "[gallery]", f'local_only = {encode(gallery["local_only"])}'])
    if "images" in gallery:
        lines.extend(["", "[gallery.images]"])
        lines.extend(f"{encode(name)} = {encode(i)}" for name, i in gallery["images"].items())
    text = "\n".join(lines) + "\n"
    if tomllib.loads(text) != target:
        raise ValueError("Cannot serialize Nexus bindings")
    return text


def unregistered(mod, root):
    if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", mod) or mod.casefold() in HISTORICAL
            or not (root / "mods" / mod).is_dir()):
        raise ValueError("Expected an existing, supported mod directory")
    path = publication_path(root, mod)
    mod_dir = (root / "mods" / mod).resolve()
    if mod_dir.parent != (root / "mods").resolve() or not path.resolve().is_relative_to(mod_dir):
        raise ValueError("Nexus settings must stay in the mod directory")
    config = load_config(root)
    if path.exists() or mod in config["mods"]:
        raise ValueError(f"{mod} is already registered. Use status")
    return path, config


def register(api, mod, *, page=None, update=None, apply=False, root=REPO):
    path, config = unregistered(mod, root)
    release = retained(mod, root)
    number, mod_id, snapshot = find_page(api, config, release, page)
    updates = config["supported_updates"]
    active = active_files(snapshot[1], {})
    files = file_bindings(active, updates, update)
    target = dict(page=number, files=files, dependencies=dependency_names(api, active, config))
    result = plan(release, target, snapshot, api.archive, updates[0])
    if result["action"] not in ("verified", "add-changelog"):
        raise ValueError(f"Check release before registration: {result['action']}")
    public = public_status(api, mod_id, target, result, time.monotonic())
    if public is None or str(public["game_scoped_id"]) != str(number):
        raise ValueError(result.get("reason", "Unexpected public page"))
    gallery = match_gallery(api, mod, public, root)
    if gallery:
        target["gallery"] = gallery
    remote = read_page(api, mod_id, number)
    if remote["version"] != str(release.number):
        raise ValueError("Page version changed during registration")
    missing = [filename for filename in EDITABLE.values() if not (path.parent / filename).exists()]
    descriptions = {fid: dict(actual=active[fid]["description"], expected=f"For Update {u}")
                    for u, fid in files.items() if active[fid]["description"] != f"For Update {u}"}
    report = dict(action="preview", publication=target, version=release.number,
                  release_action=result["action"], import_text=missing,
                  review_file_descriptions=descriptions)
    if descriptions and result["action"] == "verified":
        report["release_action"] = "review-file-description"
    # Stage the exact texts to validate them with the normal page reader.
    # Existing local drafts always win. Install the registration marker last.
    temp = root / "Tmp" / "Nexus"
    temp.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=temp, prefix="register-") as work:
        stage = Path(work)
        for key, filename in EDITABLE.items():
            if filename in missing:
                (stage / filename).write_text(remote[key], encoding="utf-8", newline="\n")
            else:
                (stage / filename).write_bytes((path.parent / filename).read_bytes())
        texts = read_texts(stage)
        report["different_text"] = [k for k in texts if texts[k] != remote[k]]
        (stage / path.name).write_text(publication_text(target), encoding="utf-8", newline="\n")
        if apply:
            with mutex(temp / "register.lock"):
                if load_config(root) != config or path.exists():
                    raise ValueError("Nexus settings changed during registration. Review again")
                path.parent.mkdir(parents=True, exist_ok=True)
                for filename in [*missing, path.name]:
                    (path.parent / filename).hardlink_to(stage / filename)
                report["action"] = "registered"
    return report
