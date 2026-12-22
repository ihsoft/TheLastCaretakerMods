"""Run one isolated BlueprintText engine integration case under the Unreal queue."""
from contextlib import contextmanager
import re

from tools.BlueprintText import blueprint_workspace as bw
from tools.BlueprintText.blueprint_workspace import HERE, Workspace, read, write

from tools.UnrealEditorSupport.prepare import prepare
from tools.UnrealEditorSupport.host import current_host
from tools.UnrealEditorSupport import launch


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

    def command(self, name, commandlet, *args):
        bw.closed()
        launch.run_commandlet(self.project, commandlet, *args, local_ddc=True,
                              engine=self.engine, output=self.output, name=name + '-console',
                              log=self.output / (name + '.log'))

    def check(self, mode, name, *extra):
        self.command(name, 'BlueprintAssetText', '-Mode=' + mode, *extra)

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
        host = current_host()
        target = 'Linux' if host.value == 'Linux' else 'Windows'
        host.require_cook_target(self.engine, target)
        self.command('cook', 'cook', '-targetplatform=' + target, '-SkipZenStore', '-CookAll',
                     '-NoDefaultMaps', '-OutputDir=' + str(self.output / 'cooked'))
        return self.output / 'cooked' / self.project.stem / 'Content'
