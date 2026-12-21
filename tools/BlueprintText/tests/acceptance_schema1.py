"""Schema-1 compact/native round trips and rejection of lossy exports."""
from functools import partial
from pathlib import Path
import re

from .case import read, write, rejected
from tools.BlueprintText.blueprint_text import run, search


def runner(test, project):
    if project is None:
        project = run('Prepare', output=test.output / 'template', engine=test.engine)['projectRoot']
    return partial(run, project=Path(project), engine=test.engine)


def envelope(asset, nodes, variables=None, links=None):
    graph = dict(name='EventGraph', format='compact', body=dict(nodes=nodes, links=links or []))
    return dict(schema=1, asset=asset, parent='/Script/Engine.Actor', variables=variables or [], graphs=[graph])


def body(path):
    return path.parent / read(path)['graphs'][0]['bodyFile']


def pin(text, name, output=None):
    rows = [line for line in text.splitlines() if 'CustomProperties Pin (' in line and f'PinName="{name}"' in line
            and (output is None or ('Direction="EGPD_Output"' in line) == output)]
    assert len(rows) == 1, (name, rows)
    return rows[0]


def pin_defaults(test, project=None):
    invoke = runner(test, project)
    checks = {}
    cases = [
        ("Object", "/Script/Engine.KismetSystemLibrary::GetObjectName", "Object", "DefaultObject", "\"/Script/CoreUObject.Class'/Script/Engine.Actor'\"", "/Script/Engine.Actor"),
        ("Text", "/Script/Engine.KismetTextLibrary::Conv_TextToString", "InText", "DefaultTextValue", "NSLOCTEXT(\"BPTDefaultTest\",\"Greeting\",\"Hello from BPT\")", "Hello from BPT"),
        ("InvariantText", "/Script/Engine.KismetTextLibrary::Conv_TextToString", "InText", "DefaultTextValue", "INVTEXT(\"Invariant BPT value\")", "Invariant BPT value"),
        ("Target", "/Script/Engine.Actor::K2_DestroyActor", "self", "DefaultObject", "\"/Script/Engine.Actor'/Script/Engine.Default__Actor'\"", "/Script/Engine.Default__Actor"),
    ]
    for name, operation, key, field, value, marker in cases:
        asset = '/Game/BP_PinDefault' + name
        seed = test.output / (name + '-seed.json')
        write(seed, envelope(asset, [dict(id='probe', kind='call', operation=operation)]))
        invoke('Import', source=seed)
        invoke('Export', asset=asset, output=test.output / (name + '-empty.json'))
        native = test.output / (name + '-native.json')
        invoke('Export', asset=asset, format='native', output=native)
        path = body(native)
        text = path.read_text(encoding='utf-8-sig')
        row = pin(text, key)
        assert field + '=' not in row
        changed = row.replace('CustomProperties Pin (', f'CustomProperties Pin ({field}={value},')
        path.write_text(text.replace(row, changed), encoding='utf-8')
        invoke('Import', source=native)
        saved = test.output / (name + '-saved.json')
        invoke('Export', asset=asset, format='native', output=saved)
        row = pin(body(saved).read_text(encoding='utf-8-sig'), key)
        assert field + '=' in row and marker in row
        package = invoke.keywords['project'] / ('Content/' + asset[6:] + '.uasset')
        before = package.read_bytes()
        output = test.output / (name + '-rejected.json')
        with rejected(re.escape(f"cannot preserve {field} on node 'probe' pin '{key}'"), output.with_suffix('.log')):
            invoke('Export', asset=asset, output=output)
        assert not output.exists() and package.read_bytes() == before
        checks[name] = dict(emptyAccepted=True, nativeRoundTrip=True, compactRejected=True,
                            packageUnchanged=True, noOutput=True)
    return dict(projectRoot=str(invoke.keywords['project']), checks=checks)


