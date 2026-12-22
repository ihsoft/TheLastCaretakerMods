"""BPT project bootstrap, native support, UObject and INI integration tests."""
import shutil
import time
import uuid

from tools.UnrealEditorSupport import launch
from .case import HERE, bw, prepare, read, write

FIXTURE = HERE.parent / 'UnrealEditorSupport/tests/Fixture'


def cpp(test):
    test.project = test.project.with_name('SupportConsumer.uproject')
    test.create(Modules=[dict(Name='SupportConsumer', Type='Runtime', LoadingPhase='Default')])
    source = test.project.parent / 'Source'
    shutil.copytree(HERE / 'tests/fixtures/SupportConsumer/Source', source)

    def build(name, *flags):
        launch.build_editor(test.project, 'SupportConsumerEditor', *flags, engine=test.engine,
                            output=test.workspace('build').run, name=name)

    build('build-before')
    first = prepare(test.project, engine=test.engine, output=test.output / 'native-support',
                    source=FIXTURE / 'SupportFixture.uplugin')
    test.op('Prepare', 'prepare')
    test.check('ComponentDefaultsFixture', 'fixture')
    test.op('Export', asset=['/Game/BPTDefaultsOwner', '/Game/BPTDefaultsHelper'])
    build('build-stale-receipt', '-DisablePlugin=BlueprintTextWorkspace')
    test.op('Prepare', 'prepare-recovery')
    with (source / 'SupportConsumer/SupportConsumer.cpp').open('a') as stream:
        stream.write('// Recompile after attaching both providers.\n')
    build('build-after')
    repeat = prepare(test.project, engine=test.engine, output=test.output / 'reuse-after-build', package=first['package'])
    assert repeat['status'] == 'unchanged'
    path = test.sources()[0]
    original = read(path)
    data = read(path)
    graph = next(g for g in data['graphs'] if g['name'] == 'EventGraph')
    props = graph['body']['nodes'][0]['properties']
    props['NodePosX'] = str(int(props.get('NodePosX', '0')) + 16)
    for stage, doc in [('edit', data), ('restore', original)]:
        write(path, doc)
        test.op('Apply')
        test.check('ComponentDefaultsCheck', 'check-' + stage)
    build('build-repeat')
    test.check('ComponentDefaultsCheck', 'check-after-repeat-build')
    cooked = test.cook() / 'BPTDefaultsOwner.uasset'
    assert cooked.is_file()
    return dict(ordinaryCppBuilds=3, staleReceiptRecovery=True, changedApplies=2, selectedAssets=2,
                supportReuse='unchanged', cooked=str(cooked), project=str(test.project))


def clean(test):
    from .argument_fixture import edit
    seed = test.output / 'Seed'
    test.project = seed / 'Bootstrap.uproject'
    test.create()
    shutil.copytree(FIXTURE, seed / 'EditorSupport')
    overlay = 'TestOverlay/CacheVariant.cpp'
    (seed / 'TestOverlay').mkdir()
    code = 'int EditorSupportCacheVariant_' + uuid.uuid4().hex + '() { return 1; }\n'
    (seed / overlay).write_text(code)
    write(seed / 'EditorSupport.json', dict(schema=1, plugins=[dict(source='EditorSupport/SupportFixture.uplugin',
          overlays=[dict(source='../TestOverlay', destination='Source/SupportFixture')])]))

    def providers(label):
        result = test.op('Prepare', label)
        write(test.output / (label + '.json'), result)
        return result['binaryProvider'], result['projectSupport'][0]

    start = time.monotonic()
    initial = providers('seed-prepare')
    initial_time = time.monotonic() - start
    test.check('ArgumentFixture', 'fixture', '-Expected=7')
    test.check('ArgumentCheck', 'seed-check', '-Expected=7')
    checkout = test.output / 'Checkout'
    checkout.mkdir()
    for name in ('Bootstrap.uproject', 'EditorSupport.json', 'EditorSupport', 'TestOverlay', 'Content'):
        (shutil.copytree if (seed / name).is_dir() else shutil.copyfile)(seed / name, checkout / name)
    test.project = checkout / 'Bootstrap.uproject'
    before = test.project.read_bytes()
    assert sum(p['Name'] == 'BlueprintTextWorkspace' and p['Enabled'] for p in read(test.project)['Plugins']) == 1
    assert not (checkout / 'Plugins').exists()
    assets = ['/Game/BPTArgumentCallee', '/Game/BPTArgumentCaller']
    packages = {bw.target(test.project, a): bw.target(test.project, a).read_bytes() for a in assets}
    start = time.monotonic()
    cold = providers('cold-prepare')
    reuse_time = time.monotonic() - start
    assert all(not p['built'] and p['reuse'] == 'shared' for p in cold)
    assert before == test.project.read_bytes()
    test.check('ArgumentCheck', 'cold-check', '-Expected=7')
    repeat = providers('repeat-prepare')
    assert not any(p['built'] for p in repeat)
    test.op('Export', asset=assets)
    assert all(path.read_bytes() == data for path, data in packages.items())
    edit(test.work, 'move')
    test.op('Apply')
    test.check('ArgumentCheck', 'changed-reopen', '-Expected=7')
    cooked = test.cook() / 'BPTArgumentCaller.uasset'
    assert cooked.is_file()
    (checkout / overlay).write_text(code.replace('return 1', 'return 2'))
    binary, native = providers('overlay-change')
    assert native['built'] and not binary['built']
    (checkout / overlay).write_text(code)
    binary, native = providers('overlay-restore')
    assert not native['built'] and native['reuse'] == 'shared' and not binary['built']
    test.project = test.output / 'Direct/Direct.uproject'
    test.create()
    composed = test.output / 'DirectSource'
    shutil.copytree(seed / 'EditorSupport', composed)
    shutil.copyfile(seed / overlay, composed / 'Source/SupportFixture/CacheVariant.cpp')
    result = prepare(test.project, engine=test.engine, output=test.output / 'source-mode',
                     source=composed / 'SupportFixture.uplugin')
    assert not result['built'] and result['reuse'] == 'shared'
    return dict(cleanCheckout=True, mandatoryReferencesPreserved=True, sourceAssetsPreserved=True, providerReuse=True,
                freshCopyBuilds=0, initialBuilds=sum(p['built'] for p in initial), initialSeconds=initial_time,
                reuseSeconds=reuse_time, overlayInvalidation=True, publicSourceReuse=True,
                customCallNodesReopened=True, changedApply=True, cooked=str(cooked))


