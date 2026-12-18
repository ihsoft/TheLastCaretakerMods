"""Run one isolated BlueprintText engine integration case under the Unreal queue."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import re
import sys

import blueprint_workspace as bw
from blueprint_workspace import HERE, OWNER, Workspace, read, write

sys.path.insert(0, str(HERE.parents[1]))
from tools.UnrealEditorSupport.prepare import prepare, selected_engine
from tools.UnrealEditorSupport.editor_support import run_commandlet
from tools.unreal_coordination import engine_slot


@contextmanager
def rejected(pattern, log):
    try:
        yield
    except (ValueError, RuntimeError) as error:
        log.write_text(str(error), encoding='utf-8')
        if not re.search(pattern, str(error), re.I):
            raise
    else:
        raise AssertionError(f'Expected rejection matching {pattern}')


class Case:
    def __init__(self, name, output, engine):
        self.output = output
        self.engine = engine
        self.project = output / 'Project' / (name + '.uproject')
        self.work = output / 'workspace'

    def create(self, **fields):
        write(self.project, dict(FileVersion=3, EngineAssociation='5.8', **fields))

    def op(self, action, folder='workspace', **kwargs):
        if action in ('Prepare', 'Export', 'AddSource', 'CopyAsset'):
            kwargs['project'] = str(self.project)
        return bw.execute(action, self.output / folder, engine=self.engine, **kwargs)

    def setup(self, source=None):
        self.create()
        if source:
            prepare(self.project, engine=self.engine, output=self.output / 'native-support', source=source)
        self.op('Prepare', 'prepare')

    def workspace(self, name):
        work = Workspace(self.output / name, self.engine)
        work.project = self.project
        return work

    def command(self, name, *args, **env):
        bw.closed()
        run_commandlet(self.engine, self.project, self.output, name,
                       [*args, '-ddc=NoZenLocalFallback'], **env)

    def check(self, mode, name, *extra):
        self.command(name, '-run=BlueprintAssetText', '-Mode=' + mode, *extra)

    def sources(self, folder='workspace'):
        root = self.output / folder
        return [root / entry['source'] for entry in read(root / 'workspace.json')['assets']]

    @contextmanager
    def invalid(self, pattern, folder='workspace', log='rejection.log'):
        sources = {p: p.read_bytes() for p in self.sources(folder)}
        assets = [bw.target(self.project, read(p)['asset']) for p in sources]
        before = {p: p.read_bytes() for p in assets}
        try:
            yield
            with rejected(pattern, self.output / log):
                self.op('Apply', folder)
        finally:
            for path, data in sources.items():
                path.write_bytes(data)
        if any(p.read_bytes() != data for p, data in before.items()):
            raise AssertionError('Rejected Apply changed a selected asset')
        if (self.output / folder / '.workspace/recovery.json').exists():
            raise AssertionError('Rejected Apply left an open recovery transaction')

    def cook(self):
        host = bw.current_host()
        target = 'Linux' if host.value == 'Linux' else 'Windows'
        host.require_cook_target(self.engine, target)
        self.command('cook', '-run=cook', '-targetplatform=' + target, '-SkipZenStore', '-CookAll',
                     '-NoDefaultMaps', '-OutputDir=' + str(self.output / 'cooked'))
        return self.output / 'cooked' / self.project.stem / 'Content'


def main():
    if not __debug__:
        raise RuntimeError("Run acceptance checks without -O or PYTHONOPTIMIZE")
    from acceptance_defaults import defaults
    from acceptance_graphs import graphs
    from acceptance_projects import projects
    from acceptance_schema1 import schema1
    cases = {**defaults, **graphs, **projects, **schema1}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=sorted(cases))
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--engine', type=Path)
    parser.add_argument('--project', type=Path, help='Prepared .uproject for IniParser or BlueprintObjects, project directory for schema 1')
    args = parser.parse_args()
    output = args.output.resolve()
    if OWNER not in output.parents or output.exists():
        parser.error('Use a fresh output directory below Tmp/BlueprintText')
    if args.project and (args.case not in ('IniParser', 'BlueprintObjects', *schema1) or OWNER not in args.project.resolve().parents):
        parser.error('Reuse requires an IniParser, BlueprintObjects or schema-1 project under Tmp/BlueprintText')
    test = Case(args.case, output, selected_engine(args.engine))
    with engine_slot('BPT ' + args.case):
        output.mkdir(parents=True)
        result = cases[args.case](test, args.project.resolve()) if args.project else cases[args.case](test)
        result = {'status': 'passed', 'evidence': str(output), **(result or {})}
        write(output / 'result.json', result)
        print(json.dumps(result))


if __name__ == '__main__':
    sys.modules['acceptance'] = sys.modules[__name__]
    main()