def native_insertion(baseline, generated, divide, sequence):
    def block(text, cls, identity, comment=''):
        blocks = re.findall(r'^Begin Object .*?^End Object[ \t]*$', text, re.M | re.S)
        row, = [b for b in blocks if 'Class=/Script/BlueprintGraph.' + cls + ' ' in b]
        node_comment = '   NodeComment="BTP:id=' + identity + ('\\n' + comment if comment else '') + '"'
        if 'NodeComment=' in row:
            return re.sub(r'^[ \t]*NodeComment=.*$', lambda m: node_comment, row, flags=re.M)
        return re.sub(r'^[ \t]*NodeGuid=.*$', lambda m: m[0] + '\n' + node_comment, row, flags=re.M)

    def connect(left, out_name, right, in_name):
        a, b = pin(left, out_name, True), pin(right, in_name, False)
        def link(src, dst, other):
            node = re.search(' Name="([^"]+)"', other)[1]
            guid = re.search('PinId=([A-F0-9]+)', dst)[1]
            assert 'LinkedTo=' not in src
            return src.replace('PersistentGuid=', f'LinkedTo=({node} {guid},),PersistentGuid=')
        return left.replace(a, link(a, b, right)), right.replace(b, link(b, a, left))

    event = block(body(baseline).read_text(encoding='utf-8-sig'), 'K2Node_Event', 'begin')
    call = block(divide['nativeInsertion'].replace('\r\n', '\n'), 'K2Node_CallFunction', 'divide', 'catalog divide node')
    flow = block(sequence['nativeInsertion'].replace('\r\n', '\n'), 'K2Node_ExecutionSequence', 'sequence')
    setter = block(body(generated).read_text(encoding='utf-8-sig'), 'K2Node_VariableSet', 'set.result')
    setter = re.sub(r'LinkedTo=\([^)]*\),', '', setter)
    setter = re.sub('MemberGuid=[A-F0-9]+', 'MemberGuid=' + '0' * 32, setter)
    pins = {p['alias']: p['name'] for p in divide['pins'] if 'alias' in p}
    for name, value in [('left', '12000.0'), ('right', '2.0')]:
        row = pin(call, pins[name], False)
        changed = re.sub('DefaultValue="[^"]*"', f'DefaultValue="{value}"', row, count=1)
        assert row != changed
        call = call.replace(row, changed)
    event, flow = connect(event, 'then', flow, 'execute')
    flow, setter = connect(flow, 'then_0', setter, 'execute')
    call, setter = connect(call, pins['result'], setter, 'Result')
    return '\n'.join((event, call, flow, setter))


def semantics(doc):
    graph = doc['graphs'][0]
    nodes = graph['body']['nodes']
    for node in nodes:
        args = node.get('arguments', {})
        for key in args:
            try:
                args[key] = float(args[key])
            except (ValueError, TypeError):
                pass
    return (doc['parent'], graph['name'], graph['format'], sorted(doc['variables'], key=lambda v: v['name']),
            sorted(nodes, key=lambda n: n['id']), sorted((l['from'], l['to']) for l in graph['body']['links']))


