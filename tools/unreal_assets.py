"""Work on disposable Unreal project assets through the editor."""
import argparse
import json
from pathlib import Path
import re
import sys
import uuid

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.UnrealEditorSupport import editor_support as support
from tools.UnrealEditorSupport.prepare import prepare, selected_engine
from tools.UnrealResources.request import below_tmp, prepare as prepare_resources
from tools.unreal_coordination import engine_slot

TOOLS = Path(__file__).resolve().parent


def _execute(engine, request, *, worker, prefix, phases, allowed=(), folder=None, plugins=()):
    output = Path(request['output'])
    project = Path(request['project'])
    content = project.parent / 'Content'
    before = support.tree(content)
    enabled = ','.join(('PythonScriptPlugin', 'EditorScriptingUtilities', *plugins))
    for phase in phases:
        support.run_commandlet(engine, project, output, phase,
                     ['-run=pythonscript', f'-script={TOOLS / worker / "editor.py"}', '-EnablePlugins=' + enabled],
                     **{prefix + '_REQUEST': str(output / 'request.json'), prefix + '_PHASE': phase})
        report = output / (phase + '.json')
        if support.read(report)['status'] != 'passed':
            raise RuntimeError(f'Unreal rejected {phase}, see {report}')
    after = support.tree(content)
    paths = set(allowed)
    if folder:
        paths.update(path for path in after if path.startswith(folder + '/'))
    for path in (before.keys() | after.keys()) - paths:
        if before.get(path) != after.get(path):
            raise ValueError(f'Unexpected change outside the requested assets: {content / path}')
    return report


def _setup(project, engine, output, plugin, name):
    from tools.voyage_tools.project import prepare_blueprints
    workspace = support.ROOT / 'Tmp/BlueprintText' / (name + '-' + uuid.uuid4().hex)
    support.write(output / 'project-support.json', prepare_blueprints(project, engine, workspace))
    result = prepare(project, engine=engine, output=output / name, source=TOOLS / plugin)
    support.write(output / (name + '.json'), result)
    return workspace


def resources(action, project, request, output, engine=None):
    with engine_slot('Unreal resources: ' + action):
        data = prepare_resources(action, project, request, output)
        output = Path(data['output'])
        output.mkdir(parents=True)
        support.write(output / 'request.json', data)
        importing = action == 'Import'
        report = _execute(selected_engine(engine), data, worker='UnrealResources', prefix='UNREAL_RESOURCE',
                          phases=('execute', 'reopen') if importing else ('execute',),
                          allowed=[item['asset'][6:] + '.uasset' for item in data['resources']] if importing else [])
        return dict(status='passed', action=action, reportPath=str(report), outputRoot=str(output))


def import_glb(project, source, destination, output, engine=None):
    from tools.BlueprintText.blueprint_workspace import Workspace, project_operation, lock
    from tools.UnrealGlbImport.glb_request import prepare as prepare_glb
    with engine_slot('Import Unreal GLB'):
        data = prepare_glb(project, source, destination, output)
        project, output, engine = Path(data['project']), Path(data['output']), selected_engine(engine)
        output.mkdir(parents=True)
        support.write(output / 'request.json', data)
        workspace = _setup(project, engine, output,
                           'UnrealGlbImport/EditorSupport/UnrealGlbImportSupport.uplugin', 'editor-support')
        report = _execute(engine, data, worker='UnrealGlbImport', prefix='UNREAL_GLB', phases=('import', 'reopen'),
                          folder=destination[6:], plugins=('Interchange', 'InterchangeEditor'))
        with lock(workspace.with_name(workspace.name + '.workspace.lock')), project_operation(project):
            result = Workspace(workspace, engine).export(project, [destination + '/BP_Model'], prepared=True)
            support.write(output / 'bpt-export.json', result)
        return dict(status='passed', blueprint=support.read(report)['blueprint'], reportPath=str(report),
                    blueprintWorkspace=str(workspace / 'workspace.json'), outputRoot=str(output))


def read_data_asset(project, package, expected_class, output, engine=None):
    project, output = below_tmp(project), below_tmp(output)
    support.require(project.is_file() and project.suffix == '.uproject', 'Expected a disposable .uproject')
    support.require(re.fullmatch(r'/Game/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+', package), 'Invalid package')
    support.require(re.fullmatch(r'/Script/[A-Za-z0-9_]+\.[A-Za-z0-9_]+', expected_class), 'Invalid class')
    with engine_slot('Read native DataAsset'):
        engine = selected_engine(engine)
        output.mkdir(parents=True)
        _setup(project, engine, output, 'AssetPackaging/DataAssetReader/DataAssetReader.uplugin', 'reader-support')
        report = output / 'native.json'
        support.run_commandlet(engine, project, output, 'reader', ['-run=ReadVoyageDataAsset', '-Package=' + package,
                                                       '-ExpectedClass=' + expected_class, f'-Output={report}'])
        support.read(report)
        return dict(status='passed', readbackPath=str(report))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    for name, function, options in (
        ('resources', resources, ('action', 'request')),
        ('import-glb', import_glb, ('source', 'destination')),
        ('read-data-asset', read_data_asset, ('package', 'expected-class')),
    ):
        command = commands.add_parser(name)
        command.set_defaults(function=function)
        command.add_argument('--engine', type=Path)
        for option in ('project', 'output', *options):
            choices = ('Inspect', 'Export', 'Import') if option == 'action' else None
            command.add_argument('--' + option, required=True, choices=choices)
    args = vars(parser.parse_args())
    operation = args.pop('function')
    print(json.dumps(operation(**args)))


if __name__ == '__main__':
    main()
