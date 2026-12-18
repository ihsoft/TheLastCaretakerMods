"""Publish a retained release. Reconcile uncertain writes before continuing."""

import json
import os
import time
from http.client import HTTPException
from urllib.error import HTTPError

from tools.voyage_tools.paths import REPO
from .page import LocalPage, page_lock
from .planner import plan
from .dependencies import check_dependencies
from .targets import bind_file, published_files
from .verify import verify


def checkpoint(path, state, **changes):
    state.update(changes)
    pending = path.with_suffix(".pending")
    with pending.open("w", encoding="utf-8") as out:
        json.dump(state, out)
        out.flush()
        os.fsync(out.fileno())
    pending.replace(path)


def wait_available(api, upload_id):
    for delay in (0, 1, 2, 4, 8, 15):
        if delay:
            time.sleep(delay)
        upload = api.get(f"uploads/{upload_id}")["data"]
        if upload["id"] != upload_id:
            raise ValueError("Unexpected upload identity")
        if upload["state"] == "available":
            return
    raise ValueError("Upload not available. Check finalisation before retrying")


def create_file(api, mod_id, preview, upload_id):
    body = {key: preview[key] for key in (
        "name", "version", "file_category", "primary_mod_manager_download", "update_mod_version")}
    body.update(upload_id=upload_id, allow_mod_manager_download=True,
                show_requirements_pop_up=preview["show_requirements_pop_up"],
                description=f"For Update {preview['update']}")
    if preview["action"] == "new-file":
        result = api.post("mod-files", dict(body, mod_id=mod_id))
        # Nexus has returned the initial version ID here despite the file schema.
        return dict(created_id=result["id"])
    fid = preview["file_id"]
    result = api.post(f"mod-files/{fid}/versions", dict(
        body, previous_version_id=preview["previous_version_id"], archive_existing_file=True))
    return dict(file_id=result["file"]["id"], version_id=result["version"]["id"])


def reconcile(api, mod_id, release, target, primary, update, state):
    snapshot = api.snapshot(mod_id)
    files = target["files"].copy()
    # Only the recorded attempt can introduce a new chain. Validate the complete
    # history, selected Update, archive and primary before accepting the binding.
    if state.get("new_chain") and state["phase"] in ("file", "notes"):
        candidates = [fid for fid, versions in snapshot[1].items()
                      if fid not in state["previous_files"] and len(versions) == 1
                      and versions[0]["version"] == str(release.number)
                      and versions[0]["name"] == state["name"]]
        if len(candidates) != 1:
            raise ValueError("New file not uniquely visible yet. Do not repeat creation")
        fid = candidates[0]
        version_id = snapshot[1][fid][0]["id"]
        # Earlier checkpoints recorded POST's ambiguous ID as file_id.
        response_id = state.get("created_id", state.get("file_id"))
        if response_id is not None and response_id not in (fid, version_id):
            raise ValueError("Created ID does not match the new file or its version")
        if state.get("file_id") == version_id:
            state["file_id"] = fid
        files.setdefault(str(update), fid)
    result = plan(release, dict(target, files=files), snapshot, api.archive, primary, update)
    if result.get("sha256_match") and "plan" in state:
        prior = state["plan"].get("previous_version_id")
        if prior and not any(v["id"] == prior and v["category"] == "archived"
                             for v in snapshot[1][result["file_id"]]):
            raise ValueError("Previous version was not archived as requested")
    for key in ("file_id", "version_id"):
        if state.get(key) and result.get(key) != state[key]:
            raise ValueError(f"Unexpected {key} during publication")
    return result, snapshot


def read_after_write(api, mod_id, release, target, primary, update, state):
    # File scanning, manifest generation and changelog visibility can lag a 201.
    # Only repeat reads. Keep the checkpoint if a consistent result never arrives.
    for delay in (0, 1, 2, 4, 8):
        if delay:
            time.sleep(delay)
        try:
            result, _ = reconcile(api, mod_id, release, target, primary, update, state)
        except HTTPError as exc:
            if exc.code != 404 or delay == 8:
                raise
            continue
        except ValueError:
            if delay == 8:
                raise
            continue
        if result["action"] in ("verified", "await-scan") or (
                state["phase"] == "file" and result["action"] == "add-changelog"):
            return result
    raise ValueError("Publication not visible yet. Recheck with the same command")


