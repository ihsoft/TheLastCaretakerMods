"""Shared stock provenance and native GLB export for models and materials."""

from dataclasses import dataclass
import json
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
from .native import published_exporter, run_tool, write
from .paths import REPO, ToolPaths
from .project import copy_project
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
    executable: Path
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
        if mode == "ConversionPreview":
            from .assets import cue_bundle
            folder = cue_bundle(Path(preview_bundle).resolve(strict=True)) if preview_bundle else cue_bundle()
            executable = folder / "CUE4Parse-Conversion.dll"
            if not executable.is_file():
                raise FileNotFoundError("Build the preview fork with prepare cue4parse --sources .tools "
                                        "--output Tmp/PreviewTools and pass --preview-bundle Tmp/PreviewTools/CUE4Parse")
        else:
            if preview_bundle is not None:
                raise ValueError("--preview-bundle requires ConversionPreview")
            executable = published_exporter(tool)
        game = Game.open(paths, game_root=game_root)
        mapping = resolve(game)
        if mapping["engineVersion"] != ENGINE:
            raise ValueError("Unsupported game mapping")
        evidence.mkdir(parents=True)
        write(evidence / "fingerprint.json", fingerprint(game))
        shutil.copyfile(executable.parent / "publish-manifest.json", evidence / "tool-manifest.json")
        return cls(executable, output, evidence, game, mode, mapping)

    def invoke(self, log, *args):
        text = run_tool(log, self.executable, *args, timeout=None)
        try:
            result = json.loads(text.rstrip().splitlines()[-1])
        except (IndexError, ValueError) as error:
            raise ValueError(f"Missing exporter result in {log}") from error
        if not isinstance(result, dict):
            raise ValueError(f"Expected an exporter result object in {log}")
        return result

    def extract(self, folder, output, **selection):
        request = folder / "request.json"
        write(request, dict(**selection, output=str(output), materialMode=self.mode,
                            fingerprintPath=str(self.evidence / "fingerprint.json"),
                            mappingPath=self.mapping["mappingsPath"], mappingManifestPath=self.mapping["manifestPath"]))
        if self.mode == "ConversionPreview":
            from .conversion_preview import export_preview
            return export_preview(self, **selection)
        return self.invoke(folder / "export", request)

    def glb(self, output, **selection):
        result = self.extract(self.evidence, output, **selection)
        if (result.get("glbPath") != str(output) or not output.is_file() or not output.stat().st_size
                or result.get("bytes") != output.stat().st_size or result.get("materialMode") != self.mode):
            raise ValueError(f"GLB readback mismatch: {self.evidence}")
        return result


def _project_container(project, packages, engine, game, evidence):
    project = Path(os.path.abspath(project))
    mod = project.parent.parent
    if mod.parent != REPO / 'mods' or project != mod / 'Project/Voyage.uproject':
        raise ValueError('Select mods/<Mod>/Project/Voyage.uproject')
    workspace = REPO / 'Tmp/BlueprintText' / ('model-' + uuid4().hex)
    with engine_slot('Prepare project model for GLB export'), BuildRun.create(mod) as run:
        copy = copy_project(mod, run.scratch / 'Project', game=game)
        cook_selection(run, copy, engine, packages, workspace)
        report, container = pack(run, game, packages, layout=Layout('VoyageModelPreview'))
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
    return result
