"""Persist a verified Nexus chain without rewriting unrelated TOML settings."""

import json
import os
from pathlib import Path
import re
import tempfile
import tomllib

from tools.unreal_coordination import try_lock
from tools.voyage_tools.paths import REPO


def targets_path(root=REPO):
    return root / "tools" / "nexus" / "targets.toml"


def published_files(target, update, file_id):
    files = {u: fid for u, fid in target["files"].items() if int(u) in target["supported_updates"]}
    files[str(update)] = file_id
    return files


def bind_file(root, mod, target, update, file_id):
    # Different mods can publish concurrently but share one configuration.
    lock = try_lock(root / "Tmp" / "Nexus" / "targets.lock")
    if lock is None:
        raise ValueError("Another publication is saving targets.toml. Retry to register the file")
    with lock:
        path = targets_path(root)
        original = path.read_bytes()
        text = original.decode("utf-8")
        config = tomllib.loads(text)
        current = config["mods"][mod]
        key = str(update)
        updates = config["supported_updates"]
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
        # parse to the original configuration with only this mod's table changed.
        current["files"] = desired
        section = re.search(rf"(?m)^[ \t]*\[mods\.{re.escape(mod)}\][ \t]*(?:#.*)?\r?$", text)
        if not section:
            raise ValueError(f"Missing [mods.{mod}] section")
        field = re.compile(r"(?m)^[ \t]*files[ \t]*=[ \t]*\{([^}\r\n]*)\}").search(
            text, section.end())
        if not field:
            raise ValueError(f"Expected inline files table for {mod}")
        entries = ", ".join(f"{u} = {json.dumps(fid)}" for u, fid in desired.items())
        updated = text[:field.start(1)] + f" {entries} " + text[field.end(1):]
        if tomllib.loads(updated) != config:
            raise ValueError(f"Unexpected configuration change for {mod}")
        out = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
        pending = Path(out.name)
        try:
            with out:
                out.write(updated.encode("utf-8"))
                out.flush()
                os.fsync(out.fileno())
            if path.read_bytes() != original:
                raise ValueError("targets.toml changed while saving. Retry registration")
            pending.replace(path)
        finally:
            pending.unlink(missing_ok=True)