def roundtrip(test, project=None):
    invoke = runner(test, project)
    root = test.output
    catalog = invoke('RefreshCatalog', force=True)
    entries = search('divide', limit=50, format='native')['entries']
    divide, = [row for row in entries if row['identity'].endswith('::Divide_DoubleDouble')]
    integer, = [row for row in entries if row['identity'].endswith('::Divide_IntInt')]
    sequence, = [row for row in search('sequence', format='native')['entries'] if row['identity'] == 'flow.sequence']

    def math(asset, name='Result', left=12000, right=2):
        nodes = [dict(id='begin', kind='event', event='/Script/Engine.Actor::ReceiveBeginPlay'),
                 dict(id='divide', kind='call', operation=divide['identity'], comment='catalog divide node',
                      arguments=dict(left=str(left), right=str(right))), dict(id='sequence', kind='sequence', outputs=2),
                 dict(id='set.result', kind='setVariable', variable=name)]
        links = [{'from': 'begin.then', 'to': 'sequence.exec'}, {'from': 'sequence.then0', 'to': 'set.result.exec'},
                 {'from': 'divide.result', 'to': 'set.result.value'}]
        return envelope(asset, nodes, [dict(name=name, type='float')], links)

    def insert(doc, label):
        path = root / (label + '.json')
        write(path, doc)
        invoke('Import', source=path)
        return path

    def export(asset, name, native=False, expected=None):
        path = root / (name + '.json')
        invoke('Export', asset=asset, output=path, format='native' if native else 'compact')
        if expected:
            assert semantics(read(expected)) == semantics(read(path)), name
        return path

    compact, native = '/Game/BP_TextMathCompact', '/Game/BP_TextMathNative'
    baseline = math(compact)
    baseline['graphs'][0]['body']['nodes'] = baseline['graphs'][0]['body']['nodes'][:1]
    baseline['graphs'][0]['body']['links'] = []
    insert(baseline, 'baseline-compact')
    initial = export(compact, 'baseline-native', True)
    desired = insert(math(compact), 'edited-compact')
    first = export(compact, 'compact-export', expected=desired)
    generated = export(compact, 'native-generated', True)
    invoke('Import', source=first)
    export(compact, 'compact-second', expected=first)
    t3d = root / 'edited-native.EventGraph.t3d'
    t3d.write_text(native_insertion(initial, generated, divide, sequence), encoding='utf-8', newline='\r\n')
    doc = math(native)
    doc['graphs'] = [dict(name='EventGraph', format='native', bodyFile=t3d.name)]
    insert(doc, 'edited-native')
    one = export(native, 'native-compact-one', expected=desired)
    invoke('Import', source=export(native, 'native-reexport', True))
    export(native, 'native-compact-two', expected=one)
    doc = math(compact)
    graph = doc['graphs'][0]['body']
    del graph['nodes'][2]
    graph['links'] = graph['links'][2:]
    insert(doc, 'delete')
    assert all(n['id'] != 'sequence' for n in read(export(compact, 'delete-export'))['graphs'][0]['body']['nodes'])
    invoke('SimulateEdit', asset=native, variable='EngineAdded')
    invoke('Import', source=export(native, 'engine-edit'))
    assert sum(v['name'] == 'EngineAdded' for v in read(export(native, 'engine-edit-reopen'))['variables']) == 1
    other = '/Game/BP_AlternateMath'
    path = insert(math(other, 'AlternateTotal', 44, 4), 'other')
    again = export(other, 'other-export', expected=path)
    invoke('Import', source=again)
    export(other, 'other-reopen', expected=again)
    for label, change, error in [
        ('unknown', lambda d: d.update(timelines=[]), "Unsupported envelope field 'timelines'"),
        ('sequence', lambda d: d['graphs'][0]['body']['nodes'][2].update(outputs=1), 'Sequence outputs must be an integer from 2 through 16'),
        ('default', lambda d: d['variables'][0].update(default='12'), "Unsupported variables[0] field 'default'")]:
        doc = math(compact)
        change(doc)
        with rejected(re.escape(error), root / (label + '.log')):
            insert(doc, 'bad-' + label)
    invoke('SimulateUnsupportedGraph', asset=other)
    with rejected('outside the schema-1 subset', root / 'bad-graph.log'):
        export(other, 'bad-export')
    for label, action, message in [('Default', 'SimulateNonzeroDefault', 'nonzero saved CDO default'),
                                   ('Construction', 'SimulateConstructionLogic', 'Construction-script logic is outside')]:
        asset = '/Game/BP_Saved' + label
        fixture = insert(math(asset, left=12), 'saved-' + label)
        invoke(action, asset=asset, variable='Result')
        with rejected(message, root / (label + '-export.log')):
            export(asset, 'rejected-' + label)
        with rejected(message, root / (label + '-import.log')):
            invoke('Import', source=fixture)
    from .case import Case
    pins = pin_defaults(Case('Schema1PinDefaults', root / 'pin-defaults', test.engine), invoke.keywords['project'])
    return dict(catalog=dict(catalog, doubleDivide=divide['identity'], intDivide=integer['identity']),
                projectRoot=pins['projectRoot'], checks=dict(compactRoundTrip=True, nativeRoundTrip=True,
                deletion=True, engineEdits=True, rejectedUnsupportedState=True, pinDefaults=pins['checks']))


schema1 = dict(Schema1PinDefaults=pin_defaults, BlueprintText=roundtrip)
