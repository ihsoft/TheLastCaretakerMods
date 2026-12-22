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
        if len(live) != 1 or live[0]["category"] != "main":
            raise ValueError(f"Review unexpected active file {fid}")
        version = live[0]
        scan = version["security_scan_status"]
        processing = version["version"] == reviewing and scan in ("pending", "unverified")
        if (scan != "cleared" and not processing) or not version["supports_mod_managers"]:
            raise ValueError(f"File {fid} not ready: scan={version['security_scan_status']}, "
                             f"mod managers={version['supports_mod_managers']}")
        active[fid] = version
    if missing := set(files.values()) - active.keys():
        raise ValueError(f"Expected active files are not live: {sorted(missing)}")
    return active


def new_file(release, target, primary, update, fid=None):
    return dict(action="new-version" if fid else "new-file",
                show_requirements_pop_up=bool(target.get("requirements")),
                file_id=fid, update=update, version=str(release.number), file_category="main",
                name=f"{release.mod} V{release.number} (Update {update})",
                primary_mod_manager_download=update == primary, update_mod_version=True)


def plan(release, target, snapshot, archive, primary, update=None):
    page, chains, changes = snapshot
    files = target["files"]
    if target.get("draft") and not files:
        if (page is not None or chains or changes or release.number != 1 or update != primary):
            raise ValueError("First upload requires an empty draft and V1 for the primary Update")
        return dict(new_file(release, target, primary, update), changelog=release.notes)
    active = active_files(chains, files, reviewing=str(release.number))
    primary_id = files.get(str(primary))
    primaries = [fid for fid, v in active.items() if v["is_primary"]]
    if len(primaries) != 1:
        raise ValueError("Expected exactly one primary")
    current = next((int(u) for u, fid in files.items() if fid == primaries[0]), None)
    extra = {fid: v["version"] for fid, v in active.items() if fid not in files.values()}
    if len(extra) > 1:
        raise ValueError(f"Review unbound active files: {extra}")
    # A new release can promote an existing alternative. Require the switch
    # on readback, not before publication.
    switching = update == primary and release.number == page + 1 and current is not None
    if current != primary and not switching and (primary_id or update not in (None, primary)):
        raise ValueError(f"Expected primary for Update {primary}, found file {primaries[0]}")
    n = release.number
    history = [v for versions in chains.values() for v in versions]
    if max(int(v["version"]) for v in history) != page:
        raise ValueError("Page version differs from highest file version")
    matches = [v for v in history if int(v["version"]) == n]
    notes = [c["entries"] for c in changes if c["version"] == str(n)]
    if notes and (len(notes) != 1 or
                  [line for item in notes[0] for line in entries(item)] != release.notes):
        raise ValueError(f"Conflicting changelog for V{n}")
    result = dict(local=n, page=page, primary_update=current, target_primary_update=primary,
                  unexpected_files=extra,
                  active={u: v["version"] for u, fid in files.items()
                          if (v := active.get(fid))})
    if update is not None and "supported_updates" in target:
        supported = target["supported_updates"]
        if update not in supported:
            raise ValueError(f"Update {update} is inactive")
        result["retire_updates"] = [int(u) for u in files if int(u) not in supported]
    if n < page or len(matches) > 1:
        raise ValueError(f"Stale or ambiguous release V{n} on page V{page}")
    fid = files.get(str(update))
    if matches:
        version = matches[0]
        actual = version["file"]["id"]
        # A retired branch may still own the highest global release number.
        retired = (version["category"] == "archived" and actual not in active and update is None)
        if not retired and (active.get(actual) != version or (update is not None and actual != fid)):
            raise ValueError(f"V{n} already exists outside the requested active branch")
        remote = archive(version)
        if (remote["size"] != release.size or version["size_in_bytes"] != release.size
                or remote["hashes"]["SHA256"].lower() != release.sha256):
            raise ValueError(f"Different ZIP already published as V{n}")
        result.update(action="verified" if notes else "add-changelog", file_id=actual,
                      category=version["category"],
                      primary_version_id=active[primaries[0]]["id"],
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
        if extra and not fid and files:
            raise ValueError(f"Review unbound active file before creating a new chain: {extra}")
        result.update(new_file(release, target, primary, update, fid))
        if fid:
            result.update(previous_version_id=active[fid]["id"], archive_existing_file=True)
    if result["action"] not in ("verified", "await-scan"):
        result["changelog"] = release.notes
    if update is None and extra and result["action"] == "verified":
        result["action"] = "review-files"
    return result


def transition(target, snapshot, primary, successor):
    page, chains, _ = snapshot
    files = target["files"]
    active = active_files(chains, files)
    new = active.get(files.get(str(successor)))
    if not new:
        raise ValueError(f"No active Update {successor} file")
    if primary == successor:
        others = [fid for fid in active if fid not in files.values()]
        if len(others) > 1:
            raise ValueError("Ambiguous retirement: multiple unbound active chains")
        old = active[others[0]] if others else None
        label = f"unbound file {others[0]}" if others else None
    else:
        old = active.get(files.get(str(primary)))
        label = f"Update {primary}"
    if sum(v["is_primary"] for v in active.values()) != 1:
        raise ValueError("Expected exactly one primary")
    steps = []
    if not new["is_primary"]:
        if not old or not old["is_primary"]:
            raise ValueError("Unexpected current primary")
        steps.append(f"Promote Update {successor} V{new['version']} (version ID {new['id']})")
    if old:
        steps.append(f"Archive {label} V{old['version']} (version ID {old['id']})")
    return dict(action="web" if steps else "complete", steps=steps, preserve_page_version=page)
