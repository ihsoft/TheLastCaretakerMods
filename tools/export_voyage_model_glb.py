"""Export one stock, cooked or maintained project model using the published GLB exporter."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from uuid import uuid4

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.unreal_coordination import engine_slot
from tools.voyage_tools.archive import Layout
from tools.voyage_tools.build import BuildRun, _check_path
from tools.voyage_tools.container import pack
from tools.voyage_tools.game import Game
from tools.voyage_tools.mapping_capture import fingerprint, resolve
from tools.voyage_tools.native import read, write
from tools.voyage_tools.paths import REPO, ToolPaths
from tools.voyage_tools.project import copy_project
from tools.voyage_tools.project_mod import cook_selection


def project_container(project, packages, engine, game, evidence):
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


def export_model(asset, output, material_mode, *, geometry_mode='Ordinary', project=None,
                 additional_package=(), mod_container=None, engine=None, game_root=None):
    if not re.fullmatch(r'/[A-Za-z0-9_]+/[A-Za-z0-9_ /-]+', asset) or asset != asset.strip():
        raise ValueError('Expected one exact virtual package without extension')
    if (project and mod_container) or (not project and additional_package):
        raise ValueError('Select a project with optional additional packages or an existing container')
    if material_mode not in ('PbrApproximation', 'BakeReconstructed') or geometry_mode not in ('Ordinary', 'Nanite'):
        raise ValueError('Unsupported material or geometry mode')
    output = Path(os.path.abspath(output))
    evidence = output.with_suffix('.glb.evidence')
    if output.suffix.lower() != '.glb' or not {REPO/'Tmp', REPO/'artifacts'}.intersection(output.parents):
        raise ValueError('Use a fresh .glb below Tmp or authorized artifacts')
    _check_path(REPO, output)
    _check_path(REPO, evidence)
    if output.exists() or evidence.exists():
        raise FileExistsError(f'Output or evidence already exists: {output}')
    bundle = REPO / '.tools/bin/VoyageModelExporter'
    manifest = bundle / 'publish-manifest.json'
    if not manifest.is_file():
        raise FileNotFoundError('Publish the VoyageModelExporter bundle before exporting a model')
    meta = read(manifest)
    if meta['kind'] != 'VoyageModelExporter' or any(not (bundle / f['path']).is_file() for f in meta['files']):
        raise ValueError(f'Incomplete or incompatible model exporter: {bundle}')
    executable = bundle / ('VoyageModelExporter.exe' if os.name == 'nt' else 'VoyageModelExporter')
    if not executable.is_file():
        raise FileNotFoundError(f'No published model exporter for this platform: {executable}')
    paths = ToolPaths.load()
    game = Game.open(paths, game_root=game_root)
    mapping = resolve(game)
    if mapping['engineVersion'] != '5.8' or mapping['steamBuildId'] != game.steam_build_id:
        raise ValueError('Unsupported game mapping')
    evidence.mkdir(parents=True)
    write(evidence / 'fingerprint.json', fingerprint(game))
    shutil.copyfile(manifest, evidence / 'tool-manifest.json')
    if project:
        mod_container = project_container(project, [asset, *additional_package],
                                          paths.require('engine_root', override=engine), game, evidence)
    request = evidence / 'request.json'
    write(request, dict(asset=asset, output=str(output), materialMode=material_mode, geometryMode=geometry_mode,
                        modContainerPath=str(Path(mod_container).resolve(strict=True)) if mod_container else None,
                        fingerprintPath=str(evidence / 'fingerprint.json'), mappingPath=mapping['mappingsPath'],
                        mappingManifestPath=mapping['manifestPath']))
    process = subprocess.run([executable, request], capture_output=True)
    log = evidence / 'export.log'
    log.write_bytes(process.stdout + b'\n' + process.stderr)
    if process.returncode or not process.stdout.strip():
        raise RuntimeError(f'Model export failed ({process.returncode}), see {log}')
    result = json.loads(process.stdout.rstrip().splitlines()[-1])
    if (result['glbPath'] != str(output) or result['geometryMode'] != geometry_mode
            or not output.is_file() or not output.stat().st_size):
        raise ValueError(f'Export result/readback mismatch: {log}')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--asset', required=True)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--material-mode', required=True, choices=['PbrApproximation', 'BakeReconstructed'])
    parser.add_argument('--geometry-mode', default='Ordinary', choices=['Ordinary', 'Nanite'])
    parser.add_argument('--game-root', type=Path)
    parser.add_argument('--engine', type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--project', type=Path)
    source.add_argument('--mod-container', type=Path)
    parser.add_argument('--additional-package', action='append', default=[])
    print(json.dumps(export_model(**vars(parser.parse_args()))))


if __name__ == '__main__':
    main()
