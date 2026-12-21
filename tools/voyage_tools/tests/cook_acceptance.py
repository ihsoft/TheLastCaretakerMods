"""Check fresh-copy cook, cooked call semantics and failure before staging in Unreal."""
import argparse
import json
from pathlib import Path
import shutil
import sys
from uuid import uuid4

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tools.BlueprintText.blueprint_workspace import OWNER, Workspace
from tools.BlueprintText.tests.check_cooked_blueprints import check_probe, read_fixture
from tools.UnrealEditorSupport.prepare import selected_engine
from tools.coordination.unreal import engine_slot
from tools.voyage_tools.build import BuildRun
from tools.UnrealEditorSupport.editor_support import write
from tools.voyage_tools.project import copy_project, prepare_blueprints
from tools.voyage_tools.project_mod import cook_selection


def run(output, engine=None):
    output = Path(output).resolve()
    if OWNER not in output.parents or output.exists():
        raise ValueError('Use a fresh directory under Tmp/BlueprintText')
    engine = selected_engine(engine)
    with engine_slot('Fresh-copy Voyage project cook'):
        output.mkdir(parents=True)
        seed = output / 'Seed/Voyage.uproject'
        write(seed, dict(FileVersion=3, EngineAssociation='5.8'))
        prepare_blueprints(seed, engine, output / 'authoring')
        work = Workspace(output / 'fixture', engine)
        work.project = seed
        for mode in ('ArgumentFixture', 'ArgumentCheck'):
            work.engine_run(mode, mode, Expected=7)
        repo = output / 'Repository'
        mod = repo / 'mods/Example'
        source = mod / 'Project'
        source.mkdir(parents=True)
        (mod / 'version.txt').write_text('0')
        shutil.copyfile(seed, source / seed.name)
        shutil.copytree(seed.parent / 'Content', source / 'Content')
        packages = ['/Game/BPTArgumentCaller', '/Game/BPTArgumentCallee']
        for missing in (False, True):
            label = 'missing' if missing else 'valid'
            with BuildRun.create(mod, repo=repo, output_root=repo / 'Tmp/Example' / label) as build:
                project = copy_project(mod, build.scratch / 'Project')
                if (project.parent / 'Plugins').exists():
                    raise AssertionError('Fresh checkout contains installed plugins')
                if missing:
                    write(project.parent / 'EditorSupport.json',
                          dict(schema=1, plugins=[dict(source='EditorSupport/MissingCompiler.uplugin')]))
                try:
                    cook_selection(build, project, engine, packages, output / (label + '-workspace'))
                except (OSError, RuntimeError, ValueError) as error:
                    if not missing or 'MissingCompiler' not in str(error):
                        raise
                    if any(build.stage.iterdir()) or (build.scratch / 'cook.log').exists():
                        raise AssertionError('Missing dependency reached cook or staging') from error
                    (output / 'missing-provider.txt').write_text(str(error), encoding='utf-8')
                else:
                    if missing:
                        raise AssertionError('Missing editor provider accepted')
                    header = build.stage / 'Voyage/Content/BPTArgumentCaller.uasset'
                    check_probe(read_fixture(header, output / 'cooked-caller.json'))
                    shutil.copyfile(build.scratch / 'cook.log', output / 'cook.log')
                    shutil.copyfile(build.root / 'prepare.json', output / 'cook-prepare.json')
        result = dict(status='passed', freshCopyCook=True, compiledCallPreserved=True,
                      declarationDefaultPreserved=True, missingProviderRejected=True, evidence=str(output))
        write(output / 'result.json', result)
        return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OWNER / ('cook-' + uuid4().hex[:10]))
    parser.add_argument('--engine', type=Path)
    print(json.dumps(run(**vars(parser.parse_args()))))
