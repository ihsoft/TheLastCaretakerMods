"""Engine regression: component families preserve their own defaults and graphs."""
import argparse
import shutil
from pathlib import Path

from blueprint_workspace import current_host, HERE, OWNER, Workspace, inside, project_operation, read, target, write


def run(output, engine):
    if not __debug__:
        raise RuntimeError("Run acceptance checks without -O or PYTHONOPTIMIZE")
    output = inside(OWNER, Path(output).resolve())
    if output.exists():
        raise ValueError('Use a fresh output directory below Tmp/BlueprintText')
    project = output / 'Project/ComponentBlueprints.uproject'
    write(project, dict(FileVersion=3, EngineAssociation='5.8'))
    root = output / 'workspace'
    assets = ['/Game/ComponentBlueprintTests/BP_' + name
              for name in ('ActorComponent', 'SceneComponent', 'WidgetComponent')]

    def engine_fixture(workspace, stage):
        folder = output / stage
        folder.mkdir()
        shutil.copyfile(HERE / 'Tests/ComponentBlueprints/engine_fixture.py', folder / 'fixture.py')
        write(folder / 'request.json', dict(stage=stage))
        workspace.command([current_host().editor(workspace.engine), project,
            '-EnablePlugins=PythonScriptPlugin,EditorScriptingUtilities', '-run=pythonscript',
            '-script=' + str(folder / 'fixture.py'), '-unattended', '-nop4', '-nosplash', '-nullrhi',
            '-abslog=' + str(folder / 'unreal.log')], stage)
        assert read(folder / 'result.json') == dict(status='passed', stage=stage)

    with project_operation(project):
        workspace = Workspace(root, engine)
        workspace.prepare(project)
        engine_fixture(workspace, 'create')
        workspace.export(project, assets, prepared=True)
        _, entries = workspace.load()
        for _, source, document in entries:
            assert not {'root', 'components', 'widget'}.intersection(document)
            assert (document.get('editorRole') == 'stub') == (document['asset'] == assets[0])
            assert document['defaults']['RootComponent'] == 'component value'
            assert any(g['name'] == 'InspectComponent' for g in document['graphs'])
            document['defaults']['RootComponent'] = 'edited component value'
            # Inherited CDO properties are deltas: omission restores native False.
            document['defaults'].pop('bAutoActivate')
            write(source, document)
        workspace = Workspace(root, engine)
        workspace.load()
        assert workspace.apply()['status'] == 'applied'
        engine_fixture(workspace, 'check')

        # An Actor construction tree is invalid on a component. Failure must
        # restore the whole selected batch, not leave partially replaced assets.
        _, entries = workspace.load()
        source = entries[0][1]
        original = source.read_bytes()
        before = {asset: target(project, asset).read_bytes() for asset in assets}
        document = read(source)
        document['root'] = dict(node={}, template={})
        write(source, document)
        workspace = Workspace(root, engine)
        workspace.load()
        try:
            try:
                workspace.apply()
            except RuntimeError as error:
                assert 'must omit root, components and widget sections' in str(error), str(error)
            else:
                raise AssertionError('Accepted an Actor construction root on a component')
            assert all(target(project, asset).read_bytes() == data for asset, data in before.items())
            assert not (workspace.internal / 'recovery.json').exists()
        finally:
            source.write_bytes(original)
        result = dict(status='passed', componentFamilies=3, independentDefaults=True, assetMetadataPreserved=True,
                      actorRootRejected=True, rejectedBatchRestored=True, evidence=str(output))
        write(output / 'result.json', result)
        return result


if __name__ == '__main__':
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    parser.add_argument('--engine', type=Path)
    args = parser.parse_args()
    import sys
    sys.path.insert(0, str(HERE.parents[1]))
    from tools.UnrealEditorSupport.prepare import selected_engine
    print(json.dumps(run(args.output, selected_engine(args.engine))))
