"""Prepare V1 on an owned, unpublished page. Public registration stays separate."""

import json
import time

from tools.voyage_tools.paths import REPO
from .api import Nexus
from .dependencies import check_dependencies, named_ranges
from .match_images import match_gallery
from .page import page_diff, page_lock, read_page, read_texts, save_page
from .publish import checkpoint, execute, publication_state, reconcile
from .register import unregistered
from .release import retained
from .verify import wait_for_scan


class DraftNexus(Nexus):
    def owned_draft(self, page):
        rows = self.pages("team-mods?game_id=8289&affiliation=owner", "mods")
        matches = [row["mod"]["id"] for row in rows if row["affiliation"] == "owner"
                   and row["mod"]["status"] == "not_published"
                   and str(row["mod"]["game_scoped_id"]) == str(page)
                   and str(row["mod"]["game"]["id"]) == "8289"]
        if len(matches) != 1 or not matches[0].isdecimal():
            raise ValueError("Expected one unpublished The Last Caretaker page owned by this account")
        return matches[0]

    def page_summary(self, mod_id, page):
        # v1 withholds draft text and the v3 batch read can lag a successful PATCH.
        query = """query DraftSummary($page: ID!) {
            mod(gameId: 8289, modId: $page) { gameId modId uid status summary }
        }"""
        response = self._post_json("v2/graphql", dict(query=query, variables=dict(page=page)))
        row = (response.get("data") or {}).get("mod")
        if (response.get("errors") or not row or row["uid"] != mod_id
                or str(row["gameId"]) != "8289" or str(row["modId"]) != str(page)
                or row["status"] != "not_published" or not isinstance(row["summary"], str)):
            raise ValueError(f"Missing or mismatched draft summary for page {page}")
        return row["summary"]

    def snapshot(self, mod_id):
        path = f"mods/{mod_id}"
        mod = self.get(path)["data"]
        if (mod["id"] != mod_id or mod["status"] != "not_published"
                or str(mod["game_id"]) != "8289"):
            raise ValueError("Draft identity or visibility changed")
        chains = self.file_history(mod_id)
        if len(chains) > 1 or any(len(chain) != 1 for chain in chains.values()):
            raise ValueError("Unexpected files on draft")
        # The site's default version (e.g. 1.0) is only a label before the first file.
        if not chains and mod["main_file_version"] is not None:
            raise ValueError("Draft already has a primary download")
        return int(mod["version"]) if chains else None, chains, self.pages(path + "/changelogs")


def prepare_draft(api, mod, *, page, update, version, dependencies=(), apply=False, wait=300, root=REPO):
    path, config = unregistered(mod, root)
    if page < 1 or any(t["page"] == page for t in config["mods"].values()):
        raise ValueError("Specify an unregistered Nexus page")
    primary = config["supported_updates"][0]
    release = retained(mod, root)
    if version != 1 or release.number != version or update != primary:
        raise ValueError("Draft requires retained V1 and the primary Update")
    target = dict(page=page, draft=True, files={}, requirements=named_ranges(config, dependencies),
                  supported_updates=config["supported_updates"])
    folder = root / "Tmp" / "Nexus"
    pending = folder / f"{mod}.draft.json"
    review = folder / f"{mod}.draft-review.json"
    with page_lock(root, mod):
        mod_id = api.owned_draft(page)
        identity, state = publication_state(pending, mod_id, release, target, primary, update)
        result, _ = reconcile(api, mod_id, release, target, primary, update, state)
        details = api.get(f"mods/{mod_id}")["data"]
        gallery = match_gallery(api, mod, details, root, draft=True)
        current = read_page(api, mod_id, page, draft=True)
        texts = read_texts(path.parent)
        changes = {k: v for k, v in texts.items() if v != current[k]}
        selection = dict(identity=identity, page=page, name=current["name"], gallery=gallery,
                         texts=texts, before={k: current[k] for k in texts})
        if not apply:
            checkpoint(review, selection)
            return dict(action="preview", page=page, name=current["name"], gallery=gallery,
                        release=result, dependencies=list(target["requirements"]),
                        diff=page_diff(current, changes))
        if not review.exists() or json.loads(review.read_text(encoding="utf-8")) != selection:
            raise ValueError("Missing or stale draft review. Run draft without --apply first")
        if changes:
            review.unlink()
            save_page(api, current, changes, expected=texts, draft=True)
            checkpoint(review, selection, before=texts)
        result = execute(api, mod_id, release, target, primary, update, pending)
        check_dependencies(api, result, target["requirements"], write=True)
        if result["action"] == "await-scan":
            wait_for_scan(api, result, time.monotonic() + wait)
        _, state = publication_state(pending, mod_id, release, target, primary, update)
        final, snapshot = reconcile(api, mod_id, release, target, primary, update, state)
        if snapshot[1][final["file_id"]][0]["description"] != f"For Update {update}":
            raise ValueError("Unexpected draft file description")
        after = read_page(api, mod_id, page, draft=True)
        if any(after[k] != v for k, v in texts.items()):
            raise ValueError("Draft text changed. Review the draft again")
        if final["action"] == "verified":
            final["action"] = "draft-ready"
        return dict(final, page_number=page, name=after["name"], gallery=gallery,
                    status="not_published", scan=final.get("scan", "cleared"),
                    page_text=list(texts), dependencies=result["dependencies"])
