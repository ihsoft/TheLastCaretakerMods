"""Export stock material samples, contact sheets and exchange archives."""

import json
from pathlib import Path
import re
import shutil
import struct

from .build import _check_path, _check_tree
from .exporters import Export, exact_package
from .native import run_tool, write
from .paths import REPO, ToolPaths

PROFILES = ("Full", "AnalysisCompact", "Reconstructable")
PACK = ".materialpack.zip"
BUNDLE = ".materialbundle.zip"


def _selection(materials, output, profile):
    if isinstance(materials, str):
        materials = [materials]
    if not isinstance(materials, (list, tuple)) or not 1 <= len(materials) <= 128:
        raise ValueError("Expected 1..128 material packages")
    packages = [exact_package(item) for item in materials]
    if len({p.casefold() for p in packages}) != len(packages):
        raise ValueError("Duplicate material package")
    names = [p.rsplit("/", 1)[1] for p in packages]
    if output.name.endswith(PACK):
        if len(names) != 1 or output.name != names[0] + PACK:
            raise ValueError("Use <MaterialName>.materialpack.zip for one exact material")
        if profile is not None and profile not in PROFILES:
            raise ValueError(f"Select a pack profile from {PROFILES}")
    elif profile is not None:
        raise ValueError("Only a .materialpack.zip accepts a profile")
    elif output.name.endswith(BUNDLE):
        name = output.name.removesuffix(BUNDLE)
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name) or name in (".", ".."):
            raise ValueError("Use a simple bundle name containing letters, digits, dot, underscore or hyphen")
        if len({n.casefold() for n in names}) != len(names):
            raise ValueError("Bundle materials must have distinct short names")
    elif output.suffix.lower() not in (".glb", ".png"):
        raise ValueError("Use .glb, .png, .materialpack.zip or .materialbundle.zip")
    return packages


def _render(job, blender, script, marker, *args):
    folder = job.evidence / "render"
    log = run_tool(folder, blender, "--background", "--factory-startup", "--python-exit-code", "1",
                   "--python", REPO / "tools" / script, "--", *args, timeout=None)
    for line in reversed(log.splitlines()):
        if line.startswith(marker):
            return json.loads(line.removeprefix(marker))
    raise ValueError(f"Missing Blender completion report in {folder}")


def _samples(job, packages, blender):
    preview = blender is not None
    source = job.evidence / "samples.glb" if preview else job.output
    options = dict(sourceArtifactPolicy="metadata-only") if preview else {}
    result = job.glb(source, operation="MaterialGlb", materials=packages, **options)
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
    write(job.evidence / "preview.json", sheet)
    return dict(result, previewPath=str(job.output), width=cols * sheet["tileWidth"],
                height=rows * sheet["tileHeight"], bytes=job.output.stat().st_size)


def _archive(job, packages, blender, profile):
    bundle = job.output.name.endswith(BUNDLE)
    profile = "AnalysisCompact" if bundle else profile or "Full"
    source = "Reconstructable" if profile == "Reconstructable" else "MetadataOnly"
    settings = dict(profile=profile, sourceTexturePolicy=source)
    work = job.evidence / "work"
    previews, packs, partial = [], [], []
    for index, package in enumerate(packages):
        folder = job.evidence / str(index)
        folder.mkdir()
        stage = work / str(index)
        result = job.extract(folder, stage, operation="MaterialPackStage", materials=[package], **settings)
        glb = stage / "_preview-source.glb"
        expected = dict(material=package, materialMode=job.mode, stagePath=str(stage), previewSourceGlb=str(glb),
                        **settings)
        if (not glb.is_file() or any(result.get(k) != v for k, v in expected.items())
                or result.get("status") not in ("staged", "partial-textures")):
            raise ValueError(f"Material stage mismatch: {folder}")
        if result["status"] == "partial-textures":
            partial.append(package)
        previews.append(dict(input=str(glb), output=str(stage / "preview.webp")))
        packs.append(work / (package.rsplit("/", 1)[1] + PACK) if bundle else job.output)

    jobs = work / "previews.json"
    write(jobs, previews)
    render = _render(job, blender, "materialpack/render_material_pack_preview.py", "MATERIAL_PACK_PREVIEW_OK ",
                     "--jobs", jobs)
    if render["previews"] != len(packs):
        raise ValueError(f"Incomplete previews: {job.evidence}")
    for index, path in enumerate(packs):
        job.invoke(job.evidence / str(index) / "pack", "--finalize-material-pack", work / str(index), path)

    if bundle:
        # The bundle assembler also verifies each compact pack before deduplication.
        request = work / "bundle.json"
        name = job.output.name.removesuffix(BUNDLE)
        write(request, dict(bundleName=name, outputPath=str(job.output), materialPacks=list(map(str, packs))))
        job.invoke(job.evidence / "bundle", "--finalize-material-bundle", request)
        verified = job.invoke(job.evidence / "verify", "--verify-material-bundle", job.output)
        expected = dict(bundleName=name, materials=len(packages), materialBundle=str(job.output))
    else:
        verified = job.invoke(job.evidence / "verify", "--verify-material-pack", job.output)
        expected = dict(material=packages[0], materialMode=job.mode, materialPack=str(job.output), **settings)
    expected.update(status="verified", bytes=job.output.stat().st_size)
    if any(verified.get(k) != v for k, v in expected.items()):
        raise ValueError(f"Material archive mismatch: {job.evidence}")
    _check_path(REPO, work)
    _check_tree(work)
    shutil.rmtree(work)
    return dict(verified, materialMode=job.mode, partialTextures=partial, blenderVersion=render["blenderVersion"],
                status="partial-textures" if partial else "exported")


def export_materials(materials, output, material_mode, *, profile=None):
    """Select GLB, PNG, pack or bundle by destination. Only packs have a configurable profile."""
    output = Path(output)
    packages = _selection(materials, output, profile)
    paths = ToolPaths.load()
    blender = None if output.suffix.lower() == ".glb" else paths.require("blender")
    if blender is not None and not blender.is_file():
        raise FileNotFoundError(f"Set paths.blender to the Blender executable in voyage.local.toml: {blender}")
    job = Export.start("material", output, material_mode, paths)
    if output.name.endswith((PACK, BUNDLE)):
        result = _archive(job, packages, blender, profile)
    else:
        result = _samples(job, packages, blender)
    result.update(steamBuildId=job.game.steam_build_id, evidence=str(job.evidence))
    write(job.evidence / "result.json", result)
    return result