def ini(test, project=None, *, sectioned=False):
    from .fixtures.IniParser.sectioned_cases import write_cases
    folder = HERE / 'tests/fixtures/IniParser'
    workspaces = []
    if project:
        test.project = project
    else:
        test.create(Plugins=[dict(Name='Fab', Enabled=False)])
        plugin = folder / 'EditorSupport/IniParserTestSupport.uplugin'
        write(test.project.parent / 'EditorSupport.json', dict(schema=1, plugins=[dict(source=str(plugin))]))
        parsers = ['BP_IniFileParser'] + (['BP_SectionedIniFileParser'] if sectioned else [])
        for parser in parsers:
            source = HERE / 'Library/IniFileParser/Project/Content/BlueprintTextLibrary' / (parser + '.uasset')
            for name in ('IniTestA', 'IniTestB'):
                workspaces.append(f'{name}-{parser}' if sectioned else name)
                test.op('CopyAsset', workspaces[-1], source=str(source), asset=[f'/Game/Mods/{name}/{parser}'])

    def run(label, cases, *extra):
        path = test.output / label / 'result.json'
        path.parent.mkdir(exist_ok=True)
        test.command(label or 'test', 'IniParserTest', f'-Input={cases}', f'-Output={path}', *extra)
        return read(path)

    if not sectioned:
        return run('', folder / 'cases.json')
    typed = test.output / 'typed-cases.json'
    write_cases(typed)
    result = dict(flat=run('flat', folder / 'cases.json'), typed=run('typed', typed, '-Sectioned'),
                  sections=run('sections', folder / 'sectioned-cases.json', '-Sectioned'))
    for workspace in workspaces:
        test.op('Apply', workspace)
    return result


def objects(test, project=None):
    from tools.BlueprintText.asset_text import run
    if project:
        test.project = project
    else:
        test.setup()

    def fixture(mode, asset, name):
        test.check(mode, name, '-Asset=' + asset, f'-Output={test.output / name}.native.json')

    def export(name, asset):
        source = test.output / (name + '.json')
        run('Export', test.project, source, asset=asset, engine=test.engine)
        bw.target(test.project, asset).rename(test.output / (asset[6:] + '.original.uasset'))
        return source

    def rebuild(name):
        run('Import', test.project, test.output / (name + '.reopened.json'),
            source=test.output / (name + '.json'), engine=test.engine)

    fixture('ObjectFixture', '', 'source')
    source = export('source', '/Game/BPTObjectSource')
    first = '/Game/Mods/TestA/Settings/BPTObjectSource'
    for name, asset in [('mod-a', first), ('mod-b', '/Game/Mods/TestB/Settings/OtherPackage')]:
        write(test.output / (name + '.json'), bw.codec.relocate(read(source), asset))
    test.op('AddSource', source=source, asset=[first])
    test.op('Apply')
    rebuild('mod-b')
    fixture('ObjectConsumer', first, 'consumer')
    export('consumer', '/Game/BPTObjectConsumer')
    rebuild('consumer')
    fixture('ObjectCheck', first, 'check')
    assert not bw.target(test.project, '/Game/BPTObjectSource').exists()
    return dict(relocatedSources=2, actorConsumerRoundtrip=True, blueprintExecution=True, originalPackageAbsent=True)


projects = dict(CleanProjectSupport=clean, CppProjectSupport=cpp, BlueprintObjects=objects,
                IniParser=ini, SectionedIniParser=lambda test: ini(test, sectioned=True))
