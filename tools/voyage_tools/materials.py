"""Export stock material samples and contact sheets."""

import json
from pathlib import Path
import struct

from tools.runtime.commands import run_tool

from .exporters import Export, exact_package
from .native import write
from .paths import REPO, ToolPaths


def _selection(materials, output):
    if isinstance(materials, str):
        materials = [materials]
    if not isinstance(materials, (list, tuple)) or not 1 <= len(materials) <= 128:
        raise ValueError("Expected 1..128 material packages")
    packages = [exact_package(item) for item in materials]
    if len({p.casefold() for p in packages}) != len(packages):
        raise ValueError("Duplicate material package")
    if output.suffix.lower() not in (".glb", ".png"):
        raise ValueError("Use .glb or .png")
    return packages


def _render(job, blender, script, marker, *args):
    folder = job.evidence / "render"
    log = run_tool(folder, blender, "--background", "--factory-startup", "--python-exit-code", "1",
                   "--python", REPO / "tools" / script, "--", *args, timeout=None)
    for line in reversed(log.stdout.splitlines()):
        if line.startswith(marker):
            return json.loads(line.removeprefix(marker))
    raise ValueError(f"Missing Blender completion report in {folder}")


def _samples(job, packages, blender):
    preview = blender is not None
    source = job.evidence / "samples.glb" if preview else job.output
    result = job.glb(source, materials=packages)
    if result.get("materialCount") != len(packages):
        raise ValueError(f"Material sample mismatch: {job.evidence}")
    if not preview:
        return result
    sheet = _render(job, blender, "glb/preview_material_glb.py", "MATERIAL_PREVIEW_OK ",
                    "--input", source, "--output", job.output)
    with job.output.open("rb") as stream:
        header = stream.read(24)
    cols, rows = sheet["columns"], sheet["rows"]
    if (not sheet["sourceUnchanged"] or not sheet["isolatedRenders"] or sheet["swatches"] != len(packages)
            or not 1 <= cols <= 6 or rows != (len(packages) + cols - 1) // cols
            or len(header) != 24 or not header.startswith(b"\x89PNG\r\n\x1a\n")
            or struct.unpack(">II", header[16:]) != (cols * sheet["tileWidth"], rows * sheet["tileHeight"])):
        raise ValueError(f"Material contact sheet mismatch: {job.evidence}")
    write(job.evidence / "render.json", sheet)
    return dict(result, previewPath=str(job.output), width=cols * sheet["tileWidth"],
                height=rows * sheet["tileHeight"], bytes=job.output.stat().st_size)


def export_materials(materials, output, material_mode, *, preview_bundle=None):
    """Export a sample GLB or a rendered contact sheet from the same scene."""
    output = Path(output)
    packages = _selection(materials, output)
    paths = ToolPaths.load()
    blender = None if output.suffix.lower() == ".glb" else paths.require("blender")
    if blender is not None and not blender.is_file():
        raise FileNotFoundError(f"Set paths.blender to the Blender executable in voyage.local.toml: {blender}")
    job = Export.start("material", output, material_mode, paths, preview_bundle=preview_bundle)
    result = _samples(job, packages, blender)
    write(job.evidence / "result.json", result)
    return result
