"""Real editor checks for defaults, inheritance and native component replacements."""
from tools.UnrealEditorSupport import launch
from .case import bw, HERE, read, write

FIXTURE = HERE / 'tests/fixtures/NativeDefaults'


def component_defaults(test):
    test.setup()
    test.check('ComponentDefaultsFixture', 'fixture')
    test.check('ComponentDefaultsCheck', 'original-check')
    test.op('Export', asset=['/Game/BPTDefaultsOwner', '/Game/BPTDefaultsHelper'])
    owner = read(test.sources()[0])
    templates=[o for o in owner['components']['objects'] if o['class'].endswith('.BPTDefaultsHelper_C')]
    assert len(templates)==2
    inherited=next(o for o in templates if o['name'].startswith('Inherited_'))
    overridden=next(o for o in templates if o['name'].startswith('Overridden_'))
    assert inherited['properties']=={}, inherited['properties']
    assert overridden['properties']['Enabled']=='False'
    assert float(overridden['properties']['Rate'])==4.25
    assert 'TickGroup=TG_PostUpdateWork' in overridden['properties']['PrimaryActorTick']
    for iteration in (1, 2):
        for path in test.sources():
            data = read(path)
            graph = next(g for g in data['graphs'] if g['name'] == 'EventGraph')
            graph['body']['nodes'][0]['properties']['NodePosX'] = str(100 * iteration)
            write(path, data)
        test.op('Apply')
        test.check('ComponentDefaultsCheck', f'check-{iteration}')
    assert test.op('Apply')['status'] == 'unchanged'
    return dict(inheritedDefaults=True, explicitOverrides=True, nativeTickDefaults=True,
                rebuilds=2, freshProcessChecks=3)


def native_fixture(test, stage, *, overrides=False):
    prefix = 'BPT_OVERRIDE' if overrides else 'BPT_NATIVE'
    script = FIXTURE / ('component_overrides_fixture.py' if overrides else 'engine_fixture.py')
    bw.closed()
    launch.run_editor_python(test.project, script, engine=test.engine, output=test.output,
                             name=stage + '-console', log=test.output / (stage + '.log'),
                             disabled_plugins=('BlueprintTextWorkspace',) if overrides else (),
                             local_ddc=True,
                             environment={prefix + '_STAGE': stage, prefix + '_OUTPUT': str(test.output)})


def native_defaults(test):
    from .fixtures.NativeDefaults.check_cooked import check
    test.setup(FIXTURE / 'EditorSupport/NativeDefaultsFixture.uplugin')
    native_fixture(test, 'create')
    native_fixture(test, 'original')
    test.op('Export', asset=['/Game/BP_NativeDefaults', '/Game/BP_NativeDefaultsChild'])
    source = test.sources()[0]
    original = test.output / 'intact-source.json'
    original.write_bytes(source.read_bytes())
    with test.invalid('Legacy source omits nativeDefaults'):
        data = read(source)
        legacy = data.pop('nativeDefaults')
        assert legacy['objects']
        write(source, data)
    for stage in ('roundtrip', 'zero', 'restored'):
        d = read(original)
        if stage=='roundtrip':
            g=next(g for g in d['graphs'] if g['body']['nodes'])
            props=g['body']['nodes'][0]['properties'];props['NodePosX']=str(int(props.get('NodePosX','0'))+16)
        elif stage=='zero':
            row=next(o for o in d['nativeDefaults']['objects'] if o['name']=='ModuleComponent')
            row['properties'].pop('ItemAsset',None)
            row['properties']['ConfigData']='(bAutoStartModule=False,ResourceBandwidthInput=0.000000,MaxResourceAmount=0)'
            nested=next(o for o in d['nativeDefaults']['objects'] if o['name']=='Nested')
            nested['properties']['Value']='0'
        write(source, d)
        test.op('Apply')
        native_fixture(test, stage)
    cooked = test.cook()
    check(test.output)
    return dict(changedApplies=3, selectedAssets=2, legacyRejectedBeforeWrite=True, independentCookedCheck=True,
                project=str(test.project), workspace=str(test.work), original=str(original), cooked=str(cooked))


def component_overrides(test):
    from .fixtures.NativeDefaults.component_overrides_fixture import edit
    def engine(stage):
        native_fixture(test, stage, overrides=True)

    test.setup(FIXTURE / 'EditorSupport/NativeDefaultsFixture.uplugin')
    engine('create')
    test.op('Export', 'base', asset=['/Game/BP_OverrideBase'])
    edit(test.output / 'base', 'override')
    test.op('Apply', 'base')
    engine('check-override')
    engine('check-override')
    engine('create-child')
    test.op('Export', 'child', asset=['/Game/BP_OverrideChild'])
    edit(test.output / 'child', 'child')
    test.op('Apply', 'child')
    engine('check-child')
    test.op('Export', 'base-check', asset=['/Game/BP_OverrideBase'])
    folder = test.output / 'base-check'
    with test.invalid('Invalid native component class override', 'base-check'):
        edit(folder, 'invalid')
    edit(folder, 'remove')
    test.op('Apply', 'base-check')
    engine('check-removed')
    return dict(creation=True, inheritance=True, removal=True, invalidClassRecovered=True, workspace=str(folder))


defaults = dict(ComponentDefaults=component_defaults, NativeDefaults=native_defaults,
                ComponentClassOverrides=component_overrides)
