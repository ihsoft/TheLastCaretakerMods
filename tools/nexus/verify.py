"""Read back the retained release and the primary visible without credentials."""

import time
from urllib.error import HTTPError

from .dependencies import check_dependencies
from .match_images import verify_gallery
from .planner import plan


def pause(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return False
    time.sleep(min(15, remaining))
    return True


def public_status(api, mod_id, target, result, deadline):
    # A patch for an alternative can have a higher number than the primary.
    primary_id = result["primary_version_id"]
    while True:
        try:
            page = api.public_page(target["page"])
        except HTTPError as exc:
            if exc.code != 404:
                raise
            reason = "Public page not found"
        else:
            if page["id"] != mod_id:
                raise ValueError("Unexpected public mod ID")
            main = page["main_file_version"] or {}
            result["public_primary_id"] = main.get("id")
            if page["status"] != "published" or page["version"] != str(result["page"]):
                reason = f"Public page is {page['status']} V{page['version']}"
            elif (main.get("id") != primary_id or not main.get("is_primary")
                  or not main.get("supports_mod_managers")):
                reason = f"Waiting for public primary {primary_id}"
            else:
                result["has_description"] = bool((page["description"] or "").strip())
                return page
        if not pause(deadline):
            result.update(action="await-public", reason=reason)
            return


def wait_for_scan(api, result, deadline):
    while pause(deadline):
        version = api.get(f"mod-file-versions/{result['version_id']}")["data"]
        if version["id"] != result["version_id"] or version["file"]["id"] != result["file_id"]:
            raise ValueError("Unexpected version during scan")
        scan = version["security_scan_status"]
        if scan == "cleared":
            return True
        if scan not in ("pending", "unverified"):
            raise ValueError(f"File scan failed: {scan}")
        result["scan"] = scan
    return False


def verify(api, mod_id, release, target, primary, wait, published=None):
    """Poll just the pending version, then recheck the full state after clearance."""
    deadline = time.monotonic() + wait
    expected = published
    while True:
        snapshot = api.snapshot(mod_id)
        result = plan(release, target, snapshot, api.archive, primary)
        if expected and any(result.get(k) != expected[k] for k in ("version_id", "file_id")):
            raise ValueError("Release identity changed during verification")
        check_dependencies(api, result, target["requirements"])
        if result["action"] != "await-scan":
            break
        if not wait_for_scan(api, result, deadline):
            return result
        expected = result

    if result["action"] not in ("verified", "review-files"):
        return result
    update = next((u for u, fid in target["files"].items() if fid == result["file_id"]), None)
    if update:
        chain = snapshot[1][result["file_id"]]
        version = next(v for v in chain if v["id"] == result["version_id"])
        if version["description"] != f"For Update {update}":
            raise ValueError(f"Expected file description for Update {update}")
    page = public_status(api, mod_id, target, result, deadline)
    if page is not None and published is None:
        gallery = verify_gallery(api, release.mod, target, page)
        result["gallery"] = gallery
        if gallery["action"] == "review-gallery" and result["action"] == "verified":
            result["action"] = "review-gallery"
    return result
