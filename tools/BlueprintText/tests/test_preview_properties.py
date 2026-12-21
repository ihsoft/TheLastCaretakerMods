"""Current class/component values, import history and workspace deltas are separate."""
import copy
import json
import tempfile
from pathlib import Path
import unittest

from tools.BlueprintText.preview_properties import TAG, default_queries, property_review, resolved_defaults
from tools.BlueprintText.render_preview_index import generate


GUID = '6D340997485E3E2CBB9ED5AEEE58A0F3'


def fixture():
    return dict(schema=2, asset='/Game/Child', graphs=[], defaults={'Limit': '6000.000000'},
                components={'objects': [
                    {'class': '/Script/Engine.SCS_Node', 'name': 'SCS_Node_1', 'properties': {
                        'ComponentTemplate': "/Script/Test.View'/Game/Child.Child_C:Template'",
                        'InternalVariableName': 'NewName', 'VariableGuid': GUID}},
                    {'class': '/Script/Test.View', 'name': 'Template', 'id': 'Child_C:Template',
                     'properties': {'Limit': '6100.000000', 'Note': '<script>unsafe</script>'}}]},
                nativeDefaults={'objects': [
                    {'id': 'Default__Child_C:Parent.Sensor', 'name': 'Sensor',
                     'properties': {'Offset': '(X=2.000000,Y=3.000000,Z=4.000000)'}}]})


def tag(doc):
    edits = [dict(owner={'kind': 'classDefaults'}, property='Limit', before=2000, after=6000, inheritedFrom='/Game/Base'),
             dict(owner=dict(kind='component', name='OldName', guid='6d340997-485e-3e2c-bb9e-d5aeee58a0f3'),
                  property='Limit', before=2000, after=6000),
             dict(owner=dict(kind='native', name='Parent.Sensor'), property='Offset', before=[1, 1, 1], after=[2, 3, 4])]
    doc['assetMetadata'] = {TAG: json.dumps(dict(schema=1, edits=edits))}


class PreviewPropertiesTests(unittest.TestCase):
    def test_saved_state_on_first_export_links_stub_and_resolves_template_by_guid(self):
        doc = fixture()
        tag(doc)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'child.json').write_text(json.dumps(doc))
            (root / 'base.json').write_text(json.dumps(dict(schema=2, asset='/Game/Base', graphs=[], editorRole='stub')))
            (root / 'plan.json').write_text(json.dumps(dict(assets=['child.json', 'base.json'])))
            summary = generate(root / 'plan.json', root / 'preview')
            html = (root / 'preview/index.html').read_text(encoding='utf-8')
        self.assertEqual('browse', summary['mode'])
        self.assertIn('href="#asset-001" title="/Game/Base">Base [STUB]', html)
        self.assertIn('Class defaults</small><strong>Limit', html)
        self.assertIn('NewName</small><strong>Limit', html)
        self.assertIn('Current</small>6100', html)
        self.assertEqual(1, html.count('Imported</small>6000'))
        self.assertIn('Parent.Sensor</small><strong>Offset', html)
        self.assertNotIn('Workspace changes', html)
        self.assertNotIn('SCS_Node_1', html)
        self.assertIn('&lt;script&gt;unsafe', html)
        self.assertNotIn('<script>unsafe', html)
        self.assertEqual(({}, {}), default_queries([doc]))

    def test_workspace_changes_and_removed_override_do_not_replay_import(self):
        doc = fixture()
        tag(doc)
        before = copy.deepcopy(doc)
        del doc['defaults']['Limit']
        doc['components']['objects'][1]['properties']['Limit'] = '6200.000000'
        docs = dict(source=doc, before=before)
        self.assertEqual({'/Game/Child': {'$cdo': ['Limit']}}, default_queries([doc])[0])
        self.assertIn('Unresolved', property_review(docs, str))
        html = property_review(docs, str, {'$cdo': {'Limit': '2200.000000'}}, workspace=True)
        self.assertIn('Stock</small>2000', html)
        self.assertIn('Current · inherited</small>2200', html)
        self.assertIn('Current</small>6200', html)
        self.assertIn('Before</small>6100', html.split('Workspace changes')[1])
        self.assertIn('No local value', html)
        self.assertNotIn('Current</small>6000', html)

    def test_pending_parent_default_takes_priority_over_saved_value(self):
        doc = fixture()
        tag(doc)
        doc['parent'] = '/Game/Base.Base_C'
        del doc['defaults']['Limit']
        parent = dict(asset='/Game/Base', defaults={'Limit': '2400'})
        views = {d['asset']: d for d in (doc, parent)}
        queries, sources = default_queries(views.values())
        self.assertEqual({}, queries)
        self.assertEqual('2400', resolved_defaults(sources, views, {})['/Game/Child']['$cdo']['Limit'])
        parent['defaults'].clear()
        queries, sources = default_queries(views.values())
        self.assertEqual({'/Game/Base': {'$cdo': ['Limit']}}, queries)
        catalog = {'/Game/Base': {'propertyDefaults': {'$cdo': {'Limit': '1200'}}}}
        self.assertEqual('1200', resolved_defaults(sources, views, catalog)['/Game/Child']['$cdo']['Limit'])

    def test_stale_component_does_not_bind_same_name_and_invalid_history_is_nonfatal(self):
        doc = fixture()
        tag(doc)
        node = doc['components']['objects'][0]['properties']
        node.update(InternalVariableName='OldName', VariableGuid='1' * 32)
        html = property_review(dict(source=doc), str)
        self.assertIn('Unresolved', html)
        self.assertNotIn('Current</small>6100', html)
        self.assertIn('6100.000000', html)
        edits = json.loads(doc['assetMetadata'][TAG])['edits']
        for payload in ('invalid', '{"schema":2}', json.dumps(dict(schema=1, edits=edits * 2)),
                        json.dumps(dict(schema=1, edits=[dict(edits[0], after=True)]))):
            doc['assetMetadata'][TAG] = payload
            html = property_review(dict(source=doc), str)
            self.assertIn('Stock comparison unavailable', html)
            self.assertIn('Current values', html)
            self.assertNotIn('Stock</small>', html)

    def test_no_history_compacts_data_only_assets_and_bounds_noise(self):
        doc = fixture()
        doc['defaults'].update({f'Field{i}': str(i) for i in range(20)})
        doc['graphs'] = [dict(name='EventGraph', kind='event', body=dict(links=[], nodes=[
            dict(id='starter', kind='K2Node_Event', properties=dict(EnabledState='Disabled'))]))]
        doc['root'] = dict(template={'bVisualizeComponent': 'True', 'Radius': '10'})
        html = property_review(dict(source=doc), str)
        self.assertIn('Limit <b>6000', html)
        self.assertIn('Show 11 more', html)
        self.assertNotIn('Stock', html)
        self.assertIn('Radius', html)
        self.assertNotIn('Current values', property_review(dict(source=doc), str, stub=True))
        doc['graphs'][0]['body']['nodes'].append(dict(kind='K2Node_CallFunction'))
        html = property_review(dict(source=doc), str)
        self.assertNotIn('Current values', html)
        self.assertIn('All exported class and component values', html)
        self.assertIn('Before · exported properties', property_review(dict(before=doc), str))
