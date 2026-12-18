"""Prepare the offline glTF browser and its optional Python image dependencies."""
import base64
import hashlib
import io
from pathlib import Path
import sys
import tarfile
from urllib.request import urlopen

from tools.python_packages import local_packages

THREE = "0.169.0"
# dist.integrity from the npm registry for the exact package below.
INTEGRITY = "sha512-Ed906MA3dR4TS5riErd4QBsRGPcx+HBDX2O5yYE5GqJeFQTPU+M56Va/f/Oph9X7uZo3W3o4l2ZhBZ6f6qUv0w=="
BUNDLE = "viewer-" + local_packages().name
MODULES = {"three": "build/three.module.min.js",
           "controls": "examples/jsm/controls/OrbitControls.js",
           "environment": "examples/jsm/environments/RoomEnvironment.js",
           "geometry-utils": "examples/jsm/utils/BufferGeometryUtils.js",
           "gltf": "examples/jsm/loaders/GLTFLoader.js"}


def _unpack(data, folder):
    if "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode() != INTEGRITY:
        raise ValueError(f"Invalid npm package integrity for three@{THREE}")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as package:
        for name, source in MODULES.items():
            code = package.extractfile("package/" + source).read()
            # Modules use import maps in a single file. A data URL has no relative base.
            if name == "gltf":
                code = code.replace(b"'../utils/BufferGeometryUtils.js'", b"'geometry-utils'")
            (folder / (name + ".js")).write_bytes(code)
        (folder / "LICENSE").write_bytes(package.extractfile("package/LICENSE").read())
        (folder / "version").write_text(THREE, encoding="ascii")


def prepare(work, stage, run):
    folder = stage / BUNDLE
    folder.mkdir()
    with urlopen(f"https://registry.npmjs.org/three/-/three-{THREE}.tgz", timeout=60) as response:
        _unpack(response.read(), folder)
    run(work, sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:",
        "--target", folder / "python", "numpy==2.3.5", "Pillow==12.2.0")


def validate(root: Path) -> Path:
    folder = root / BUNDLE
    files = ["LICENSE", "python/PIL/Image.py", "python/numpy/__init__.py", *(n + ".js" for n in MODULES)]
    if (not all((folder / f).is_file() for f in files) or not (folder / "version").is_file()
            or (folder / "version").read_text(encoding="ascii") != THREE):
        raise FileNotFoundError("Missing or incompatible model viewer. Run python -m tools.voyage_tools.prepare viewer")
    return folder
