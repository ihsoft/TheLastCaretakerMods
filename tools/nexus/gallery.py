"""Compare the local Slideshow inventory with the ordered public Nexus gallery."""

from pathlib import Path
import re

from tools.voyage_tools.paths import REPO
from .targets import publication_path


COVERS = {"Cover.png", "Cover.jpg"}
EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


def bindings(target):
    gallery = target.get("gallery", {})
    if not isinstance(gallery, dict) or gallery.keys() - {"images", "local_only"}:
        raise ValueError("Expected gallery.images and optional gallery.local_only")
    images = gallery.get("images", {})
    extras = gallery.get("local_only", [])
    if not isinstance(images, dict) or not isinstance(extras, list):
        raise ValueError("Expected an image table and a list of local filenames")
    names = [*images, *extras]
    if any(not isinstance(name, str) or "/" in name or "\\" in name
           or Path(name).suffix.lower() not in EXTENSIONS for name in names):
        raise ValueError("Use bare Slideshow image filenames")
    if len({name.casefold() for name in names}) != len(names):
        raise ValueError("Duplicate or overlapping Slideshow filenames")
    if (any(not isinstance(i, str) or not re.fullmatch(r"[1-9][0-9]*", i) for i in images.values())
            or len(set(images.values())) != len(images)):
        raise ValueError("Expected unique positive Nexus image IDs as strings")
    if COVERS.intersection(extras) or (images and len(COVERS.intersection(images)) != 1):
        raise ValueError("Bind exactly one Cover.png or Cover.jpg in gallery.images")
    return images, extras


def slideshow_files(folder):
    if not folder.exists():
        return []
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONS)


def check_gallery(mod, target, page, root=REPO, *, draft=False):
    status = "not_published" if draft else "published"
    if str(page["game_scoped_id"]) != str(target["page"]) or page["status"] != status:
        raise ValueError("Unexpected Nexus gallery page or publication status")
    images, extras = bindings(target)
    folder = publication_path(root, mod).parent / "Slideshow"
    local = {p.name for p in slideshow_files(folder)}
    expected = list(images.values())
    cover = next((images[name] for name in images if name in COVERS), None)
    rows = page["gallery_images"]
    actual = [row["id"] for row in rows]
    if len(set(actual)) != len(actual):
        raise ValueError("Duplicate Nexus gallery image IDs")
    # primary_image has no ID. Match its full-size URL against this page's gallery.
    primary = page["primary_image"]
    matches = [row["id"] for row in rows if primary and row["url"] == primary["url"]]
    actual_cover = matches[0] if len(matches) == 1 else None
    differences = {}
    known = set(images).union(extras)
    if known - local:
        differences["missing_local"] = sorted(known - local)
    if local - known:
        differences["unbound_local"] = sorted(local - known)
    if set(expected) - set(actual):
        differences["missing_remote"] = {name: i for name, i in images.items() if i not in actual}
    if set(actual) - set(expected):
        differences["unbound_remote"] = [i for i in actual if i not in expected]
    if [i for i in expected if i in actual] != [i for i in actual if i in expected]:
        differences["expected_order"] = expected
    if actual_cover != cover or (primary and len(matches) != 1):
        differences["cover"] = dict(expected=cover, actual=actual_cover)
    return dict(action="review-gallery" if differences else "verified", page=target["page"],
                image_ids=actual, cover_id=actual_cover, local_only=extras, differences=differences)
