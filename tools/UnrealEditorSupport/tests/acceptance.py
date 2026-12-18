"""Build, reopen and cook a native DataAsset in a source-free disposable project."""
import argparse
from functools import partial
import json
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tools.UnrealEditorSupport import editor_support as support
from tools.UnrealEditorSupport.prepare import fresh_output, prepare, selected_engine
from tools.unreal_coordination import engine_slot

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / 'Fixture'


def run(*, engine=None, output=None, package=None):
    engine = selected_engine(engine)
    host = support.current_host()
    target = 'Windows' if host is support.EditorHost.WINDOWS else 'Linux'
    host.require_cook_target(engine, target)
    with engine_slot('Verify source-free editor support'):
        output = fresh_output(output, 'test')
        output.mkdir(parents=True)
        project = output / 'consumer/SupportTest.uproject'
        support.write(project, dict(FileVersion=3, EngineAssociation='5.8',
                                    Plugins=[dict(Name='EditorScriptingUtilities', Enabled=True)]))
        before = support.tree(FIXTURE)
        inputs = dict(package=package) if package else dict(source=FIXTURE / 'SupportFixture.uplugin')
        # Perform both asset operations in the two editor processes already required
        # to verify the initial installation and subsequent package reuse.
        first = prepare(project, engine=engine, output=output / 'build-and-attach', **inputs,
                        loader=partial(support.probe, plugin='SupportFixture', after_load=HERE / 'create_asset.py'))
        support.require(before == support.tree(FIXTURE), 'Building changed the fixture sources')
        repeat = prepare(project, engine=engine, output=output / 'repeat', package=first['package'],
                         loader=partial(support.probe, plugin='SupportFixture', after_load=HERE / 'reopen_asset.py'))
        support.require(repeat['status'] == 'unchanged' and not repeat['built'], 'Package was not reused')
        verified = support.read(project.parent / 'Saved/verified-asset.json')
        support.run([host.editor(engine), project, '-run=cook', '-targetplatform=' + target,
                     '-unversioned', '-SkipZenStore', '-Package=/Game/Test/DA_Probe', '-CookSinglePackageNoRefs',
                     '-OutputDir=' + str(output / 'cooked'), '-unattended', '-nop4', '-nosplash', '-nullrhi',
                     '-ddc=NoZenLocalFallback', '-abslog=' + str(output / 'cook.log')], output / 'cook-console.log')
        cooked = output / 'cooked/SupportTest/Content/Test/DA_Probe.uasset'
        support.require(cooked.is_file() and cooked.stat().st_size, 'Missing cooked fixture asset')
        sources = [p for p in project.parent.rglob('*') if p.suffix.lower() in ('.cpp', '.h')]
        support.require(not sources, f'Unexpected implementation sources: {sources}')
        result = dict(status='passed', implementationSourceFiles=0, repeat=repeat['status'],
                      cooked=str(cooked), project=str(project), package=first['package'], **verified)
        support.write(output / 'result.json', result)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--engine', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--package', type=Path)
    args = parser.parse_args()
    print(json.dumps(run(**vars(args)), indent=2))


if __name__ == '__main__':
    main()
