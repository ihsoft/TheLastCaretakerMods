"""Blueprint function, call, library and nested-graph engine acceptance."""
from .case import HERE, read, write, rejected, bw


def arguments(test):
    from .argument_fixture import edit
    from .pluginless_acceptance import verify
    from .check_cooked_blueprints import read_fixture

    assets = ['/Game/BPTArgumentCallee', '/Game/BPTArgumentCaller']
    test.setup()
    test.check('ArgumentFixture', 'fixture', '-Expected=7')
    test.check('ArgumentCheck', 'initial', '-Expected=7')
    work = test.workspace('migration')
    for index, asset in enumerate(assets):
        before = work.export_one(asset, work.run/f'before-{index}.json', f'before-{index}')
        work.engine_run('MigrateLegacyCalls', f'migrate-{index}', Asset=asset)
        after = work.export_one(asset, work.run/f'after-{index}.json', f'after-{index}')
        differences = bw.codec.compare_materialized(before, after)
        assert not differences, differences[:10]
    test.op('Export', asset=assets)
    for stage, expected in [('move', 7), ('default', 9)]:
        edit(test.work, stage)
        test.op('Apply')
        test.check('ArgumentCheck', stage, f'-Expected={expected}')
    test.check('ArgumentReconstruct', 'reconstruct', '-Expected=9')
    test.check('ArgumentCheck', 'reconstructed-reopen', '-Expected=9')
    verify(test.workspace('pluginless'), assets)
    test.op('Export', 'fresh', asset=assets)
    test.op('Apply', 'fresh')
    with test.invalid('Missing required argument', 'fresh', 'missing-required.log'):
        edit(test.output / 'fresh', 'missing')
    test.op('Apply', 'fresh')
    read_fixture(test.cook() / 'BPTArgumentCaller.uasset', test.output / 'cooked-caller.json')
    return dict(changedApplies=2, freshReopen=True, nativeEqualDefaultReset=True, zeroFalseEmpty=True,
                crossBlueprint=True, localAndNative=True, reconstruction=True, pluginlessSaveReopen=True,
                missingRequiredRollback=True, editorStateStrippedByCook=True)


def library(test):
    from .function_library_fixture import edit
    from .check_cooked_blueprints import read_fixture
    assets = ['/Game/BPTTypeLibrary', '/Game/BPTLibraryCallerA', '/Game/BPTLibraryCallerB']
    test.setup()
    test.check('FunctionLibraryFixture', 'fixture')
    test.check('FunctionLibraryCheck', 'initial')
    test.op('Export', asset=assets)
    operations = [f'/Game/BPTTypeLibrary.BPTTypeLibrary_C::{name}' for name in ('IsLarge', 'IsMedium', 'Optional')]
    catalog = test.op('CallTemplates', asset=[assets[1]], operation=operations)['catalog']
    with rejected('supported pure static Blueprint library', test.output / 'non-library-rejection.log'):
        test.op('CallTemplates', asset=[assets[1]], operation=['/Game/BPTLibraryCallerA.BPTLibraryCallerA_C::Probe'])
    for stage in ('move', 'rename'):
        edit(test.work, stage, catalog)
        test.op('Apply')
        test.check('FunctionLibraryCheck', stage, *(['-Changed'] if stage == 'rename' else []))
    test.op('Export', 'fresh', asset=assets)
    test.op('Apply', 'fresh')
    test.op('Preview')
    test.op('AddSource', 'copies', source=test.work / 'blueprints/BPTTypeLibrary.json', asset=['/Game/Copies/Types'])
    test.op('AddSource', 'copies', source=HERE / 'Library/BFL_FunctionLibrary.json', asset=['/Game/Copies/Empty'])
    test.op('Apply', 'copies')
    cooked = test.cook()
    for asset in assets:
        read_fixture(cooked / (asset[6:] + '.uasset'), test.output / (asset[6:] + '.cooked.json'))
    return dict(changedApplies=2, freshReopen=True, callers=2, casesPerCaller=6, pureStatic=True,
                renameAndSignature=True, optionalDefaults=True, addSource=True, cookedWithoutBpt=True)


