"""Match public gallery images to originals and verify existing bindings."""

from http.client import HTTPException
from io import BytesIO
import sys

from tools.voyage_tools.paths import REPO
from .gallery import check_gallery, slideshow_files
from .targets import publication_path


def samples(source):
    # Commands that do not compare images do not need Pillow.
    vendor = str(REPO / ".tools" / "nexus-python")
    if vendor not in sys.path:
        sys.path.append(vendor)
    try:
        from PIL import Image
    except ImportError as exc:
        raise ValueError("Install Pillow for image matching: python -m pip install "
                         "--target .tools/nexus-python Pillow") from exc
    try:
        with Image.open(source) as image:
            if image.width * image.height > 32_000_000 or getattr(image, "is_animated", False):
                raise ValueError("Automatic matching requires still images up to 32 megapixels")
            pixels = image.convert("RGB").load()
            values = bytes(value for y in range(48) for x in range(64)
                           for value in pixels[int((x + .5) * image.width / 64),
                                                int((y + .5) * image.height / 48)])
            return image.size, values
    except (Image.DecompressionBombError, OSError) as exc:
        raise ValueError(f"Cannot decode gallery image: {exc}") from exc


def public_samples(api, page, row):
    return samples(BytesIO(api.gallery_image(page["game_scoped_id"], row["url"])))


def content_difference(local, remote):
    size, pixels = local
    remote_size, other = remote
    if size != remote_size:
        return dict(local_size=size, remote_size=remote_size)
    # Nexus may transcode an original to WebP. Allow small RGB deviations.
    delta = sum(abs(a - b) for a, b in zip(pixels, other, strict=True)) / len(pixels)
    if delta > 5:
        return dict(mean_rgb_difference=round(delta, 4))
    return None


def verify_gallery(api, mod, target, page, root=REPO):
    result = check_gallery(mod, target, page, root)
    differences = result["differences"]
    folder = publication_path(root, mod).parent / "Slideshow"
    rows = {row["id"]: row for row in page["gallery_images"]}
    result["content_checked"] = 0
    for name, image_id in target.get("gallery", {}).get("images", {}).items():
        if name in differences.get("missing_local", ()) or image_id not in rows:
            continue
        try:
            local = samples(folder / name)
            remote = public_samples(api, page, rows[image_id])
        except (OSError, HTTPException, ValueError) as exc:
            raise ValueError(f"Cannot check {name} (Nexus image {image_id}): {exc}") from exc
        result["content_checked"] += 1
        if difference := content_difference(local, remote):
            differences.setdefault("content", {})[name] = dict(id=image_id, **difference)
            result["action"] = "review-gallery"
    return result


def match_gallery(api, mod, page, root):
    folder = publication_path(root, mod).parent / "Slideshow"
    files = slideshow_files(folder)
    rows = page["gallery_images"]
    if not rows and not files and page["primary_image"] is None:
        return {}
    if not rows or not files:
        raise ValueError("Need both the public gallery and local Slideshow originals")
    local = {p.name: samples(p) for p in files}
    images = {}
    for row in rows:
        remote = public_samples(api, page, row)
        # Keep all candidates within the compression tolerance. A close second
        # must not win or lose just because of file order or a previous match.
        candidates = [name for name, original in local.items()
                      if content_difference(original, remote) is None]
        if len(candidates) != 1 or candidates[0] in images:
            raise ValueError(f"Image {row['id']} needs a unique Slideshow match: {candidates}")
        images[candidates[0]] = row["id"]
    gallery = {"images": images}
    if extras := sorted(local.keys() - images.keys()):
        gallery["local_only"] = extras
    target = dict(page=int(page["game_scoped_id"]), gallery=gallery)
    result = check_gallery(mod, target, page, root)
    if result["differences"]:
        raise ValueError(f"Check Gallery cover and Slideshow: {result['differences']}")
    return gallery
