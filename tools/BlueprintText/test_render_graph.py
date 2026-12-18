"""Offline regression checks; no Unreal, catalogue, or external packages."""
import copy
import json
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

from render_graph import render, node_lines, pin_type_label, fold_data_chains, fold_chains, unconnected_outputs, edge_output_type, edge_pin_details, layers

ROOT = Path(__file__).resolve().parent


def visible_text(element):
    # SVG labels contain styled tspans and optional non-visible title tooltips.
    return (element.text or '') + ''.join(
        (''.join(child.itertext()) if child.tag.rsplit('}', 1)[-1] != 'title' else '')
        + (child.tail or '') for child in element)


class GraphRenderingTests(unittest.TestCase):
    def test_adjacent_branch_outputs_have_room_for_both_snapshots(self):
        from graph_routing import TRACK_GAP
        document = {'schema': 2, 'pinTemplates': {'exec': {'PinType.PinCategory': '"exec"'}},
                    'nodes': [{'id': 'branch', 'kind': 'branch',
                               'pins': {f'out:{p}': {'type': 'exec'} for p in ('then', 'else')}}] +
                             [{'id': f'call{i}', 'kind': 'call', 'pins': {'in:exec': {'type': 'exec'}}} for i in range(4)],
                    'links': [{'from': f'branch.out:{p}', 'to': f'call{i}.in:exec'}
                              for i, p in enumerate(('then', 'then', 'else', 'else'))]}
        svg = ET.fromstring(render(document, view='full', direction='LR')[0])
        geometry = json.loads(svg.attrib['data-layout'])
        branch = next(n for n in geometry['nodes'] if n['id'] == 'branch')
        for height in (branch['h'], branch['compactH']):
            # Pin centres at 1/3 and 2/3. Each pair spreads half a gap either way.
            self.assertGreaterEqual(height / 3 - TRACK_GAP, TRACK_GAP)

    def test_compact_sequence_keeps_separate_execution_port_corridors(self):
        from graph_layout import port_fractions
        from graph_routing import route_paths
        document = {'schema': 2, 'pinTemplates': {'exec': {'PinType.PinCategory': '"exec"'}},
                    'nodes': [{'id': 'sequence', 'kind': 'sequence',
                               'pins': {f'out:then{i}': {'type': 'exec'} for i in range(5)}}] +
                             [{'id': f'call{i}', 'kind': 'call', 'pins': {'in:exec': {'type': 'exec'}}} for i in range(4)],
                    'links': [{'from': f'sequence.out:then{i}', 'to': f'call{i}.in:exec'} for i in range(4)]}
        svg = ET.fromstring(render(document, view='full', direction='LR')[0])
        geometry = json.loads(svg.attrib['data-layout'])
        boxes = {n['id']: (n['x'], n['y'], n['w'], n['compactH']) for n in geometry['nodes']}
        outputs, inputs = port_fractions(geometry['nodes'], geometry['edges'])
        paths, _ = route_paths(boxes, geometry['edges'], outputs, inputs, True, {}, [])
        self.assertEqual(len(paths), 4, 'Hiding unused outputs must not crowd connected execution ports')

    def test_event_titles_identify_custom_callbacks_and_input_actions(self):
        cases = [
            ({'kind':'CustomEvent','properties':{'CustomFunctionName':'"OnRailgunIdleDebitTimer"'}},
             'Event On Railgun Idle Debit Timer'),
            ({'kind':'customEvent','event':'ReloadFinished'}, 'Event Reload Finished'),
            ({'kind':'EnhancedInputAction','properties':{'InputAction':
              '"/Script/EnhancedInput.InputAction\'/Game/Input/IA_Reload.IA_Reload\'"'}}, 'Input: Reload'),
            ({'kind':'EnhancedInputAction','properties':{'InputAction':
              '"/Script/Voyage.VoyageInputAction\'/Game/Input/IAV_ADS.IAV_ADS\'"'}}, 'Input: ADS'),
            ({'kind':'CustomEvent'}, 'Custom Event'),
            ({'kind':'EnhancedInputAction','properties':{'InputAction':'None'}}, 'Enhanced Input Action'),
        ]
        for node, expected in cases:
            original = copy.deepcopy(node)
            self.assertEqual(node_lines(node, set(), wrap=False)[0], expected)
            self.assertEqual(node, original)

    def test_hidden_advanced_outputs_follow_metadata_and_keep_connected_results(self):
        templates = {'bool': {'PinType.PinCategory':'"bool"'},
                     'advanced': {'PinType.PinCategory':'"real"', 'PinType.PinSubCategory':'"double"', 'bAdvancedView':'True'}}
        node = {'id':'break', 'kind':'call', 'operation':'BreakHitResult',
                'properties':{'AdvancedPinDisplay':'Hidden'},
                'pins':{**{'out:'+name:{'type':'bool'} for name in ('bBlockingHit','bInitialOverlap')},
                        **{'out:'+name:{'type':'advanced'} for name in ('Time','ObjectWithoutDefault','ConnectedAdvanced')}},
                'defaults':{'out:Time':'0.0','out:ConnectedAdvanced':'0.0'}}
        doc = {'schema':2,'pinTemplates':templates,'nodes':[node,{'id':'sink','kind':'FunctionResult',
               'pins':{'in:'+name:{'type':node['pins']['out:'+name]['type']} for name in ('bBlockingHit','bInitialOverlap','ConnectedAdvanced')}}],
               'links':[{'from':'break.out:'+name,'to':'sink.in:'+name} for name in ('bBlockingHit','bInitialOverlap','ConnectedAdvanced')]}
        before = copy.deepcopy(doc)
        for mode in ('full','simplified','expressions'):
            for direction in ('TB','LR'):
                for expanded in (False,True):
                    doc['nodes'][0]['properties']['AdvancedPinDisplay']='Shown' if expanded else 'Hidden'
                    svg=ET.fromstring(render(doc,view=mode,direction=direction)[0])
                    card=svg.find('.//{*}g[@data-node-id="break"]')
                    text='\n'.join(visible_text(row) for row in card.findall('{*}text'))
                    self.assertIn('bBlockingHit',text);self.assertIn('bInitialOverlap',text)
                    self.assertIn('ConnectedAdvanced',text)
                    self.assertEqual('Output: Time' in text,expanded)
                    self.assertEqual('Output: ObjectWithoutDefault' in text,expanded)
                    self.assertIn('out:Time',card.find('{*}title').text)
        doc['nodes'][0]['properties']['AdvancedPinDisplay']='Hidden'
        self.assertEqual(doc,before)

    def test_unreachable_exec_exit_is_explicit_and_warns_about_results(self):
        for kind, flags in [('Tunnel',{'bCanHaveInputs':'True'}),('FunctionResult',{})]:
            for has_exec in (False,True):
                for wired_exec in (False,True):
                    for data in (False,True):
                        if wired_exec and not has_exec:continue
                        pins={}
                        if has_exec:pins['in:then']={'type':'exec'}
                        if data:pins['in:Value']={'type':'number'}
                        doc={'schema':2,'pinTemplates':{'exec':{'PinType.PinCategory':'"exec"'},
                             'number':{'PinType.PinCategory':'"real"','PinType.PinSubCategory':'"double"'}},
                             'nodes':[{'id':'entry','kind':'FunctionEntry','pins':{'out:then':{'type':'exec'},'out:Value':{'type':'number'}}},
                                      {'id':'exit','kind':kind,'properties':flags,'pins':pins}],
                             'links':([{'from':'entry.out:then','to':'exit.in:then'}] if wired_exec else [])+
                                     ([{'from':'entry.out:Value','to':'exit.in:Value'}] if data else [])}
                        original=copy.deepcopy(doc)
                        for view in ('full','simplified','expressions'):
                            for direction in ('TB','LR'):
                                svg=ET.fromstring(render(doc,view=view,direction=direction)[0])
                                rows=svg.find('.//{*}g[@data-node-id="exit"]').findall('{*}text')
                                text='\n'.join(visible_text(r) for r in rows)
                                never=kind=='Tunnel' and not wired_exec
                                self.assertEqual('Graph Never Continues' in text,never)
                                if never:
                                    self.assertEqual(svg.find('.//{*}g[@data-node-id="exit"]/{*}rect').get('fill'), '#f7e9d7')
                                self.assertEqual('Warning: result outputs' in text,never and data)
                                if data:self.assertIn('Output: Value (double)',text)
                        self.assertEqual(doc,original)

    def test_pinless_exit_uses_graph_execution_context_and_review_snapshot(self):
        doc = {'schema': 2, 'pinTemplates': {'exec': {'PinType.PinCategory': '"exec"'}},
               'nodes': [{'id': 'entry', 'kind': 'Tunnel', 'properties': {'bCanHaveOutputs': 'True'},
                          'pins': {'out:exec': {'type': 'exec'}}},
                         {'id': 'exit', 'kind': 'Tunnel', 'properties': {'bCanHaveInputs': 'True'}, 'pins': {}}],
               'links': []}
        pure = copy.deepcopy(doc)
        pure['nodes'][0]['pins'] = {}
        for view in ('full', 'simplified', 'expressions'):
            for direction in ('TB', 'LR'):
                for source, never in ((doc, True), (pure, False)):
                    svg = ET.fromstring(render(source, view=view, direction=direction)[0])
                    card = svg.find('.//{*}g[@data-node-id="exit"]')
                    self.assertEqual('Graph Never Continues' in ''.join(visible_text(t) for t in card.findall('{*}text')), never)
                    self.assertEqual(card.find('{*}rect').get('fill'), '#f7e9d7' if never else '#e8edf4')
        # A removed execution entry must not turn the current pure exit into an action.
        current = copy.deepcopy(pure)
        current['nodes'] = current['nodes'][1:]
        svg = ET.fromstring(render(current, review={'removed': ['entry']}, before=doc)[0])
        self.assertEqual(svg.find('.//{*}g[@data-node-id="exit"]/{*}rect').get('fill'), '#e8edf4')

    def test_removed_execution_link_does_not_hide_terminal_exit(self):
        old = {'schema': 2, 'pinTemplates': {'exec': {'PinType.PinCategory': '"exec"'}},
               'nodes': [{'id': 'entry', 'kind': 'Tunnel', 'properties': {'bCanHaveOutputs': 'True'},
                          'pins': {'out:exec': {'type': 'exec'}}},
                         {'id': 'action', 'kind': 'call', 'pins': {'in:exec': {'type': 'exec'}, 'out:then': {'type': 'exec'}}},
                         {'id': 'exit', 'kind': 'Tunnel', 'properties': {'bCanHaveInputs': 'True'}, 'pins': {'in:then': {'type': 'exec'}}}],
               'links': [{'from': 'entry.out:exec', 'to': 'action.in:exec'}, {'from': 'action.out:then', 'to': 'exit.in:then'}]}
        current = copy.deepcopy(old)
        current['nodes'].pop(1)
        current['links'] = []
        svg = ET.fromstring(render(current, review={'removed': ['action']}, before=old)[0])
        card = svg.find('.//{*}g[@data-node-id="exit"]')
        self.assertIn('Graph Never Continues', ''.join(visible_text(t) for t in card.findall('{*}text')))

    @staticmethod
    def action_spacing_fixture():
        names = ['AltitudeLockActive', 'AltitudeDescentBrakingActiveWithLongWrappedName',
                 'VerticalVelocitySampleValid']
        return {'schema':2, 'pinTemplates':{'exec':{'PinType.PinCategory':'"exec"'},
                                           'bool':{'PinType.PinCategory':'"bool"'}},
                'nodes':[{'id':str(i),'kind':'setVariable','variable':name,
                          'pins':{'in:exec':{'type':'exec'},'out:then':{'type':'exec'},
                                  'in:'+name:{'type':'bool'},'out:Output_Get':{'type':'bool'}},
                          'defaults':{'in:'+name:'false','out:Output_Get':'false'}}
                         for i,name in enumerate(names)],
                'links':[{'from':str(i)+'.out:then','to':str(i+1)+'.in:exec'} for i in range(2)]}

    def test_folded_steps_are_spaced_as_units_with_compact_inputs_and_outputs(self):
        for status in (None, 'added', 'removed', 'changed'):
            doc = self.action_spacing_fixture()
            before = copy.deepcopy(doc)
            if status == 'added':
                before['nodes'], before['links'] = [], []
            elif status == 'removed':
                doc['nodes'], doc['links'] = [], []
            elif status == 'changed':
                for node in doc['nodes']:
                    node['defaults']['in:'+node['variable']] = 'true'
            source = copy.deepcopy(doc)
            for direction in ('TB','LR'):
                svg = ET.fromstring(render(doc, direction=direction,
                    review={status:['0','1','2']} if status else None, before=before)[0])
                card = svg.find('.//{*}g[@data-node-id="2"]')
                rows = card.findall('{*}text')
                self.assertIn('Action chain', visible_text(rows[0]))
                # The long second step heading wraps, but only its first row starts a section.
                second = next(i for i,r in enumerate(rows) if visible_text(r).startswith('2. '))
                self.assertFalse(visible_text(rows[second+1]).startswith('Input:'))
                for compact in (False, True):
                    shown = [r for r in rows if not compact or not r.get('data-unconnected-output')]
                    def position(r):
                        dy = float(re.search(r'--compact-dy:(-?\d+)px', r.get('style'))[1]) if compact else 0
                        return float(r.get('y')) + dy
                    for previous, current in zip(shown, shown[1:]):
                        gap = 8 if visible_text(current).startswith(('2. ', '3. ')) else 0
                        self.assertEqual(position(current)-position(previous), 19+gap)
                    box = next(n for n in json.loads(svg.get('data-layout'))['nodes'] if n['id']=='2')
                    self.assertEqual(box['compactH' if compact else 'h'], 28+19*len(shown)+16)
                self.assertEqual(doc, source)

    def test_input_output_gap_survives_hiding_first_unconnected_output(self):
        doc = {'schema':2, 'pinTemplates':{'number':{'PinType.PinCategory':'"real"',
                                                   'PinType.PinSubCategory':'"double"'}},
               'nodes':[{'id':'call','kind':'call','pins':{'in:A':{'type':'number'},
                         'out:Unused':{'type':'number'},'out:Used':{'type':'number'}},
                         'defaults':{'in:A':'1'},'comment':'After outputs'},
                        {'id':'sink','kind':'FunctionResult','pins':{'in:Value':{'type':'number'}}}],
               'links':[{'from':'call.out:Used','to':'sink.in:Value'}]}
        svg = ET.fromstring(render(doc, view='full')[0])
        rows = svg.find('.//{*}g[@data-node-id="call"]').findall('{*}text')
        visible = [r for r in rows if not r.get('data-unconnected-output')]
        def compact_y(row):
            return float(row.get('y')) + float(re.search(r'--compact-dy:(-?\d+)px', row.get('style'))[1])
        input_row = next(r for r in visible if visible_text(r).startswith('Input:'))
        output_row = next(r for r in visible if visible_text(r).startswith('Output:'))
        self.assertEqual(compact_y(output_row) - compact_y(input_row), 27)
        self.assertEqual(compact_y(visible[-1]) - compact_y(output_row), 19)
        layout = json.loads(svg.get('data-layout'))
        box = next(n for n in layout['nodes'] if n['id'] == 'call')
        self.assertEqual(box['compactH'], 28 + 19 * len(visible) + 8)

    def test_exit_signatures_include_named_results_and_stay_visible(self):
        templates = {'number': {'PinType.PinCategory': '"real"', 'PinType.PinSubCategory': '"double"'},
                     'bool': {'PinType.PinCategory': '"bool"'}, 'exec': {'PinType.PinCategory': '"exec"'},
                     'hidden': {'PinType.PinCategory': '"object"', 'bHidden': 'True'}}
        for kind, properties in [('Tunnel', {'bCanHaveInputs': 'True'}), ('FunctionResult', {})]:
            doc = {'schema': 2, 'pinTemplates': templates, 'nodes': [
                {'id': 'source', 'kind': 'getVariable', 'variable': 'Velocity', 'pins': {'out:Value': {'type': 'number'}}},
                {'id': 'exit', 'kind': kind, 'properties': properties,
                 'pins': {'in:exec': {'type': 'exec'}, 'in:Value': {'type': 'number', 'name': 'CorrectedVelocity'},
                          'in:Continue': {'type': 'bool'}, 'in:hidden': {'type': 'hidden'}}}],
                'links': [{'from': 'source.out:Value', 'to': 'exit.in:Value'}]}
            original = copy.deepcopy(doc)
            for view in ('full', 'simplified'):
                svg = ET.fromstring(render(doc, view=view)[0])
                rows = svg.find('.//{*}g[@data-node-id="exit"]').findall('{*}text')
                signatures = [r for r in rows if (visible_text(r) or '').startswith('Output:')]
                self.assertEqual([visible_text(r) for r in signatures],
                                 ['Output: CorrectedVelocity (double)', 'Output: Continue (bool)'])
                self.assertTrue(all(r.get('data-unconnected-output') is None for r in signatures))
            self.assertEqual(original, doc)

    def test_exit_review_distinguishes_result_types(self):
        for kind, properties in [('Tunnel', {'bCanHaveInputs': 'True'}), ('FunctionResult', {})]:
            old = {'schema': 2, 'pinTemplates': {'int': {'PinType.PinCategory': '"int"'},
                                               'bool': {'PinType.PinCategory': '"bool"'}},
                   'nodes': [{'id': 'exit', 'kind': kind, 'properties': properties,
                              'pins': {'in:Count': {'type': 'int'}, 'in:Ready': {'type': 'bool'}}}], 'links': []}
            new = copy.deepcopy(old)
            new['nodes'][0]['pins']['in:Count']['type'] = 'bool'
            for view in ('full', 'simplified'):
                svg = ET.fromstring(render(new, view=view, review={'changed': ['exit']}, before=old)[0])
                rows = svg.find('.//{*}g[@data-node-id="exit"]').findall('{*}text')
                self.assertEqual([visible_text(r) for r in rows if r.get('class') == 'review-changed-line'],
                                 ['Output: Count (bool)'])
                self.assertIn('Output: Ready (bool)', [visible_text(r) for r in rows])

    def test_text_pin_defaults_show_source_text_without_changing_localization(self):
        examples = [
            ('NSLOCTEXT("", "key", "Сбросить наклон")', 'Сбросить наклон'),
            ('LOCTEXT("key", "Reset pitch")', 'Reset pitch'),
            ('INVTEXT("comma, (brackets), \\"quote\\" and \\nline")', 'comma, (brackets), "quote" and \nline'),
            ('NSLOCTEXT("ns", "key", "")', ''),
            ('"Plain text"', 'Plain text'),
            ('', ''),
            ('LOCTABLE("Table", "Key")', 'LOCTABLE("Table", "Key")'),
            ('NSLOCTEXT("broken")', 'NSLOCTEXT("broken")'),
            ('INVTEXT("unterminated)', 'INVTEXT("unterminated)'),
        ]
        for raw, expected in examples:
            with self.subTest(raw=raw):
                node = {'id': 'select', 'kind': 'call', 'operation': 'SelectText',
                        'pins': {'in:A': {'DefaultTextValue': raw}}}
                original = copy.deepcopy(node)
                lines = node_lines(node, set(), wrap=False)
                self.assertIn('Input: A = ' + json.dumps(expected, ensure_ascii=False), lines)
                for view in ('full', 'simplified'):
                    svg = ET.fromstring(render({'schema': 2, 'nodes': [node], 'links': []}, view=view)[0])
                    details = json.loads(svg.find('.//{*}g[@data-node-id="select"]/{*}title').text)
                    self.assertEqual(details['pins']['in:A']['DefaultTextValue'], raw)
                self.assertEqual(node, original)

    def test_text_defaults_respect_connected_and_ignored_inputs(self):
        node = {'id': 'select', 'kind': 'call', 'operation': 'SelectText',
                'defaults': {'in:A': 'obsolete scalar'},
                'pins': {'in:A': {'DefaultTextValue': 'INVTEXT("Visible")'},
                         'in:B': {'DefaultTextValue': 'INVTEXT("Connected")'},
                         'in:C': {'type': 'ignored', 'DefaultTextValue': 'INVTEXT("Ignored")'},
                         'out:result': {'DefaultTextValue': 'INVTEXT("Not an input")'}}}
        lines = node_lines(node, {'B'}, pin_templates={'ignored': {'bDefaultValueIsIgnored': 'True'}}, wrap=False)
        self.assertEqual([line for line in lines if line.startswith('Input:')], ['Input: A = "Visible"'])

    def test_localized_input_review_marks_only_changed_text(self):
        old = {'schema': 2, 'nodes': [{'id': 'select', 'kind': 'call', 'operation': 'SelectText',
                'pins': {'in:A': {'DefaultTextValue': 'NSLOCTEXT("ns", "a", "Old")'},
                         'in:B': {'DefaultTextValue': 'NSLOCTEXT("ns", "b", "Same")'}}}], 'links': []}
        new = copy.deepcopy(old)
        new['nodes'][0]['pins']['in:A']['DefaultTextValue'] = 'NSLOCTEXT("ns", "a", "New")'
        for view in ('full', 'simplified'):
            svg = ET.fromstring(render(new, view=view, review={'changed': ['select']}, before=old)[0])
            rows = svg.find('.//{*}g[@data-node-id="select"]').findall('{*}text')
            self.assertEqual([visible_text(row) for row in rows if row.get('class') == 'review-changed-line'],
                             ['Input: A = "New"'])
            self.assertIn('Input: B = "Same"', [visible_text(row) for row in rows])

    def test_entry_parameter_review_marks_only_the_changed_parameter(self):
        old = {'schema': 2, 'pinTemplates': {'int': {'PinType.PinCategory': '"int"'},
                                            'bool': {'PinType.PinCategory': '"bool"'}},
               'nodes': [{'id': 'entry', 'kind': 'Tunnel', 'properties': {'bCanHaveOutputs': 'True'},
                          'pins': {'out:Count': {'type': 'int'}, 'out:Enabled': {'type': 'bool'}}}],
               'links': []}
        new = copy.deepcopy(old)
        new['nodes'][0]['pins']['out:Count']['type'] = 'bool'
        for view in ('full', 'simplified'):
            svg = ET.fromstring(render(new, view=view, review={'changed': ['entry']}, before=old)[0])
            rows = svg.find('.//{*}g[@data-node-id="entry"]').findall('{*}text')
            changed = [visible_text(r) for r in rows if r.get('class') == 'review-changed-line']
            self.assertEqual(changed, ['Parameter: Count (bool)'])
            self.assertIn('Graph Entry', [visible_text(r) for r in rows])
            parameters = [r for r in rows if (visible_text(r) or '').startswith('Parameter:')]
            self.assertEqual(len(parameters), 2)
            self.assertTrue(all(r.get('data-unconnected-output') is None for r in parameters))

    def test_asset_reference_uses_pin_site_and_role_in_both_views(self):
        document = {'schema': 1, 'asset': '/Game/Test', 'nodes': [dict(id='spawn', kind='call', operation='Spawn',
            pins={'in:Class': {'DefaultObject': '/Game/Gyro.Gyro_C'}})], 'links': []}
        original = copy.deepcopy(document)
        context = {'/Game/Gyro': dict(stub=True, href='../index.html#asset-001')}
        for view in ('full', 'simplified', 'expressions'):
            svg = render(document, view=view, asset_context=context)[0]
            root = ET.fromstring(svg)
            links = root.findall('.//{http://www.w3.org/2000/svg}a')
            self.assertTrue(links)
            self.assertEqual('../index.html#asset-001', links[0].get('href'))
            self.assertIn('in:Class', svg)
            self.assertIn('[STUB]', svg)
            self.assertIn('/Game/Gyro.Gyro_C', svg)
        self.assertEqual(original, document)

    def test_literal_asset_link_stays_on_its_input_inside_chain(self):
        target = '/Game/Blueprints/DamageTypes/BP_DamageTypePhysicalForce.BP_DamageTypePhysicalForce_C'
        document = {'schema': 1, 'asset': '/Game/Test', 'pinTemplates': {
            'string': {'PinType.PinCategory': '"string"'},
            'path': {'PinType.PinCategory': '"struct"'},
            'class': {'PinType.PinCategory': '"softclass"'}}, 'nodes': [
                dict(id='K2Node_CallFunction_0', kind='call', operation='MakeSoftClassPath',
                     properties={'bDefaultsToPureFunc': 'True'}, defaults={'in:PathString': target},
                     pins={'in:PathString': {'type': 'string'}, 'out:SoftClassPath': {'type': 'path'}}),
                dict(id='K2Node_CallFunction_1', kind='call', operation='ToSoftClassReference',
                     properties={'bDefaultsToPureFunc': 'True'},
                     pins={'in:SoftClassPath': {'type': 'path'}, 'out:ReturnValue': {'type': 'class'}})],
            'links': [{'from': 'K2Node_CallFunction_0.out:SoftClassPath',
                       'to': 'K2Node_CallFunction_1.in:SoftClassPath'}]}
        context = {target.split('.')[0]: dict(stub=True, href='../index.html#asset-001')}
        for field in ('defaults', 'arguments'):
            source = copy.deepcopy(document)
            source['nodes'][0][field] = source['nodes'][0].pop('defaults')
            original = copy.deepcopy(source)
            for view in ('simplified', 'full', 'expressions'):
                for direction in ('TB', 'LR'):
                    with self.subTest(field=field, view=view, direction=direction):
                        svg = ET.fromstring(render(source, view=view, direction=direction, asset_context=context)[0])
                        links = svg.findall('.//{*}a[@class="asset-reference"]')
                        self.assertTrue(links)
                        self.assertTrue(all(a.get('href') == '../index.html#asset-001' for a in links))
                        linked = ''.join(visible_text(a.find('{*}text')) for a in links)
                        self.assertIn('Input: PathString = ', linked)
                        self.assertIn(target, linked)
                        self.assertIn('[STUB]', linked)
                        labels = ''.join(visible_text(t) for t in svg.findall('.//{*}text'))
                        self.assertNotIn('K2Node_CallFunction_0 /', labels)
                        self.assertNotIn('in:PathString →', labels)
                        if view == 'simplified':
                            self.assertLess(labels.index('[STUB]'), labels.index('2.'))
            self.assertEqual(source, original)
        before = copy.deepcopy(document)
        before['nodes'][0]['defaults']['in:PathString'] = '/Game/Old.Old_C'
        svg = ET.fromstring(render(document, before=before,
            review={'changed': ['K2Node_CallFunction_0']}, asset_context=context)[0])
        row = svg.find('.//{*}a[@class="asset-reference"]/{*}text')
        self.assertEqual(row.get('class'), 'review-changed-line')
        self.assertIn('Previously:', row.find('{*}title').text)

    def test_typed_asset_input_keeps_link_and_role_in_its_folded_step(self):
        target = '/Game/Containers/BP_Inventory_PlayerBox_Large.BP_Inventory_PlayerBox_Large_C'
        raw = '"/Script/Engine.BlueprintGeneratedClass\'' + target + '\'"'
        document = {'schema': 1, 'asset': '/Game/Test', 'pinTemplates': {
            'value': {'PinType.PinCategory': '"class"'},
            'bool': {'PinType.PinCategory': '"bool"'}}, 'nodes': [
                dict(id='GetClass', kind='call', operation='GetObjectClass',
                     properties={'bDefaultsToPureFunc': 'True'}, pins={'out:result': {'type': 'value'}}),
                dict(id='ExactClass', kind='call', operation='EqualEqual_ClassClass',
                     properties={'bDefaultsToPureFunc': 'True'},
                     pins={'in:left': {'type': 'value'}, 'in:right': {'type': 'value', 'DefaultObject': raw},
                           'out:result': {'type': 'bool'}})],
            'links': [{'from': 'GetClass.out:result', 'to': 'ExactClass.in:left'}]}
        for category in ('class', 'object'):
            for in_template in (False, True):
                source = copy.deepcopy(document)
                source['pinTemplates']['value']['PinType.PinCategory'] = json.dumps(category)
                if in_template:
                    source['pinTemplates']['literal'] = dict(source['pinTemplates']['value'], DefaultObject=raw)
                    source['nodes'][1]['pins']['in:right'] = {'type': 'literal'}
                original = copy.deepcopy(source)
                for role in ({}, {'stub': True}, {'missing': True}):
                    context = {target.split('.')[0]: dict(role, href='../index.html#asset-001')}
                    for view in ('simplified', 'full', 'expressions'):
                        for direction in ('TB', 'LR'):
                            with self.subTest(category=category, template=in_template, role=role, view=view, direction=direction):
                                svg = ET.fromstring(render(source, view=view, direction=direction, asset_context=context)[0])
                                links = svg.findall('.//{*}a[@class="asset-reference"]')
                                self.assertTrue(links)
                                self.assertTrue(all(a.get('href') == '../index.html#asset-001' for a in links))
                                rows = [visible_text(a.find('{*}text')) for a in links]
                                linked = ' '.join(rows)
                                self.assertEqual(linked.count('Input: right = '), 1)
                                self.assertIn('BP Inventory Player Box Large', linked)
                                self.assertEqual(linked.count('[STUB]'), int('stub' in role))
                                self.assertEqual(linked.count('[not in project]'), int('missing' in role))
                                for a in links:
                                    self.assertIn(target, ''.join(a.itertext()))
                                labels = ' '.join(visible_text(t) for t in svg.findall('.//{*}text'))
                                self.assertNotIn('ExactClass /', labels)
                                self.assertNotIn('in:right', labels)
                                self.assertNotIn('→', linked)
                                self.assertLess(labels.index('Input: right'), labels.index('Output: bool'))
                                if view == 'simplified':
                                    self.assertLess(labels.index('2.'), labels.index('Input: right'))
                self.assertEqual(source, original)
        # Renaming only the package must still highlight a changed input.
        before = copy.deepcopy(document)
        before['nodes'][1]['pins']['in:right']['DefaultObject'] = raw.replace('/Game/Containers/', '/Game/Old/')
        for view in ('simplified', 'full', 'expressions'):
            svg = ET.fromstring(render(document, before=before, view=view,
                review={'changed': ['ExactClass']}, asset_context={target.split('.')[0]: {'href': '#asset'}})[0])
            row = svg.find('.//{*}a[@class="asset-reference"]/{*}text')
            self.assertEqual(row.get('class'), 'review-changed-line')
            self.assertIn('/Game/Old/', row.find('{*}title').text)

    def test_typed_input_presentation_keeps_implicit_library_target_hidden(self):
        target = '/Game/BFL_Test.Default__BFL_Test_C'
        document = {'schema': 1, 'asset': '/Game/Test', 'pinTemplates': {
            'hidden': {'PinType.PinCategory': '"object"', 'bHidden': 'True'}},
            'nodes': [dict(id='Call', kind='call', properties={
                'FunctionReference': '(MemberParent="/Game/BFL_Test.BFL_Test_C",MemberName="Check")'},
                pins={'in:target': {'type': 'hidden', 'name': 'self', 'DefaultObject': target}})], 'links': []}
        for view in ('simplified', 'full', 'expressions'):
            svg = ET.fromstring(render(document, view=view)[0])
            labels = ' '.join(visible_text(t) for t in svg.findall('.//{*}text'))
            self.assertNotIn('Input: target', labels)
            self.assertNotIn('Default__BFL_Test_C', labels)

    def test_getter_chain_keeps_type_references_in_details_only(self):
        rule = '/Game/Settings/BP_Rule.BP_Rule_C'
        document = {'schema': 1, 'asset': '/Game/Test', 'pinTemplates': {
            'rule': {'PinType.PinCategory': '"object"', 'PinType.PinSubCategoryObject': rule},
            'string': {'PinType.PinCategory': '"string"'}}, 'nodes': [
                dict(id='ReadRule', kind='getVariable', variable='Rule',
                     pins={'out:Rule': {'type': 'rule'}}),
                dict(id='ReadSocketName', kind='getVariable', variable='SocketName',
                     properties={'VariableReference': f'(MemberParent="{rule}",MemberName="SocketName")'},
                     pins={'in:target': {'type': 'rule'}, 'out:SocketName': {'type': 'string'}}),
                dict(id='consumer', kind='call', operation='Consume',
                     pins={'in:value': {'type': 'string'}})], 'links': [
                         {'from': 'ReadRule.out:Rule', 'to': 'ReadSocketName.in:target'},
                         {'from': 'ReadSocketName.out:SocketName', 'to': 'consumer.in:value'}]}
        original = copy.deepcopy(document)
        for view in ('simplified', 'expressions', 'full'):
            with self.subTest(view=view):
                svg = ET.fromstring(render(document, view=view)[0])
                labels = ' '.join(visible_text(t) for t in svg.findall('.//{*}text'))
                self.assertNotIn('PinType.PinSubCategoryObject', labels)
                self.assertNotIn('VariableReference', labels)
                card = svg.find('.//{*}g[@data-node-id="ReadSocketName"]')
                details = json.loads(card.find('{*}title').text)
                parts = details.get('_foldedNodes', [details])
                read = next(n for n in parts if n['id'] == 'ReadSocketName')
                self.assertIn({'field': 'pins / in:target / PinType.PinSubCategoryObject',
                               'target': rule}, read['_typeReferences'])
                if view == 'simplified':
                    self.assertIn('Data chain', labels)
                    self.assertIn('1. Get Rule', labels)
                    self.assertIn('2. Get Socket Name', labels)
                    self.assertIn('Output: string', labels)
                    self.assertEqual(details['_foldedLinks'],
                                     [['ReadRule', 'Rule', 'ReadSocketName', 'target', False]])
        # Review Details must resolve each snapshot with its own template types.
        old = copy.deepcopy(document)
        old['pinTemplates']['rule']['PinType.PinSubCategoryObject'] = '/Game/Old.Old_C'
        svg = ET.fromstring(render(document, review={'changed': ['ReadRule']}, before=old)[0])
        details = json.loads(svg.find('.//{*}g[@data-node-id="ReadRule"]/{*}title').text)
        self.assertEqual(details['Before']['node']['_typeReferences'][0]['target'], '/Game/Old.Old_C')
        self.assertEqual(details['After']['node']['_typeReferences'][0]['target'], rule)
        self.assertEqual(document, original)

    def test_entry_signature_hides_duplicate_type_but_preserves_custom_default_reference(self):
        target = '/Game/UI/WBP_Hud.WBP_Hud_C'
        chosen = '/Game/UI/DA_Theme.DA_Theme'
        custom = ('CustomProperties UserDefinedPin (PinName="Hud",'
                  f'PinType=(PinCategory="object",PinSubCategoryObject="{target}"),'
                  f'PinDefaultValue="{chosen}",DesiredPinDirection=EGPD_Output)')
        doc = {'schema': 1, 'pinTemplates': {'hud': {
            'PinType.PinCategory': '"object"', 'PinType.PinSubCategoryObject': target}},
            'nodes': [{'id': 'entry', 'kind': 'FunctionEntry',
                       'pins': {'out:Hud': {'type': 'hud'}}, 'custom': [custom]}], 'links': []}
        original = copy.deepcopy(doc)
        for view in ('simplified', 'full', 'expressions'):
            with self.subTest(view=view):
                svg = ET.fromstring(render(doc, view=view)[0])
                labels = ' '.join(visible_text(t) for t in svg.findall('.//{*}text'))
                self.assertIn('Parameter: Hud (WBP_Hud_C reference)', labels)
                self.assertNotIn('PinType', labels)
                self.assertNotIn('WBP_Hud.WBP_Hud_C', labels)
                self.assertIn('DA_Theme.DA_Theme', labels)
                details = json.loads(svg.find('.//{*}g[@data-node-id="entry"]/{*}title').text)
                self.assertEqual(details['custom'], [custom])
                self.assertIn({'field': 'custom / 0 / PinType', 'target': target}, details['_typeReferences'])
        self.assertEqual(doc, original)

    def test_folded_step_titles_wrap_once_at_body_width(self):
        templates = {'number': {'PinType.PinCategory': '"real"', 'PinType.PinSubCategory': '"double"'}}
        nodes = [{'id': 'read', 'kind': 'getVariable', 'variable': 'RailgunFullChargeEnergyKWh',
                  'pins': {'out:result': {'type': 'number'}}},
                 {'id': 'multiply', 'kind': 'call', 'operation': 'Multiply',
                  'properties': {'bDefaultsToPureFunc': 'True'},
                  'pins': {'in:value': {'type': 'number'}, 'out:result': {'type': 'number'}}}]
        edges = [('read', 'result', 'multiply', 'value', False)]
        folded, _, count = fold_data_chains(nodes, edges, edges, templates)
        self.assertEqual(count, 1)
        lines = node_lines(folded[0], set(), pin_templates=templates)
        self.assertIn('1. Get Railgun Full Charge Energy K Wh', lines)
        self.assertNotIn('Energy K Wh', lines)

    def test_control_and_event_nodes_do_not_gain_function_signatures(self):
        templates = {'exec': {'PinType.PinCategory': '"exec"'}, 'double': {'PinType.PinCategory': '"real"', 'PinType.PinSubCategory': '"double"'}}
        for kind in ('branch', 'sequence', 'event', 'EnhancedInputAction', 'FunctionEntry'):
            with self.subTest(kind=kind):
                node = {'id': 'n', 'kind': kind, 'pins': {'out:then': {'type': 'exec'}}}
                self.assertNotIn('No data outputs', node_lines(node, set(), pin_templates=templates))
                node['pins']['out:Value'] = {'type': 'double'}
                lines = node_lines(node, set(), pin_templates=templates)
                self.assertFalse(any(line.startswith('Output:') for line in lines))
                node['defaults'] = {'out:Value': '0.0'}
                lines = node_lines(node, set(), pin_templates=templates)
                if kind == 'FunctionEntry':
                    self.assertIn('Parameter: Value (double)', lines)
                    self.assertFalse(any(line.startswith('Output:') for line in lines))
                else:
                    self.assertIn('Output: Value = "0.0" (default; double)', lines)

    def test_all_unconnected_output_rows_compact_including_execution(self):
        doc = {'schema': 2, 'pinTemplates': {'exec': {'PinType.PinCategory': '"exec"'},
                                             'bool': {'PinType.PinCategory': '"bool"'}},
               'nodes': [{'id': 'n', 'kind': 'call', 'operation': 'Example',
                          'pins': {'out:result': {'type': 'bool'}, 'out:then': {'type': 'exec'}, 'out:else': {'type': 'exec'}}}],
               'links': []}
        root = ET.fromstring(render(doc, view='full')[0])
        rows = root.find('.//{*}g[@data-node-id="n"]').findall('{*}text')
        hidden = 0
        for row in rows:
            self.assertIn(f'--compact-dy:{-19 * hidden}px;', row.get('style'))
            if 'then —' in (visible_text(row) or '') or 'else —' in (visible_text(row) or ''):
                self.assertEqual(row.get('data-unconnected-output'), 'true')
            hidden += bool(row.get('data-unconnected-output'))
        self.assertEqual(hidden, 4)

    def test_connected_types_remain_and_all_unconnected_outputs_are_optional(self):
        templates = {'double': {'PinType.PinCategory': '"real"', 'PinType.PinSubCategory': '"double"'},
                     'exec': {'PinType.PinCategory': '"exec"'}, 'bool': {'PinType.PinCategory': '"bool"'},
                     'object': {'PinType.PinCategory': '"object"'}}
        read = {'id': 'read', 'kind': 'getVariable', 'variable': 'Pitch',
                'pins': {'out:Pitch': {'type': 'double'}}, 'defaults': {'out:Pitch': '0.0'}}
        action = {'id': 'input', 'kind': 'EnhancedInputAction',
                  'pins': {f'out:{p}': {'type': t} for p,t in
                           [('then','exec'), ('else','exec'), ('ActionValue','bool'), ('InputAction','object'), ('Unused','double')]},
                  'defaults': {'out:ActionValue': 'false', 'out:InputAction': 'IA_PrimaryAction'}}
        empty = {'id': 'empty', 'kind': 'call', 'pins': {'in:exec': {'type': 'exec'}}}
        doc = {'schema': 2, 'nodes': [read, action, empty, {'id': 'consumer', 'kind': 'branch'}],
               'pinTemplates': templates, 'links': [{'from':'read.out:Pitch', 'to':'consumer.in:value'}]}
        svg = ET.fromstring(render(doc, view='full')[0])
        getter = svg.find('.//{*}g[@data-node-id="read"]')
        self.assertIn('Output: double', [visible_text(n) for n in getter.findall('{*}text')])
        self.assertFalse(getter.findall('{*}text[@data-unconnected-output="true"]'))
        event = svg.find('.//{*}g[@data-node-id="input"]')
        always = ' '.join(visible_text(n) or '' for n in event.findall('{*}text') if not n.get('data-unconnected-output'))
        optional = ' '.join(visible_text(n) or '' for n in event.findall('{*}text[@data-unconnected-output="true"]'))
        for label in ('Branch: then — unconnected', 'Branch: else — unconnected', 'Output: ActionValue = "false"', 'Output: InputAction = "IA_PrimaryAction"', '(default;'):
            self.assertIn(label, optional)
        self.assertIn('Output: Unused — unconnected', optional)
        self.assertNotIn('ActionValue — unconnected', always + optional)
        self.assertNotIn('No data outputs', ''.join(svg.itertext()))
        unconnected_getter = node_lines(read, set(), pin_templates=templates)
        self.assertTrue(all(line.unconnected_output for line in unconnected_getter if line.startswith('Output:')))
        ignored = copy.deepcopy(action)
        templates['bool']['bDefaultValueIsIgnored'] = 'True'
        lines = node_lines(ignored, set(), pin_templates=templates, connected_outputs={'InputAction'}, wrap=False)
        self.assertFalse(any(line.startswith('Output:') and ' = ' in line for line in lines))

    def test_data_moves_near_consumers_without_moving_execution(self):
        nodes = [{'id': f'a{i}', 'kind': 'call'} for i in range(8)]
        nodes += [{'id': name, 'kind': 'getVariable'} for name in ('value', 'shared', 'unused', 'upstream')]
        edges = [(f'a{i}', 'then', f'a{i+1}', 'exec', True) for i in range(7)]
        edges += [('value', 'result', 'a7', 'value', False),
                  ('upstream', 'result', 'value', 'input', False),
                  ('shared', 'result', 'a3', 'left', False),
                  ('shared', 'result', 'a6', 'right', False)]
        ranks = layers(nodes, edges)
        self.assertEqual([ranks[f'a{i}'] for i in range(8)], list(range(8)))
        self.assertEqual((ranks['upstream'], ranks['value'], ranks['shared'], ranks['unused']), (5, 6, 2, 0))
        self.assertTrue(all(ranks[a] < ranks[b] for a, _, b, _, _ in edges))

    def test_data_cycle_moves_together_but_unwired_execution_pin_stays(self):
        nodes = [{'id': f'a{i}', 'kind': 'call'} for i in range(5)]
        nodes += [{'id': 'x'}, {'id': 'y'}, {'id': 'action', 'pins': {'in:exec': {'type': 'exec'}}}]
        edges = [(f'a{i}', 'then', f'a{i+1}', 'exec', True) for i in range(4)]
        edges += [('x', 'result', 'y', 'input', False), ('y', 'result', 'x', 'input', False),
                  ('y', 'result', 'a4', 'value', False), ('action', 'result', 'a4', 'other', False)]
        ranks = layers(nodes, edges, {'exec': {'PinType.PinCategory': '"exec"'}})
        self.assertEqual((ranks['x'], ranks['y'], ranks['action'], ranks['a4']), (3, 3, 0, 4))

    def test_deep_dependency_chains_and_cycles_do_not_use_recursion(self):
        nodes = [{'id': str(i)} for i in range(5000)]
        edges = [(str(i), 'then', str(i+1), 'exec', True) for i in range(4999)]
        self.assertEqual(layers(nodes, edges), {str(i): i for i in range(5000)})
        # The return edge must not flatten the forward body or its outgoing tail.
        edges.append(('4998', 'then', '0', 'exec', True))
        ranks = layers(nodes, edges)
        self.assertTrue(all(ranks[str(i)] < ranks[str(i+1)] for i in range(4999)))

    def test_render_and_review_allow_more_than_500_nodes(self):
        document = {'schema': 1, 'nodes': [{'id': f'n{i}', 'kind': 'call'} for i in range(600)], 'links': []}
        self.assertEqual(render(document, view='full')[2], 600)
        before = copy.deepcopy(document)
        before['nodes'].append({'id': 'removed', 'kind': 'call'})
        self.assertEqual(render(document, view='full', review={'removed': ['removed']}, before=before)[2], 601)

    def setUp(self):
        self.example = json.loads((ROOT / 'Examples/division.json').read_text())

    def test_parent_order_and_data_before_execution_ports(self):
        # IDs and cross-branch data deliberately disagree with execution order.
        pairs = [('root.then', 'zLeft.exec'), ('root.else', 'aRight.exec'),
                 ('zLeft.then', 'aChild.exec'), ('aRight.then', 'zChild.exec'),
                 ('zLeft.result', 'zChild.value'), ('aRight.result', 'aChild.value')]
        document = {'schema': 1, 'nodes': [{'id': name, 'kind': 'branch' if name == 'root' else 'call'}
                    for name in ('root', 'zLeft', 'aRight', 'aChild', 'zChild')],
                    'links': [{'from': a, 'to': b} for a, b in pairs]}
        for direction, axis in [('TB', 'x'), ('LR', 'y')]:
            svg = ET.fromstring(render(document, view='full', direction=direction)[0])
            positions = {n.attrib['data-node-id']: float(n.find('{*}rect').attrib[axis])
                         for n in svg.findall('.//{*}g[@class="graph-node"]')}
            self.assertLess(positions['zLeft'], positions['aRight'])
            self.assertLess(positions['aChild'], positions['zChild'])
            incoming, outgoing = {}, {}
            for edge in svg.findall('.//{*}g[@class="graph-edge"]'):
                path = edge.find('{*}path')
                numbers = list(map(float, re.findall(r'-?\d+(?:\.\d+)?', path.attrib['d'])))
                is_data = 'stroke-dasharray' in path.attrib
                outgoing.setdefault(edge.attrib['data-source'], {})[is_data] = numbers[0 if axis == 'x' else 1]
                incoming.setdefault(edge.attrib['data-target'], {})[is_data] = numbers[-2 if axis == 'x' else -1]
            for ports in [*incoming.values(), *outgoing.values()]:
                if len(ports) == 2:
                    self.assertLess(ports[True], ports[False])

    def test_native_call_label_shows_return_type_and_keeps_identity_in_tooltip(self):
        node = {'id': 'K2Node_CallFunction_1', 'kind': 'call',
                'properties': {'FunctionReference': '(MemberName="GetParentActor",bSelfContext=True)'},
                'pins': {'out:result': {'type': 'actor', 'name': 'ReturnValue'},
                         'out:then': {'type': 'exec'}}}
        templates = {'actor': {'PinType.PinCategory': '"object"',
                              'PinType.PinSubCategoryObject': '"/Script/CoreUObject.Class\'/Script/Engine.Actor\'"'},
                     'exec': {'PinType.PinCategory': '"exec"'}}
        self.assertEqual(node_lines(node, set(), pin_templates=templates),
                         ['Get Parent Actor', 'Output: Actor reference'])
        document = {'schema': 2, 'nodes': [node], 'links': [], 'pinTemplates': templates}
        original = copy.deepcopy(document)
        svg = ET.fromstring(render(document)[0])
        texts = [visible_text(n) for n in svg.findall('.//{*}g[@class="graph-node"]/{*}text')]
        self.assertNotIn(node['id'], texts)
        self.assertIn(node['id'], svg.find('.//{*}g[@class="graph-node"]/{*}title').text)
        self.assertEqual(document, original)

    def test_signature_labels_preserve_named_outputs_containers_and_unknown_types(self):
        templates = {'bool': {'PinType.PinCategory': '"bool"'}, 'exec': {'PinType.PinCategory': '"exec"'}}
        node = {'id': 'ReadSettings', 'kind': 'call', 'operation': 'ReadSettings',
                'pins': {'out:Success': {'type': 'bool'}, 'out:then': {'type': 'exec'}}}
        self.assertIn('Output: Success — bool', node_lines(node, set(), pin_templates=templates))
        del node['pins']['out:Success']
        self.assertNotIn('No data outputs', node_lines(node, set(), pin_templates=templates))
        node['pins']['out:result'] = {'type': 'missing'}
        self.assertIn('Output: unknown', node_lines(node, set(), pin_templates=templates))
        del node['pins']
        self.assertFalse(any(line.startswith('Output:') for line in node_lines(node, set())))
        self.assertEqual(pin_type_label({'PinType.PinCategory': '"real"', 'PinType.PinSubCategory': '"double"',
                                        'PinType.ContainerType': 'Array'}), 'array<double>')
        self.assertEqual(pin_type_label({'PinType.PinCategory': '"name"', 'PinType.ContainerType': 'Map',
                                        'PinType.PinValueType': '(TerminalCategory="bool")'}), 'map<name, bool>')

    def test_four_views_are_deterministic_and_do_not_modify_source(self):
        original = copy.deepcopy(self.example)
        for view in ('simplified', 'full'):
            for direction in ('TB', 'LR'):
                first = render(self.example, view=view, direction=direction)
                self.assertEqual(first, render(self.example, view=view, direction=direction))
                ET.fromstring(first[0])
                self.assertEqual(first[2:], (4, 3))
        self.assertEqual(self.example, original)

    def test_self_and_disabled_nodes_keep_authored_topology(self):
        document = {'schema': 1, 'nodes': [
            {'id': 'start', 'kind': 'event'},
            {'id': 'off', 'kind': 'sequence', 'enabled': False},
            {'id': 'self', 'kind': 'self'},
            {'id': 'self.result', 'kind': 'getVariable', 'variable': 'Result'},
        ], 'links': [
            {'from': 'start.then', 'to': 'off.exec'},
            {'from': 'off.then', 'to': 'self.result.exec'},
            {'from': 'self.result', 'to': 'self.result.target'},
        ]}
        for group in (False, True):
            for expressions in (False, True):
                result = render(document, group_chains=group, expressions=expressions)
                self.assertEqual(result[2:], (4, 3))
                self.assertIn('DISABLED', result[0])
                self.assertNotIn('(hidden)', result[0])
        document['links'].append({'from': 'off.then', 'to': 'missing.exec'})
        with self.assertRaisesRegex(ValueError, 'Unresolved'):
            render(document)

    def test_cycles_remain_visible_when_disabled(self):
        document = {'schema': 1, 'nodes': [{'id': 'loop', 'kind': 'sequence'}],
                    'links': [{'from': 'loop.then', 'to': 'loop.exec'}]}
        for direction in ('TB', 'LR'):
            result = render(document, direction=direction)
            ET.fromstring(result[0])
            self.assertEqual(result[2:], (1, 1))
        document['nodes'][0]['enabled'] = False
        self.assertEqual(render(document)[2:], (1, 1))

    def test_labels_are_escaped(self):
        self.example['graphs'][0]['body']['nodes'][0]['comment'] = '<script>alert("x")</script>'
        svg = render(self.example)[0]
        self.assertNotIn('<script>', svg)
        ET.fromstring(svg)

    def test_execution_colours_follow_pin_types_not_return_values(self):
        templates = {'exec': {'PinType.PinCategory': '"exec"'}, 'bool': {'PinType.PinCategory': '"bool"'}}
        nodes = [
            {'id': 'entry', 'kind': 'event', 'pins': {'out:Start': {'type': 'exec'}}},
            {'id': 'void', 'kind': 'call', 'pins': {'in:Go': {'type': 'exec'}}},
            {'id': 'returning', 'kind': 'call', 'pins': {'in:Go': {'type': 'exec'}, 'out:result': {'type': 'bool'}}},
            {'id': 'pure', 'kind': 'call', 'pins': {'out:then': {'type': 'bool'}}},
            {'id': 'value', 'kind': 'getVariable', 'pins': {'in:flag': {'type': 'bool'}}}]
        document = {'schema': 2, 'nodes': nodes, 'pinTemplates': templates, 'links': [
            {'from': 'entry.Start', 'to': 'void.Go'}, {'from': 'pure.then', 'to': 'value.flag'}]}
        svg = ET.fromstring(render(document)[0])
        fills = {n.attrib['data-node-id']: n.find('{*}rect').attrib['fill']
                 for n in svg.findall('.//{*}g[@class="graph-node"]')}
        self.assertEqual(fills, {'entry': '#dce9fc', 'void': '#f7e9d7', 'returning': '#f7e9d7',
                                 'pure': '#e8edf4', 'value': '#e8edf4'})
        strokes = {e.attrib['data-source']: e.find('{*}path').attrib['stroke']
                   for e in svg.findall('.//{*}g[@class="graph-edge"]')}
        self.assertEqual(strokes, {'entry': '#b36b13', 'pure': '#317b9b'})

    def test_action_labels_describe_native_node_roles_without_ids(self):
        cases = [
            ('CreateDelegate', {'SelectedFunctionName': '"HandleControllerChanged"'},
             ('Create callback', 'HandleControllerChanged', 'does not call it')),
            ('cast', {'TargetType': '"/Script/CoreUObject.Class\'/Script/Engine.Pawn\'"'},
             ('Cast to Pawn', 'Check type')),
            ('AddDelegate', {'DelegateReference': '(MemberName="ReceiveControllerChangedDelegate")'},
             ('Bind event handler', 'ReceiveControllerChangedDelegate')),
            ('RemoveDelegate', {'DelegateReference': '(MemberName="Changed")'},
             ('Unbind event handler', 'Changed')),
            ('MacroInstance', {'MacroGraphReference': '(MacroGraph="/Engine/Macros.Macros:ForEachLoop")'},
             ('Macro: For Each Loop',)),
            ('FunctionEntry', {'FunctionReference': '(MemberName="ReloadSettings")'},
             ('Function entry', 'ReloadSettings')),
        ]
        for kind, properties, expected in cases:
            with self.subTest(kind=kind):
                lines = ' '.join(node_lines({'id': 'technical_id', 'kind': kind, 'properties': properties}, set()))
                self.assertNotIn('technical_id', lines)
                for text in expected:
                    self.assertIn(text, lines)

    def test_output_defaults_are_not_presented_as_computed_values(self):
        node = {'id': 'sum', 'kind': 'call', 'operation': 'Add',
                'defaults': {'in:left': '0.0', 'in:right': '1.0', 'out:result': '0.0'}}
        original = copy.deepcopy(node)
        lines = node_lines(node, {'left'})
        self.assertIn('Input: right = "1.0"', lines)
        self.assertFalse(any('0.0' in line for line in lines))
        self.assertEqual(node, original)

    def test_unconnected_outputs_use_original_connections_and_do_not_invent_links(self):
        document = {'schema': 2, 'pinTemplates': {'exec': {'PinType.PinCategory': '"exec"'},
                                                'bool': {'PinType.PinCategory': '"bool"'}},
                    'nodes': [
                        {'id': 'seq', 'kind': 'sequence', 'pins': {'out:then0': {'type': 'exec'}, 'out:then1': {'type': 'exec'}}},
                        {'id': 'disabled', 'kind': 'call', 'enabled': False, 'pins': {'in:exec': {'type': 'exec'}}},
                        {'id': 'data', 'kind': 'call', 'pins': {'out:result': {'type': 'bool'}}}],
                    'links': [{'from': 'seq.out:then0', 'to': 'disabled.in:exec'}]}
        for view in ('simplified', 'full'):
            text, _, _, links = render(document, view=view)
            svg = ET.fromstring(text)
            seq = svg.find('.//{*}g[@data-node-id="seq"]')
            labels = [visible_text(n) for n in seq.findall('{*}text')]
            self.assertIn('Branch: then1 — unconnected', labels)
            self.assertNotIn('Branch: then0 — unconnected', labels)
            self.assertIn('Output: result — unconnected', [visible_text(n) for n in ET.fromstring(text).findall('.//{*}text')])
            self.assertEqual(links, 1)

    def test_input_parameters_precede_output_types(self):
        node = {'id': 'calculate', 'kind': 'call', 'operation': 'Calculate',
                'defaults': {'in:left': '3', 'in:right': '2', 'out:result': '0'},
                'pins': {'out:result': {'type': 'double', 'name': 'ReturnValue'}}}
        templates = {'double': {'PinType.PinCategory': '"real"', 'PinType.PinSubCategory': '"double"'}}
        lines = node_lines(node, set(), ['target ← Self (hidden)'], templates, connected_outputs={'result'})
        output_index = lines.index('Output: double')
        for label in ('Input: left = "3"', 'Input: right = "2"', 'Input: target ← Self (hidden)'):
            self.assertLess(lines.index(label), output_index)

    def test_input_prefix_applies_to_all_node_kinds_and_data_edge_labels(self):
        for kind in ('call', 'event', 'setVariable', 'getVariable', 'branch', 'sequence',
                     'cast', 'CreateDelegate', 'AddDelegate', 'FunctionEntry', 'FunctionResult', 'MacroInstance'):
            with self.subTest(kind=kind):
                lines = node_lines({'id': 'n', 'kind': kind, 'defaults': {'in:value': 'true'}}, set())
                self.assertIn('Input: value = "true"', lines)
        document = {'schema': 1, 'nodes': [{'id': 'a', 'kind': 'getVariable'}, {'id': 'b', 'kind': 'branch'}],
                    'links': [{'from': 'a.result', 'to': 'b.Condition'}]}
        svg = ET.fromstring(render(document)[0])
        edge = svg.find('.//{*}g[@class="graph-edge"]')
        self.assertIsNone(edge.find('{*}text'))
        self.assertIn('To: Condition', edge.find('{*}title').text)

    def test_every_execution_edge_has_source_label_and_data_is_hover_only(self):
        for view in ('simplified', 'full'):
            for direction in ('TB', 'LR'):
                svg = ET.fromstring(render(self.example, view=view, direction=direction)[0])
                for edge in svg.findall('.//{*}g[@class="graph-edge"]'):
                    line = edge.find('{*}path[@class="edge-line"]')
                    hit = edge.find('{*}path[@class="edge-hit"]')
                    self.assertEqual(hit.attrib['d'], line.attrib['d'])
                    self.assertEqual(hit.attrib['stroke-width'], '14')
                    self.assertEqual(hit.attrib['vector-effect'], 'non-scaling-stroke')
                    self.assertEqual(hit.attrib['pointer-events'], 'stroke')
                    self.assertNotIn('stroke-dasharray', hit.attrib)
                    self.assertNotIn('marker-end', hit.attrib)
                    if edge.attrib['data-source'] == 'divide':
                        self.assertIsNone(edge.find('{*}text'))
                        tooltip = edge.find('{*}title').text
                        self.assertIn('From: result', tooltip)
                        self.assertIn('To: value', tooltip)
                        self.assertEqual(tooltip.splitlines()[0], 'divide -> set.result')
                    else:
                        self.assertIsNotNone(edge.find('{*}text'))
                        self.assertIn(' -> ', edge.find('{*}title').text)

    def test_edge_output_type_comes_from_producing_pin_and_chain_step(self):
        templates = {'double': {'PinType.PinCategory': '"real"', 'PinType.PinSubCategory': '"double"'},
                     'bool': {'PinType.PinCategory': '"bool"'}}
        first = {'id': 'first', 'kind': 'call', 'pins': {'out:result': {'type': 'double'}}}
        last = {'id': 'last', 'kind': 'call', 'pins': {'out:result': {'type': 'bool'}}}
        group = dict(last, _foldedNodes=[first, last])
        self.assertEqual(edge_output_type(group, 'Step 1: result', templates), 'double')
        self.assertEqual(edge_output_type(group, 'Step 2: result', templates), 'bool')
        self.assertEqual(edge_output_type(group, 'result', templates), 'bool')
        self.assertIsNone(edge_output_type(group, 'missing', templates))
        self.assertIsNone(edge_output_type(group, 'Step 9: result', templates))
        sink = {'id': 'sink', 'kind': 'branch', 'pins': {'in:value': {'type': 'bool', 'name': 'Condition'}}}
        self.assertEqual(edge_pin_details(dict(last, _foldedNodes=[sink, last]), 'Step 1: value', 'in', templates),
                         ('sink', 'Condition', 'bool'))
        document = {'schema': 2, 'nodes': [first, sink],
                    'pinTemplates': templates, 'links': [{'from': 'first.out:result', 'to': 'sink.in:value'}]}
        for view in ('simplified', 'full'):
            edge = ET.fromstring(render(document, view=view)[0]).find('.//{*}g[@class="graph-edge"]')
            self.assertEqual(edge.find('{*}title').text,
                             'first -> sink\nFrom: result (double)\nTo: Condition (bool)')
        document['pinTemplates'] = {}
        edge = ET.fromstring(render(document)[0]).find('.//{*}g[@class="graph-edge"]')
        self.assertEqual(edge.find('{*}title').text.splitlines()[1], 'From: result')

    def test_terminal_execution_output_is_quiet_but_data_and_branch_outputs_remain(self):
        templates = {'exec': {'PinType.PinCategory': '"exec"'}, 'bool': {'PinType.PinCategory': '"bool"'}}
        node = {'id': 'call', 'kind': 'call', 'pins': {
            'out:then': {'type': 'exec'}, 'out:result': {'type': 'bool'}}}
        self.assertEqual(unconnected_outputs(node, set(), templates), ['result'])
        node['pins']['out:else'] = {'type': 'exec'}
        self.assertEqual(unconnected_outputs(node, {'then'}, templates), ['result', 'else'])
        self.assertEqual(unconnected_outputs({'kind': 'sequence', 'outputs': 1}, set(), {}), [])
        self.assertEqual(unconnected_outputs({'kind': 'sequence', 'outputs': 2}, {'then0'}, {}), ['then1'])

    def test_branch_choices_are_labelled_at_source_even_on_long_routes(self):
        document = {'schema': 1, 'nodes': [{'id': 'branch', 'kind': 'branch'},
                    {'id': 'near', 'kind': 'sequence'}, {'id': 'far', 'kind': 'sequence'}],
                    'links': [{'from': 'branch.then', 'to': 'near.exec'},
                              {'from': 'near.then', 'to': 'far.exec'},
                              {'from': 'branch.else', 'to': 'far.exec'}]}
        for direction in ('TB', 'LR'):
            svg = ET.fromstring(render(document, direction=direction)[0])
            rect = svg.find('.//{*}g[@data-node-id="branch"]/{*}rect')
            x, y, w, h = (float(rect.attrib[k]) for k in ('x', 'y', 'width', 'height'))
            labels = svg.findall('.//{*}g[@data-source="branch"]/{*}text')
            self.assertEqual({visible_text(n) for n in labels}, {'then', 'else'})
            for label in labels:
                self.assertNotIn('transform', label.attrib)
                lx, ly = float(label.attrib['x']), float(label.attrib['y'])
                if direction == 'TB':
                    self.assertTrue(x < lx < x+w)
                    self.assertEqual(ly, y+h+13)
                else:
                    self.assertEqual(lx, x+w+10)
                    self.assertTrue(y < ly < y+h)

    def test_branch_then_port_stays_first_when_destinations_are_reversed(self):
        document = {'schema': 1, 'nodes': [{'id': 'branch', 'kind': 'branch'},
                    {'id': 'a_else', 'kind': 'sequence'}, {'id': 'z_then', 'kind': 'sequence'}],
                    'links': [{'from': 'branch.then', 'to': 'z_then.exec'},
                              {'from': 'branch.else', 'to': 'a_else.exec'}]}
        for view in ('simplified', 'full'):
            for direction in ('TB', 'LR'):
                svg = ET.fromstring(render(document, view=view, direction=direction)[0])
                labels = {visible_text(n): n for n in svg.findall('.//{*}g[@data-source="branch"]/{*}text')}
                axis = 'x' if direction == 'TB' else 'y'
                self.assertLess(float(labels['then'].attrib[axis]), float(labels['else'].attrib[axis]))
                # Only source port placement changes, not the destination identity.
                then_edge = svg.find('.//{*}g[@data-target="z_then"]')
                self.assertEqual(then_edge.find('{*}text').text, 'then')

    def test_unary_chain_folding_preserves_originals_and_full_view(self):
        templates = {'bool': {'PinType.PinCategory': '"bool"'}}
        nodes = [{'id': 'read', 'kind': 'getVariable', 'variable': 'ResetActionWasActive'},
                 {'id': 'not', 'kind': 'call',
                  'properties': {'FunctionReference': '(MemberName="Not_PreBool")', 'bDefaultsToPureFunc': 'True'},
                  'pins': {'in:A': {'type': 'bool'}, 'out:result': {'type': 'bool', 'name': 'ReturnValue'}}},
                 {'id': 'sink', 'kind': 'branch'}]
        edges = [('read', 'value', 'not', 'A', False), ('not', 'result', 'sink', 'Condition', False)]
        original = copy.deepcopy(nodes)
        folded, links, count = fold_data_chains(nodes, edges, edges, templates)
        self.assertEqual((len(folded), len(links), count), (2, 1, 1))
        self.assertEqual(folded[0]['_expression'], 'NOT (ResetActionWasActive)')
        self.assertEqual(folded[0]['_foldedNodes'], original[:2])
        self.assertEqual(links, edges[1:])
        self.assertEqual(nodes, original)
        document = {'schema': 2, 'nodes': nodes, 'pinTemplates': templates,
                    'links': [{'from': 'read.value', 'to': 'not.A'}, {'from': 'not.result', 'to': 'sink.Condition'}]}
        self.assertEqual(render(document)[2:], (2, 1))
        self.assertEqual(render(document, view='full')[2:], (3, 2))
        self.assertIn('NOT', node_lines(nodes[1], set()))
        # Source fan-out, extra target dependencies and execution stay explicit.
        for extra in [('read', 'value', 'sink', 'Other', False),
                      ('hidden', 'value', 'not', 'target', False)]:
            self.assertEqual(fold_data_chains(nodes, edges, edges + [extra], templates)[2], 0)
        changed = [('read', 'value', 'not', 'A', True), edges[1]]
        self.assertEqual(fold_data_chains(nodes, changed, changed, templates)[2], 0)
        branched = edges + [('not', 'result', 'sink', 'Other', False)]
        self.assertEqual(len(fold_data_chains(nodes, branched, branched, templates)[1]), 2)
        nodes[1]['pins']['in:Other'] = {'type': 'bool'}
        self.assertNotIn('_expression', fold_data_chains(nodes, edges, edges, templates)[0][0])

    def test_pure_calls_fold_with_inputs_and_keep_all_boundary_connections(self):
        templates = {'data': {'PinType.PinCategory': '"bool"'}}
        def call(id, name):
            return {'id': id, 'kind': 'call', 'properties': {
                'FunctionReference': f'(MemberName="{name}")', 'bDefaultsToPureFunc': 'True'},
                'pins': {'in:value': {'type': 'data'}, 'out:result': {'type': 'data'}}}
        nodes = [{'id': 'input', 'kind': 'event'}, call('read', 'GetBoundActionValue'),
                 call('convert', 'Conv_InputActionValueToBool'), {'id': 'sink', 'kind': 'branch'}]
        nodes[1]['defaults'] = {'in:constant': 'true'}
        nodes[1]['pins']['in:constant'] = {'type': 'data'}
        edges = [('input', 'value', 'read', 'value', False),
                 ('read', 'result', 'convert', 'value', False),
                 ('convert', 'result', 'sink', 'Condition', False)]
        result, links, count = fold_data_chains(nodes, edges, edges, templates)
        self.assertEqual(count, 1)
        group = next(n for n in result if '_foldedNodes' in n)
        self.assertEqual([n['id'] for n in group['_foldedNodes']], ['read', 'convert'])
        self.assertIn('constant = "true"', ' '.join(node_lines(group, set())))
        self.assertEqual(links, [('input', 'value', 'convert', 'Step 1: value', False), edges[2]])
        self.assertEqual(group['_boundaryLinks'], [edges[0], edges[2]])
        # A closed data cycle has no eligible start; no link or node is lost.
        cycle = [('read', 'result', 'convert', 'value', False), ('convert', 'result', 'read', 'value', False)]
        self.assertEqual(fold_data_chains(nodes[1:3], cycle, cycle, templates)[2], 0)

    def test_action_chain_preserves_order_data_edges_and_all_ids(self):
        templates = {'exec': {'PinType.PinCategory': '"exec"'}, 'data': {'PinType.PinCategory': '"bool"'}}
        def action(id):
            return {'id': id, 'kind': 'call', 'operation': id,
                    'pins': {'in:exec': {'type': 'exec'}, 'out:then': {'type': 'exec'},
                             'in:value': {'type': 'data'}, 'in:target': {'type': 'data', 'name': 'self'},
                             'out:result': {'type': 'data'}},
                    'defaults': {'in:value': 'false'}}
        nodes = [{'id': 'event', 'kind': 'event'}, action('first'), action('second'),
                 {'id': 'consumer', 'kind': 'branch'}, {'id': 'value', 'kind': 'getVariable'}]
        nodes[1]['pins']['out:Unused'] = {'type': 'data'}
        edges = [('event', 'then', 'first', 'exec', True), ('first', 'then', 'second', 'exec', True),
                 ('second', 'then', 'consumer', 'exec', True),
                 ('first', 'result', 'consumer', 'Condition', False)]
        original = copy.deepcopy(nodes)
        result, links, count = fold_chains(nodes, edges, edges, templates, mode='action')
        self.assertEqual(count, 1)
        group = next(n for n in result if '_foldedNodes' in n)
        self.assertEqual([n['id'] for n in group['_foldedNodes']], ['first', 'second'])
        self.assertIn('Action chain', ' '.join(node_lines(group, set())))
        self.assertIn('Input: value = "false"', node_lines(group, set()))
        self.assertEqual(links, [edges[0][:2] + ('second', 'Step 1: exec', True), edges[2],
                               ('second', 'Step 1: result', 'consumer', 'Condition', False)])
        self.assertEqual(nodes, original)
        document = {'schema': 2, 'nodes': nodes, 'pinTemplates': templates, 'links': [
            {'from': a+'.out:'+p, 'to': b+'.in:'+q} for a,p,b,q,_ in edges]}
        svg = ET.fromstring(render(document)[0])
        composite = svg.find('.//{*}g[@data-node-id="second"]')
        self.assertEqual(json.loads(composite.attrib['data-node-ids']), ['first', 'second'])
        self.assertEqual(composite.find('{*}rect').attrib['fill'], '#f7e9d7')
        labels = [visible_text(n) for n in composite.findall('{*}text')]
        self.assertIn('Output: result — unconnected', labels)
        self.assertNotIn('Branch: then — unconnected', labels)
        self.assertLess(labels.index('Output: Unused — unconnected'), labels.index('2. second'))
        self.assertGreater(labels.index('Output: result — unconnected'), labels.index('2. second'))
        self.assertFalse(any('← Step ' in label for label in labels))
        self.assertEqual(labels.count('Input: value = "false"'), 2)
        optional = [visible_text(n) for n in composite.findall('{*}text[@data-unconnected-output="true"]')]
        self.assertIn('Output: Unused — unconnected', optional)
        self.assertIn('Output: result — unconnected', optional)
        self.assertIn('Output: bool', optional)
        self.assertNotIn('Input: value ← Step 1: result', optional)
        self.assertEqual(render(document, view='full')[2:], (5, 4))
        # Both external and internal wired data inputs keep actions separate.
        for source, target, pin in [('value', 'first', 'value'), ('value', 'second', 'value'),
                                    ('first', 'second', 'value'), ('value', 'second', 'target')]:
            wired = edges + [(source, 'result', target, pin, False)]
            self.assertEqual(fold_chains(nodes, wired, wired, templates, mode='action')[2], 0)
        # Explicit technical Self wiring is allowed only for the target/self pin.
        self_nodes = nodes + [{'id': 'self', 'kind': 'self'}]
        for pin, expected in [('target', 1), ('self', 1), ('value', 0)]:
            wired = edges + [('self', 'result', 'first', pin, False)]
            self.assertEqual(fold_chains(self_nodes, wired, wired, templates,
                                        mode='action', self_ids={'self'})[2], expected)
        self_doc = copy.deepcopy(document)
        self_doc['nodes'] = self_nodes
        self_doc['links'].append({'from': 'self.out:result', 'to': 'first.in:target'})
        self.assertEqual(render(self_doc)[2], 5)  # Self remains explicit, two actions folded.
        # Merges, multiple execution outputs (even unwired), and cycles are boundaries.
        merge = edges + [('event', 'then', 'second', 'exec', True)]
        self.assertEqual(fold_chains(nodes, merge, merge, templates, mode='action')[2], 0)
        nodes[1]['pins']['out:Failed'] = {'type': 'exec'}
        self.assertEqual(fold_chains(nodes, edges, edges, templates, mode='action')[2], 0)
        del nodes[1]['pins']['out:Failed']
        cycle = [('first', 'then', 'second', 'exec', True), ('second', 'then', 'first', 'exec', True)]
        self.assertEqual(fold_chains(nodes[1:3], cycle, cycle, templates, mode='action')[2], 0)

    def test_selection_metadata_preserves_exact_ids(self):
        special_id = 'node."<&'
        document = {'schema': 1, 'nodes': [
            {'id': special_id, 'kind': 'event'}, {'id': 'next', 'kind': 'sequence'}],
            'links': [{'from': special_id + '.then', 'to': 'next.exec'}]}
        svg = ET.fromstring(render(document)[0])
        nodes = svg.findall('.//{*}g[@class="graph-node"]')
        edges = svg.findall('.//{*}g[@class="graph-edge"]')
        self.assertEqual({n.attrib['data-node-id'] for n in nodes}, {special_id, 'next'})
        self.assertEqual([(e.attrib['data-source'], e.attrib['data-target']) for e in edges],
                         [(special_id, 'next')])

    def test_cli_outputs_all_variants_and_preserves_input(self):
        owner = ROOT.parents[1] / 'Tmp/BlueprintText/render-tests'
        owner.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='case-', dir=owner) as directory:
            self.assertEqual(Path(directory).resolve().parent, owner.resolve())
            source, output = Path(directory) / 'input.json', Path(directory) / 'graph.svg'
            source.write_text(json.dumps(self.example))
            before = source.read_bytes()
            result = subprocess.run([sys.executable, '-B', str(ROOT / 'render_graph.py'),
                                     str(source), '--output', str(output)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual((report['nodes'], report['links']), (4, 3))
            page = output.with_suffix('.html').read_text(encoding='utf-8')
            self.assertIn('<html lang="en">', page)
            self.assertNotRegex(page, r'[\u0400-\u04ff]')
            for view in ('simplified', 'full', 'expressions', 'combined'):
                for direction in ('TB', 'LR'):
                    self.assertIn(f'id="{view}-{direction}"', page)
            self.assertNotIn('<script src=', page)
            ET.parse(output)
            ET.parse(output.with_name('graph.full.svg'))
            self.assertEqual(source.read_bytes(), before)
            collision_source = Path(directory) / 'collision.html'
            collision_source.write_bytes(before)
            rejected = subprocess.run([sys.executable, '-B', str(ROOT / 'render_graph.py'),
                                       str(collision_source), '--output', str(collision_source.with_suffix('.svg'))],
                                      capture_output=True, text=True)
            self.assertEqual(rejected.returncode, 2)
            self.assertIn('must not overwrite', rejected.stderr)
            self.assertEqual(collision_source.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