def templates(test):
    from .call_template_fixture import edited
    test.setup()
    test.check('CallTemplateFixture', 'fixture')
    package = '/Game/BPTCallTemplateFixture'
    test.op('Export', asset=[package])
    operations = ['/Script/Engine.' + op for op in (
        'Actor::AddComponentByClass', 'SceneComponent::K2_AttachToComponent', 'BoxComponent::SetBoxExtent',
        'SceneComponent::GetChildrenComponents', 'KismetMathLibrary::MakeTransform',
        'KismetSystemLibrary::SetClassPropertyByName', 'KismetStringTableLibrary::GetTableId',
        'KismetStringTableLibrary::GetTableEntrySourceString')]
    source = test.sources()[0]
    asset = bw.target(test.project, package)
    before = source.read_bytes(), asset.read_bytes()
    result = test.op('CallTemplates', operation=operations)
    assert before == (source.read_bytes(), asset.read_bytes())
    assert {o['identity'] for o in result['operations']} == set(operations)
    actor = next(o for o in result['operations'] if o['identity'] == operations[0])
    assert 'RelativeTransform' in actor['requiredConnections']
    write(source, edited(read(source), read(result['catalog'])))
    test.op('Apply')
    test.check('CallTemplateCheck', 'reopen-check')
    test.op('Apply')
    with test.invalid(r'Relative\s*Transform', log='reference-rejection.log'):
        doc = read(source)
        body = next(g['body'] for g in doc['graphs'] if g['name'] == 'Probe')
        body['links'] = [link for link in body['links'] if link['to'] != 'Add.in:RelativeTransform']
        write(source, doc)
    test.op('Apply')
    for name, pattern in [('Delay', 'Latent'), ('SetObjectPropertyByName', 'outside the tested allowlist')]:
        with rejected(pattern, test.output / (name + '-rejection.log')):
            test.op('CallTemplates', operation=['/Script/Engine.KismetSystemLibrary::' + name])
    return dict(templates=len(result['operations']), strictApply=True, freshProcessCheck=True, classPropertyWrite=True,
                classPropertyNoOpsAndNull=True, classPropertyInstanceIsolation=True, unrelatedInternalRejected=True,
                explicitFalsePreserved=True, purePinsPreserved=True, constReferenceConnected=True,
                missingReferenceRejected=True, latentRejected=True, sourceIsolation=True)


def nested(test, *, collapse=False):
    from .collapse_fixture_plan import plan
    test.setup()
    test.check('NestedGraphFixture', 'fixture', '-ExpectedOffset=3')
    test.check('NestedGraphCheck', 'original-check', '-ExpectedOffset=3')
    assets = ['/Game/BPTNestedFixture', '/Game/BPTNestedActor']
    test.op('Export', asset=assets)
    if collapse:
        reports = [test.op('Collapse', asset=[op['asset']], graph=op['graph'], node=op['nodes'], name=op['name'])
                   for op in plan(test.work)]
        result = dict(operations=reports, returnedValues=True, existingTypedDefaults=True)
    else:
        source = test.sources()[0]
        asset = bw.target(test.project, assets[0])
        stamp = asset.stat().st_mtime_ns
        with test.invalid('Missing parent graph'):
            data = read(source)
            next(g for g in data['graphs'] if 'owner' in g)['owner']['graph'] = 'F' * 32
            write(source, data)
        assert asset.stat().st_mtime_ns == stamp
        data = read(source)
        graphs=data['graphs']
        assert len([g for g in graphs if g['name']=='Details'])==2
        parent=next(g for g in graphs if g['name']=='RunProbe')
        child=next(g for g in graphs if g.get('owner',{}).get('graph')==parent['properties']['GraphGuid'])
        inner=next(g for g in graphs if g.get('owner',{}).get('graph')==child['properties']['GraphGuid'])
        add=next(n for n in inner['body']['nodes'] if n['kind']=='call')
        assert add['defaults']['in:right']=='3'
        add['defaults']['in:right']='4'
        inner['name']='AdjustedArithmetic'
        write(source, data)
        result = dict(nestedLevels=2, duplicateNames=True, branchExits=True, typedBoundaries=True,
                      invalidOwnerRejectedBeforeMutation=True, freshProcessChecks=2)
    test.op('Apply')
    test.check('NestedGraphCheck', 'edited-check', '-ExpectedOffset=3' if collapse else '-ExpectedOffset=4')
    assert test.op('Apply')['status'] == 'unchanged'
    return dict(result, sideEffectOrder=True, eventAndConstruction=True, noOpApply=True, preview=test.op('Preview'))


graphs = dict(Arguments=arguments, FunctionLibrary=library, CallTemplates=templates,
              NestedGraphs=nested, CollapseGraphs=lambda test: nested(test, collapse=True))
