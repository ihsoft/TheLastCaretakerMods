"""Discover mod-owned publication settings and register verified Nexus file IDs."""

import json
import os
from pathlib import Path
import re
import tempfile
import tomllib

from tools.voyage_tools.paths import REPO


FILES = re.compile(r"(?m)^[ \t]*files[ \t]*=[ \t]*\{([^}\r\n]*)\}")


def targets_path(root=REPO):
    return root / "tools" / "nexus" / "targets.toml"


def publication_path(root, mod):
    return root / "mods" / mod / "Nexus" / "publication.toml"


def load_config(root=REPO):
    config = tomllib.loads(targets_path(root).read_text(encoding="utf-8"))
    if "mods" in config:
        raise ValueError("Move mod settings from targets.toml to each Nexus/publication.toml")
    config["mods"] = {}
    pages = {}
    for path in sorted((root / "mods").glob("*/Nexus/publication.toml")):
        mod = path.parents[1].name
        try:
            text = path.read_text(encoding="utf-8-sig")
            item = tomllib.loads(text)
            page, files = item["page"], item["files"]
            if type(page) is not int or page <= 0:
                raise ValueError("Expected a positive Nexus page number")
            if page in pages:
                raise ValueError(f"Found duplicate Nexus page {page} for {mod} and {pages[page]}")
            if not FILES.search(text):
                raise ValueError("Expected an inline files table")
            if (not isinstance(files, dict) or not files or
                    any(not re.fullmatch(r"[1-9][0-9]*", u) or not isinstance(fid, str) or not fid
                        for u, fid in files.items()) or len(set(files.values())) != len(files)):
                raise ValueError("Expected distinct Nexus file IDs by Update")
            if not isinstance(item["dependencies"], list):
                raise ValueError("Expected a dependency list")
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError(f"{path}: {exc}") from exc
        pages[page] = mod
        config["mods"][mod] = item
    return config


def published_files(target, update, file_id):
    files = {u: fid for u, fid in target["files"].items() if int(u) in target["supported_updates"]}
    files[str(update)] = file_id
    return files


def bind_file(root, mod, target, update, file_id):
    # publish holds the mod's lock across remote writes and local registration.
    path = publication_path(root, mod)
    original = path.read_bytes()
    text = original.decode("utf-8-sig")
    current = tomllib.loads(text)
    key = str(update)
    updates = tomllib.loads(targets_path(root).read_text(encoding="utf-8"))["supported_updates"]
    if (current["page"] != target["page"] or update not in updates
            or updates != target["supported_updates"]):
        raise ValueError(f"Target changed for {mod} Update {update}")
    files = current["files"]
    desired = published_files(target, update, file_id)
    if files == desired:
        return
    if (files != target["files"] or files.get(key, file_id) != file_id
            or any(u != key and fid == file_id for u, fid in files.items())):
        raise ValueError(f"Conflicting file binding for {mod} Update {update}")

    # Preserve comments, whitespace and line endings. Require the result to
    # parse to the original configuration with only files changed.
    current["files"] = desired
    field = FILES.search(text)
    if not field:
        raise ValueError(f"Expected inline files table for {mod}")
    entries = ", ".join(f"{u} = {json.dumps(fid)}" for u, fid in desired.items())
    updated = text[:field.start(1)] + f" {entries} " + text[field.end(1):]
    if tomllib.loads(updated) != current:
        raise ValueError(f"Unexpected configuration change for {mod}")
    out = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    pending = Path(out.name)
    try:
        with out:
            out.write(updated.encode("utf-8-sig" if original.startswith(b"\xef\xbb\xbf") else "utf-8"))
            out.flush()
            os.fsync(out.fileno())
        if path.read_bytes() != original:
            raise ValueError("publication.toml changed while saving. Retry registration")
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)
