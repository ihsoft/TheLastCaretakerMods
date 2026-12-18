"""Reconcile release identity independently of the primary download."""

from .release import entries


def active_files(chains, files, reviewing=None):
    if len(set(files.values())) != len(files) or not set(files.values()) <= chains.keys():
        raise ValueError("Missing or ambiguous file binding")
    active = {}
    for fid, versions in chains.items():
        live = [v for v in versions if v["category"] not in ("archived", "removed")]
        if not live:
            continue
        if fid not in files.values() or len(live) != 1 or live[0]["category"] != "main":
            raise ValueError(f"Review unexpected active file {fid}")
        version = live[0]
        scan = version["security_scan_status"]
        processing = version["version"] == reviewing and scan in ("pending", "unverified")
        if (scan != "cleared" and not processing) or not version["supports_mod_managers"]:
            raise ValueError(f"File {fid} not ready: scan={version['security_scan_status']}, "
                             f"mod managers={version['supports_mod_managers']}")
        active[fid] = version
    return active


def plan(release, target, snapshot, archive, primary, update=None):
    page, chains, changes = snapshot
    files = target["files"]
    active = active_files(chains, files, reviewing=str(release.number))
    primary_id = files.get(str(primary))
    current = [int(u) for u, fid in files.items() if fid in active and active[fid]["is_primary"]]
    if len(current) != 1:
        raise ValueError("Expected exactly one primary")
    # The game can switch before a mod has its first file for the new Update.
    if current[0] != primary and (primary_id or update not in (None, primary)):
        raise ValueError(f"Expected primary for Update {primary}, found Update {current[0]}")
    n = release.number
    history = [v for versions in chains.values() for v in versions]
    if max(int(v["version"]) for v in history) != page:
        raise ValueError("Page version differs from highest file version")
    matches = [v for v in history if int(v["version"]) == n]
    notes = [c["entries"] for c in changes if c["version"] == str(n)]
    if notes and (len(notes) != 1 or
                  [line for item in notes[0] for line in entries(item)] != release.notes):
        raise ValueError(f"Conflicting changelog for V{n}")
    result = dict(local=n, page=page, primary_update=current[0], target_primary_update=primary,
                  active={u: v["version"] for u, fid in files.items()
                          if (v := active.get(fid))})
    if n < page or len(matches) > 1:
        raise ValueError(f"Stale or ambiguous release V{n} on page V{page}")
    fid = files.get(str(update))
    if matches:
        version = matches[0]
        actual = version["file"]["id"]
        # A retired branch may still own the highest global release number.
        retired = (version["category"] == "archived" and actual in files.values()
                   and actual not in active and update is None)
        if not retired and (active.get(actual) != version or (update is not None and actual != fid)):
            raise ValueError(f"V{n} already exists outside the requested active branch")
        remote = archive(version)
        if (remote["size"] != release.size or version["size_in_bytes"] != release.size
                or remote["hashes"]["SHA256"].lower() != release.sha256):
            raise ValueError(f"Different ZIP already published as V{n}")
        result.update(action="verified" if notes else "add-changelog", file_id=actual,
                      category=version["category"],
                      version_id=version["id"], sha256_match=True)
        if not retired and version["security_scan_status"] != "cleared":
            result["scan"] = version["security_scan_status"]
            if notes:
                result["action"] = "await-scan"
    else:
        if n != page + 1 or notes:
            raise ValueError("Release gap or existing changelog without file")
        if update is None:
            raise ValueError("Unpublished release, specify plan with --update")
        if fid and fid not in active:
            raise ValueError("Cannot update a retired chain")
        result.update(action="new-version" if fid else "new-file",
                      file_id=fid, update=update, version=str(n), file_category="main",
                      name=f"{release.mod} V{n} (Update {update})",
                      primary_mod_manager_download=update == primary, update_mod_version=True)
        if fid:
            result.update(previous_version_id=active[fid]["id"], archive_existing_file=True)
    if result["action"] not in ("verified", "await-scan"):
        result["changelog"] = release.notes
    return result


def transition(target, snapshot, primary, successor):
    page, chains, _ = snapshot
    files = target["files"]
    active = active_files(chains, files)
    new = active.get(files.get(str(successor)))
    if not new:
        raise ValueError(f"No active Update {successor} file")
    if primary == successor:
        others = [int(u) for u, fid in files.items() if fid in active and int(u) != successor]
        if len(others) > 1:
            raise ValueError("Ambiguous retirement: multiple other active chains")
        primary = others[0] if others else None
    old = active.get(files.get(str(primary)))
    if sum(v["is_primary"] for v in active.values()) != 1:
        raise ValueError("Expected exactly one primary")
    steps = []
    if not new["is_primary"]:
        if not old or not old["is_primary"]:
            raise ValueError("Unexpected current primary")
        steps.append(f"Promote Update {successor} V{new['version']} (version ID {new['id']})")
    if old:
        steps.append(f"Archive Update {primary} V{old['version']} (version ID {old['id']})")
    return dict(action="web" if steps else "complete", steps=steps, preserve_page_version=page)
