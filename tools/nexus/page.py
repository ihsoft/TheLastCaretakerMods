"""Compare owned Nexus pages with mod texts or exported drafts and apply reviewed edits."""

from difflib import unified_diff
import html
from http.client import HTTPException
import json
import time

from tools.coordination.locks import try_lock
from tools.voyage_tools.paths import REPO
from .targets import publication_path


EDITABLE = {"summary": "summary.txt", "description": "description.bbcode"}


def read_page(api, mod_id, page, *, draft=False):
    details = api.get(f"mods/{mod_id}")["data"]
    if (details["id"] != mod_id or str(details["game_scoped_id"]) != str(page)
            or details["status"] != ("not_published" if draft else "published")):
        raise ValueError("Unexpected Nexus page or publication status")
    description = (details["description"] or "").replace("\n<br />", "\n")
    return dict(id=mod_id, page=page, name=details["name"], version=details["version"],
                category=details["category"], tags=details["tags"],
                summary=api.page_summary(mod_id, page), description=html.unescape(description))


def export_page(folder, current):
    folder.mkdir(parents=True, exist_ok=False)
    for field, filename in EDITABLE.items():
        (folder / filename).write_text(current[field], encoding="utf-8", newline="\n")
    backup = json.dumps(current, ensure_ascii=False, indent=2)
    (folder / "original.json").write_text(backup + "\n", encoding="utf-8", newline="\n")


def read_texts(folder):
    texts = {}
    for field, filename in EDITABLE.items():
        text = (folder / filename).read_text(encoding="utf-8-sig")
        if field == "summary":
            text = " ".join(text.split())
            if len(text) > 350:
                raise ValueError("Nexus summary exceeds 350 characters")
        if not text.strip() or "{{" in text or "}}" in text:
            raise ValueError(f"Empty {field} or unfilled template in {folder / filename}")
        texts[field] = text
    return texts


def page_diff(current, changes):
    return {k: list(unified_diff(current[k].split("\n"), text.split("\n"),
                                 fromfile=f"Nexus/{k}", tofile=EDITABLE[k], lineterm=""))
            for k, text in changes.items()}


def changes_from(folder, current):
    original = json.loads((folder / "original.json").read_text(encoding="utf-8-sig"))
    if any(original[key] != current[key] for key in ("id", "page")):
        raise ValueError("Draft belongs to a different Nexus page")
    changes = {}
    for field, text in read_texts(folder).items():
        if text == current[field] or text == original[field]:
            continue
        if current[field] != original[field]:
            raise ValueError(f"Nexus {field} changed since export. Review a fresh draft")
        changes[field] = text
    return changes


def save_page(api, current, changes, *, expected=None, draft=False):
    mod_id, page = current["id"], current["page"]
    latest = read_page(api, mod_id, page, draft=draft)
    expected = changes if expected is None else expected
    if any(latest[k] != current[k] for k in expected):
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
        after = read_page(api, mod_id, page, draft=draft)
        if all(after[k] == text for k, text in expected.items()):
            return
        if any(after[k] not in (latest[k], text) for k, text in expected.items()):
            break
    differing = ", ".join(k for k, text in expected.items() if after[k] != text)
    raise ValueError(f"Page write not confirmed ({differing}). Check live text before retrying: "
                     f"{failure or 'readback differs'}")


def page_lock(root, mod):
    folder = root / "Tmp" / "Nexus"
    folder.mkdir(parents=True, exist_ok=True)
    lock = try_lock(folder / f"{mod}.lock")
    if lock is None:
        raise ValueError(f"Nexus operation already running for {mod}")
    return lock


class LocalPage:
    """Compare both maintained texts and pin the exact before/after pair for review."""

    def __init__(self, api, mod_id, mod, page, root=REPO):
        self.folder = publication_path(root, mod).parent
        self.review = root / "Tmp" / "Nexus" / f"{mod}.page.json"
        self.texts = read_texts(self.folder)
        self.current = read_page(api, mod_id, page)
        self.changes = {k: v for k, v in self.texts.items() if v != self.current[k]}

    def snapshot(self, release):
        return dict(id=self.current["id"], page=self.current["page"], release=release,
                    before={k: self.current[k] for k in EDITABLE}, after=self.texts)

    def preview(self, release=None):
        if not self.changes:
            self.review.unlink(missing_ok=True)
            return dict(action="unchanged")
        self.review.parent.mkdir(parents=True, exist_ok=True)
        self.review.write_text(json.dumps(self.snapshot(release)), encoding="utf-8")
        return dict(action="preview", diff=page_diff(self.current, self.changes))

    def check_review(self, release=None):
        if not self.changes:
            return
        if (not self.review.exists() or
                json.loads(self.review.read_text(encoding="utf-8")) != self.snapshot(release)):
            command = "plan" if release else "page --local"
            raise ValueError(f"Missing or stale page comparison. Review {command} for this mod")

    def apply(self, api):
        if read_texts(self.folder) != self.texts:
            raise ValueError("Local page text changed during publication")
        if self.changes:
            save_page(api, self.current, self.changes, expected=self.texts)
        else:
            latest = read_page(api, self.current["id"], self.current["page"])
            if any(latest[k] != v for k, v in self.texts.items()):
                raise ValueError("Nexus page text changed during publication")
        self.review.unlink(missing_ok=True)
        return dict(action="updated" if self.changes else "unchanged", fields=list(self.changes))


def edit_page(api, mod_id, mod, page, *, export=None, draft=None, local=False, apply=False, root=REPO):
    if local:
        with page_lock(root, mod):
            comparison = LocalPage(api, mod_id, mod, page, root)
            if not apply:
                return dict(page=page, **comparison.preview())
            comparison.check_review()
            return dict(page=page, **comparison.apply(api))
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
    diff = page_diff(current, changes)
    if not apply:
        return dict(page=page, action="preview", diff=diff)
    with page_lock(root, mod):
        save_page(api, current, changes)
    return dict(page=page, action="updated", diff=diff)
