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
        if current["page"] != target["page"] or update not in config["supported_updates"]:
            raise ValueError(f"Target changed for {mod} Update {update}")
        files = current["files"]
        if files.get(key) == file_id:
            return
        if key in files or file_id in files.values():
            raise ValueError(f"Conflicting file binding for {mod} Update {update}")

        # Preserve comments, whitespace and line endings. Require the result to
        # parse to exactly the original configuration plus this one binding.
        files[key] = file_id
        section = re.search(rf"(?m)^[ \t]*\[mods\.{re.escape(mod)}\][ \t]*(?:#.*)?\r?$", text)
        if not section:
            raise ValueError(f"Missing [mods.{mod}] section")
        field = re.compile(r"(?m)^[ \t]*files[ \t]*=[ \t]*\{([^}\r\n]*)\}").search(
            text, section.end())
        if not field:
            raise ValueError(f"Expected inline files table for {mod}")
        old = field[1].rstrip()
        pos = field.start(1) + len(old)
        addition = (", " if old else " ") + f"{update} = {json.dumps(file_id)}"
        updated = text[:pos] + addition + text[pos:]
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
