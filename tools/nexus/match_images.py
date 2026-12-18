"""Identify Slideshow originals from the public, possibly recompressed images."""

from io import BytesIO
import sys

from tools.voyage_tools.paths import REPO
from .gallery import check_gallery, slideshow_files
from .targets import publication_path


def samples(source):
    # The regular gallery check needs only IDs. Defer Pillow to registration.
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
        content = api.gallery_image(page["game_scoped_id"], row["url"])
        size, remote = samples(BytesIO(content))
        # Keep all candidates within the compression tolerance. A close second
        # must not win or lose just because of file order or a previous match.
        candidates = [name for name, (shape, pixels) in local.items()
                      if size == shape and sum(abs(a - b) for a, b in zip(pixels, remote))
                      <= 5 * len(remote)]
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