def publication_state(path, mod_id, release, target, primary, update):
    identity = dict(mod_id=mod_id, update=update, primary=primary, number=release.number,
                    sha256=release.sha256, notes=release.notes, requirements=target["requirements"],
                    supported_updates=target["supported_updates"])
    state = {}
    if path.exists():
        state = json.loads(path.read_text(encoding="utf-8"))
        if state["identity"] != identity:
            raise ValueError("A different publication is unresolved")
    return identity, state


def preview_publication(api, mod_id, release, target, primary, update, root=REPO):
    # A resumed upload can already have a new file ID absent from publication.toml.
    path = root / "Tmp" / "Nexus" / f"{release.mod}.json"
    with page_lock(root, release.mod):
        _, state = publication_state(path, mod_id, release, target, primary, update)
        result, _ = reconcile(api, mod_id, release, target, primary, update, state)
        check_dependencies(api, result, target["requirements"])
        comparison = LocalPage(api, mod_id, release.mod, target["page"], root)
        result["page_text"] = comparison.preview([release.number, update])
        if comparison.changes and result["action"] == "verified":
            result["action"] = "update-page"
        return result


def execute(api, mod_id, release, target, primary, update, path):
    identity, state = publication_state(path, mod_id, release, target, primary, update)
    result, snapshot = reconcile(api, mod_id, release, target, primary, update, state)
    if result["action"] in ("verified", "await-scan"):
        return result
    if state.get("phase") == "notes":
        raise ValueError("Changelog POST unresolved. Do not append again")
    text = "\n".join(release.notes)
    if not 1 <= len(text) <= 65535:
        raise ValueError("Changelog outside Nexus length limits")

    if result["action"] in ("new-file", "new-version"):
        if state and (state["phase"] != "finalise" or state["plan"] != result):
            raise ValueError("File POST unresolved or target changed. Do not repeat creation")
        if len(result["name"]) > 50:
            raise ValueError("File display name exceeds 50 characters")
        if not state:
            content = release.content()
            upload_id = api.upload(release.path.name, content)
            checkpoint(path, state, identity=identity, phase="finalise", plan=result,
                       upload_id=upload_id, previous_files=list(snapshot[1]),
                       new_chain=result["action"] == "new-file", name=result["name"])
            api.post(f"uploads/{upload_id}/finalise", {})
        wait_available(api, state["upload_id"])
        latest, _ = reconcile(api, mod_id, release, target, primary, update, state)
        if latest != result:
            raise ValueError("Publication target changed during upload")
        checkpoint(path, state, phase="file")
        ids = create_file(api, mod_id, result, state["upload_id"])
        checkpoint(path, state, **ids)
        result = read_after_write(api, mod_id, release, target, primary, update, state)

    if result["action"] == "add-changelog":
        checkpoint(path, state, identity=identity, phase="notes", file_id=result["file_id"],
                   version_id=result["version_id"])
        api.post(f"mods/{mod_id}/changelogs", dict(version=str(release.number), changelog=text))
        result = read_after_write(api, mod_id, release, target, primary, update, state)
    return result


def publish(api, mod_id, release, target, primary, update, root=REPO, *, wait=300):
    path = root / "Tmp" / "Nexus" / f"{release.mod}.json"
    with page_lock(root, release.mod):
        try:
            comparison = LocalPage(api, mod_id, release.mod, target["page"], root)
            comparison.check_review([release.number, update])
            result = execute(api, mod_id, release, target, primary, update, path)
            check_dependencies(api, result, target["requirements"], write=True)
            if str(update) not in target["files"] or result.get("retire_updates"):
                bind_file(root, release.mod, target, update, result["file_id"])
                result["registered_update"] = update
            path.unlink(missing_ok=True)
        except (OSError, HTTPException, ValueError, KeyError, TypeError) as exc:
            if path.exists():
                raise ValueError(f"{exc}. Recovery state: {path}") from exc
            raise
        # File registration is complete. A page failure must not force another upload.
        try:
            page_text = comparison.apply(api)
        except (OSError, HTTPException, ValueError, KeyError, TypeError) as exc:
            raise ValueError(f"Nexus version {result['version_id']} recorded. "
                             f"Check page --local --mod {release.mod} before retrying: {exc}") from exc
        files = published_files(target, update, result["file_id"])
        try:
            final = verify(api, mod_id, release, dict(target, files=files), primary, wait, result)
        except (OSError, HTTPException, ValueError, KeyError, TypeError) as exc:
            raise ValueError(f"Nexus version {result['version_id']} recorded. "
                             f"Recheck with status --mod {release.mod}: {exc}") from exc
        final["page_text"] = page_text
        for key in ("registered_update", "retire_updates"):
            if key in result:
                final[key] = result[key]
        return final
