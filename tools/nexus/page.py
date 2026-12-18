"""Read owned Nexus pages and apply reviewed text edits from local drafts."""

from difflib import unified_diff
import html
from http.client import HTTPException
import json
import time

from tools.unreal_coordination import try_lock
from tools.voyage_tools.paths import REPO


EDITABLE = {"summary": "summary.txt", "description": "description.bbcode"}


def read_page(api, mod_id, page):
    details = api.get(f"mods/{mod_id}")["data"]
    if (details["id"] != mod_id or str(details["game_scoped_id"]) != str(page)
            or details["status"] != "published"):
        raise ValueError("Unexpected Nexus page or publication status")
    # The detail endpoint omits the short text. Batch lookup is a read-only POST.
    rows = api.post("mods/batch", {"mod_ids": [mod_id]})["mods"]
    if len(rows) != 1 or rows[0]["id"] != mod_id or rows[0]["status"] != "published":
        raise ValueError("Missing or mismatched Nexus summary")
    description = (details["description"] or "").replace("\n<br />", "\n")
    return dict(id=mod_id, page=page, name=details["name"], version=details["version"],
                category=details["category"], tags=details["tags"],
                summary=rows[0]["summary"], description=html.unescape(description))


def export_page(folder, current):
    folder.mkdir(parents=True, exist_ok=False)
    for field, filename in EDITABLE.items():
        (folder / filename).write_text(current[field], encoding="utf-8", newline="\n")
    backup = json.dumps(current, ensure_ascii=False, indent=2)
    (folder / "original.json").write_text(backup + "\n", encoding="utf-8", newline="\n")


def changes_from(folder, current):
    original = json.loads((folder / "original.json").read_text(encoding="utf-8-sig"))
    if any(original[key] != current[key] for key in ("id", "page")):
        raise ValueError("Draft belongs to a different Nexus page")
    changes = {}
    for field, filename in EDITABLE.items():
        text = (folder / filename).read_text(encoding="utf-8-sig")
        if text == original[field]:
            continue
        if field == "summary":
            text = " ".join(text.split())
            if len(text) > 350:
                raise ValueError("Nexus summary exceeds 350 characters")
        if not text.strip():
            raise ValueError(f"Empty {field} is not allowed")
        if text == current[field] or text == original[field]:
            continue
        if current[field] != original[field]:
            raise ValueError(f"Nexus {field} changed since export. Review a fresh draft")
        changes[field] = text
    return changes


def save_page(api, current, changes):
    mod_id, page = current["id"], current["page"]
    latest = read_page(api, mod_id, page)
    if any(latest[k] != current[k] for k in changes):
        raise ValueError("Page changed during review. Check the diff again")
    failure = None
    try:
        api.update_page(mod_id, changes)
    except (OSError, HTTPException, ValueError) as exc:
        # The server may have committed before the connection dropped.
        failure = exc
    for delay in (0, 1, 3):
        if delay:
            time.sleep(delay)
        after = read_page(api, mod_id, page)
        if all(after[k] == text for k, text in changes.items()):
            return
        if any(after[k] not in (latest[k], text) for k, text in changes.items()):
            break
    raise ValueError(f"Page write not confirmed. Check live text before retrying: "
                     f"{failure or 'readback differs'}")


def edit_page(api, mod_id, mod, page, *, export=None, draft=None, apply=False, root=REPO):
    if apply and (draft is None or export is not None):
        raise ValueError("Applying edits requires a draft")
    current = read_page(api, mod_id, page)
    if export is not None:
        export_page(export, current)
        return dict(page=page, action="exported", draft=str(export))
    if draft is None:
        return dict(action="show", **current)
    changes = changes_from(draft, current)
    if not changes:
        return dict(page=page, action="unchanged")
    diff = {k: list(unified_diff(current[k].split("\n"), text.split("\n"),
                                 fromfile=f"Nexus/{k}", tofile=EDITABLE[k], lineterm=""))
            for k, text in changes.items()}
    if not apply:
        return dict(page=page, action="preview", diff=diff)
    folder = root / "Tmp" / "Nexus"
    folder.mkdir(parents=True, exist_ok=True)
    lock = try_lock(folder / f"{mod}.lock")
    if lock is None:
        raise ValueError(f"Nexus operation already running for {mod}")
    with lock:
        save_page(api, current, changes)
    return dict(page=page, action="updated", diff=diff)
