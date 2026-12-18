"""Create an offline, interactive preview of a rigid GLB with its PBR materials."""
import base64
import gzip
import html
import io
import json
import os
from pathlib import Path
import sys
import warnings

from tools.glb.glb_binary import encode_glb
from . import viewer_assets
from .build import _check_path
from .native import BIN
from .paths import REPO


def _preview_image(raw):
    from PIL import Image

    # Wide reconstructed atlases can exceed the GPU limit. Preserve tile proportions
    # and the original KHR_texture_transform while reducing the preview resolution.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", Image.DecompressionBombWarning)
        image = Image.open(io.BytesIO(raw), formats=("PNG", "JPEG"))
    with image:
        if image.width * image.height > 128 * 1024**2:
            raise ValueError("Texture exceeds the preview limit of 128 megapixels")
        scale = min(1, 8192 / max(image.size), 1024 / min(image.size))
        if scale == 1:
            return raw, False
        size = tuple(max(1, round(c * scale)) for c in image.size)
        buffer = io.BytesIO()
        image.resize(size, Image.Resampling.LANCZOS, reducing_gap=2).save(
            buffer, format=image.format, **({"compress_level": 2} if image.format == "PNG" else {"quality": 93}))
        return buffer.getvalue(), True


def _omit_extras(value):
    if isinstance(value, dict):
        value.pop("extras", None)
        for item in value.values():
            _omit_extras(item)
    elif isinstance(value, list):
        for item in value:
            _omit_extras(item)


def _compact(doc, data):
    """Repack only referenced data, copying geometry and material bindings unchanged."""
    if doc.get("animations") or any("sparse" in a for a in doc["accessors"]):
        raise ValueError("Only rigid models with dense accessors are supported")
    unsupported = set(doc.get("extensionsUsed", [])) - {
        "KHR_texture_transform", "KHR_materials_unlit", "KHR_materials_emissive_strength",
        "KHR_materials_specular", "KHR_materials_ior", "KHR_materials_clearcoat"}
    if unsupported:
        raise ValueError(f"Unsupported preview extensions: {sorted(unsupported)}")
    _omit_extras(doc)
    views, binary = [], bytearray()

    def copy_view(index, image=False):
        view = doc["bufferViews"][index]
        start = view.get("byteOffset", 0)
        raw = memoryview(data)[start:start + view["byteLength"]]
        reduced = False
        if image:
            raw, reduced = _preview_image(raw)
        binary.extend(b"\0" * (-len(binary) % 4))
        views.append(dict(view, byteOffset=len(binary), byteLength=len(raw)))
        binary.extend(raw)
        return len(views) - 1, reduced

    # A Nanite export may retain the fallback LOD's unused accessors.
    accessors, remap = [], {}

    def retain(index):
        if index not in remap:
            remap[index] = len(accessors)
            accessors.append(doc["accessors"][index])
        return remap[index]

    for mesh in doc["meshes"]:
        for primitive in mesh["primitives"]:
            primitive["attributes"] = {k: retain(v) for k, v in primitive["attributes"].items()}
            if "indices" in primitive:
                primitive["indices"] = retain(primitive["indices"])
    doc["accessors"] = accessors
    geometry = {}
    for accessor in accessors:
        old = accessor["bufferView"]
        if old not in geometry:
            geometry[old], _ = copy_view(old)
        accessor["bufferView"] = geometry[old]

    # The exporter also embeds source textures for diagnostics. Keep only those
    # used by glTF texture objects, including shared normal and ORM maps.
    images, mapping, resized = [], {}, 0
    for texture in doc.get("textures", []):
        old = texture["source"]
        if old not in mapping:
            item = doc["images"][old]
            view, reduced = copy_view(item["bufferView"], image=True)
            resized += reduced
            mapping[old] = len(images)
            images.append(dict(item, bufferView=view))
        texture["source"] = mapping[old]
    if images:
        doc["images"] = images
    else:
        doc.pop("images", None)
    doc["bufferViews"] = views
    doc["buffers"] = [dict(byteLength=len(binary))]
    return encode_glb(doc, binary), len(images), resized


def _page(bundle, title, model):
    imports = {}
    for name in viewer_assets.MODULES:
        code = (bundle / (name + ".js")).read_bytes()
        imports[name] = "data:text/javascript;base64," + base64.b64encode(code).decode()
    page = Path(__file__).with_name("model_viewer.html").read_text(encoding="utf-8")
    page = page.replace("__LICENSE__", (bundle / "LICENSE").read_text(encoding="utf-8"))
    page = page.replace("__IMPORTS__", json.dumps(dict(imports=imports)))
    page = page.replace("__MODEL__", base64.b64encode(gzip.compress(model, compresslevel=2)).decode())
    return page.replace("__TITLE__", html.escape(title))


def preview_model(glb, output, *, title=None):
    """Render an existing GLB as one local HTML. No project or game is required."""
    source, output = Path(glb), Path(os.path.abspath(output))
    if source.suffix.lower() != ".glb" or output.suffix.lower() != ".html" or REPO / "Tmp" not in output.parents:
        raise ValueError("Select a GLB and a fresh HTML destination under Tmp/")
    _check_path(REPO, output)
    if output.exists():
        raise FileExistsError(output)
    bundle = viewer_assets.validate(BIN)
    packages = str(bundle / "python")
    if packages not in sys.path:
        sys.path.append(packages)
    from tools.glb.inspect_glb import inspect_data, read_glb
    doc, data = read_glb(source)
    counts = inspect_data(source, doc, data)["counts"]
    model, images, resized = _compact(doc, data)
    page = _page(bundle, title or source.stem, model)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(page)
    return dict(previewUrl=output.as_uri(), triangles=counts["instantiatedTriangles"],
                materials=counts["materials"], images=images, resizedImages=resized, bytes=output.stat().st_size)
