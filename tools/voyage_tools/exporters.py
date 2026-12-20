"""Shared stock provenance and in-process GLB export for models and materials."""

from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
from uuid import uuid4

from tools.unreal_coordination import engine_slot
from .archive import Layout
from .build import BuildRun, _check_path
from .container import pack
from .game import Game
from .mapping_capture import ENGINE, fingerprint, resolve
from .native import write
from .paths import REPO, ToolPaths
from .project import cook_metadata, copy_project
from .project_mod import cook_selection

MODES = ("PbrApproximation", "BakeReconstructed")
MODEL_MODES = (*MODES, "ConversionPreview")


def exact_package(name):
    if (not isinstance(name, str) or not re.fullmatch(r"/[A-Za-z0-9_]+(?:/[A-Za-z0-9_ -]+)+", name)
            or any(not part.strip() or part != part.strip() for part in name.split("/")[1:])):
        raise ValueError(f"Expected an exact virtual package without extension: {name!r}")
    return name


@dataclass(frozen=True)
class Export:
    bundle: Path
    output: Path
    evidence: Path
    game: Game
    mode: str
    mapping: dict

    @classmethod
    def start(cls, tool, output, mode, paths, game_root=None, *, preview_bundle=None):
        if mode not in (MODEL_MODES if tool == "model" else MODES):
            raise ValueError(f"Select a material mode from {MODES}")
        output = Path(os.path.abspath(output))
        if not {REPO / "Tmp", REPO / "artifacts"}.intersection(output.parents):
            raise ValueError("Use a fresh output below Tmp or authorized artifacts")
        evidence = output.with_name(output.name + ".evidence")
        for path in (output, evidence):
            _check_path(REPO, path)
            if path.exists():
                raise FileExistsError(f"Output or evidence already exists: {path}")
        from .assets import cue_bundle
        folder = cue_bundle(Path(preview_bundle).resolve(strict=True)) if preview_bundle else cue_bundle()
        if not (folder / "CUE4Parse-Conversion.dll").is_file():
            raise FileNotFoundError("Run python -m tools.voyage_tools.prepare cue4parse --rebuild")
        game = Game.open(paths, game_root=game_root)
        mapping = resolve(game)
        if mapping["engineVersion"] != ENGINE:
            raise ValueError("Unsupported game mapping")
        evidence.mkdir(parents=True)
        write(evidence / "fingerprint.json", fingerprint(game))
        shutil.copyfile(folder / "publish-manifest.json", evidence / "tool-manifest.json")
        return cls(folder, output, evidence, game, mode, mapping)

    def glb(self, output, **selection):
        from .conversion_preview import export_preview

        write(self.evidence / "request.json", dict(**selection, output=str(output), materialMode=self.mode,
              fingerprintPath=str(self.evidence / "fingerprint.json"), mappingPath=self.mapping["mappingsPath"],
              mappingManifestPath=self.mapping["manifestPath"]))
        return export_preview(self, output, **selection)


def _project_container(project, packages, engine, game, evidence):
    project = Path(os.path.abspath(project))
    mod = project.parent.parent
    if mod.parent != REPO / 'mods' or project != mod / 'Project/Voyage.uproject':
        raise ValueError('Select mods/<Mod>/Project/Voyage.uproject')
    workspace = REPO / 'Tmp/BlueprintText' / ('model-' + uuid4().hex)
    with engine_slot('Prepare project model for GLB export'), BuildRun.create(mod) as run:
        copy = copy_project(mod, run.scratch / 'Project', game=game)
        cook_selection(run, copy, engine, packages, workspace)
        report, container = pack(run, game, packages, layout=Layout('VoyageModelPreview'), engine=engine,
                                 metadata=cook_metadata(copy))
        shutil.copyfile(run.scratch / 'cook.log', evidence / 'cook.log')
        write(evidence / 'project-container.json', report)
        return container


def export_model(asset, output, material_mode, *, geometry_mode="Ordinary", project=None,
                 additional_package=(), mod_container=None, engine=None, game_root=None, preview_bundle=None):
    """Export an exact stock, container or maintained project model."""
    exact_package(asset)
    if (project and mod_container) or (not project and additional_package):
        raise ValueError("Select a project with optional additional packages or an existing container")
    if geometry_mode not in ("Ordinary", "Nanite") or Path(output).suffix.lower() != ".glb":
        raise ValueError("Expected Ordinary or Nanite geometry and a .glb output")
    paths = ToolPaths.load()
    job = Export.start("model", output, material_mode, paths, game_root, preview_bundle=preview_bundle)
    if project:
        mod_container = _project_container(project, [asset, *additional_package],
                                           paths.require("engine_root", override=engine), job.game, job.evidence)
    result = job.glb(job.output, asset=asset, geometryMode=geometry_mode,
                     modContainerPath=str(Path(mod_container).resolve(strict=True)) if mod_container else None)
    if result.get("geometryMode") != geometry_mode:
        raise ValueError(f"Unexpected geometry mode: {job.evidence}")
    write(job.evidence / "result.json", result)
    return result
