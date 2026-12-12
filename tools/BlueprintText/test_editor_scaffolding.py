"""Editor defaults must not be confused with intentionally disabled authored logic."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree

from editor_scaffolding import editor_nodes, scaffolding
from render_graph import render
from render_preview_index import generate


def node(name, kind, **properties):
    return dict(id=name, kind=kind, properties=properties, pins={})


def starter():
    events = dict(name='EventGraph', kind='event', format='compact', body=dict(nodes=[
        node('start', 'event', EnabledState='Disabled'),
        node('parent', 'CallParentFunction', EnabledState='Disabled'),
        node('tick', 'event', EnabledState='Disabled')],
        links=[{'from': 'start.out:then', 'to': 'parent.in:exec'}]))
    ref = '(MemberName="UserConstructionScript")'
    constructor = dict(name='UserConstructionScript', kind='function', format='compact', body=dict(nodes=[
        node('entry', 'FunctionEntry', FunctionReference=ref),
        node('call', 'CallParentFunction', FunctionReference=ref)],
        links=[{'from': 'entry.out:then', 'to': 'call.in:exec'}]))
    return dict(schema=2, asset='/Game/Test', graphs=[events, constructor], defaults={'Length': '60'})


def mixed():
    doc = starter()
    body = doc['graphs'][0]['body']
    body['nodes'].extend([node('manual', 'event', EnabledState='Disabled', bUserSetEnabledState='True'),
                          node('self', 'self'), node('live', 'event'), node('work', 'sequence')])
    body['links'].append({'from': 'live.out:then', 'to': 'work.in:exec'})
    return doc


class EditorScaffoldingTests(unittest.TestCase):
    def test_only_isolated_automatic_events_in_native_sources(self):
        doc = mixed()
        graph = doc['graphs'][0]
        body = graph['body']
        self.assertEqual(editor_nodes(doc, body), {'start', 'parent', 'tick'})
        self.assertFalse(scaffolding(doc, graph))
        self.assertFalse(editor_nodes(dict(doc, schema=1), body))
        body['nodes'][0]['properties']['NodeComment'] = '"Localized editor hint"'
        self.assertEqual(editor_nodes(doc, body), {'start', 'parent', 'tick'})
        body['links'].append({'from': 'parent.out:then', 'to': 'work.in:exec'})
        self.assertEqual(editor_nodes(doc, body), {'tick'})
        body['nodes'][2]['properties']['bUserSetEnabledState'] = 'True'
        self.assertFalse(editor_nodes(doc, body))

    def test_mixed_views_preserve_search_targets_and_review_boundaries(self):
        doc = mixed()
        original = copy.deepcopy(doc)
        for direction in ('TB', 'LR'):
            for view in ('full', 'combined', 'simplified', 'expressions'):
                svg, _, nodes, links = render(doc, 'EventGraph', view, direction)
                self.assertEqual((nodes, links), (4, 1))
                self.assertIn('DISABLED', svg)
                self.assertIn('data-node-id="self"', svg)
                self.assertNotIn('data-node-id="tick"', svg)
                complete = render(doc, 'EventGraph', view, direction, include_editor=True)[0]
                data = json.loads(ElementTree.fromstring(complete).attrib['data-layout'])
                self.assertEqual(data['editorNodes'], ['parent', 'start', 'tick'])
                self.assertEqual(len(data['edges']), 2)
        marked = render(doc, 'EventGraph', review={'added': ['parent']})[0]
        self.assertIn('data-node-id="parent"', marked)
        self.assertIn('data-node-id="start"', marked)
        self.assertEqual(doc, original)

    def test_constructor_requires_exact_entry_and_optional_parent_call(self):
        doc = starter()
        graph = doc['graphs'][1]
        self.assertTrue(scaffolding(doc, graph))
        graph['body']['links'].clear()
        self.assertFalse(scaffolding(doc, graph))
        graph['body']['nodes'].pop()
        self.assertTrue(scaffolding(doc, graph))
        graph['body']['nodes'][0]['properties']['NodeComment'] = '"Authored"'
        self.assertFalse(scaffolding(doc, graph))
        graph['body']['nodes'].clear()
        self.assertTrue(scaffolding(doc, graph))
        graph['name'] = 'RequiredOverride'
        self.assertFalse(scaffolding(doc, graph))

    def test_disclosure_keeps_links_sources_and_editor_only_graphs_reachable(self):
        doc = starter()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'source.json').write_text(json.dumps(doc))
            (root / 'manifest.json').write_text(json.dumps(dict(assets=['source.json'])))
            summary = generate(root / 'manifest.json', root / 'out')
            self.assertEqual(summary['graphs'], 2)
            page = (root / 'out/index.html').read_text(encoding='utf-8')
            self.assertIn('<details><summary>Editor scaffolding (2)</summary>', page)
            self.assertIn('Length <b>60', page)
            disclosure = page.split('Editor scaffolding (2)')[1].split('</details>')[0]
            for i in range(2):
                self.assertIn(f'blueprint-000/graph-{i:03}.html', disclosure)
            folder = root / 'out/blueprint-000'
            self.assertIn('DISABLED', (folder / 'graph-000.svg').read_text(encoding='utf-8'))
            self.assertEqual(doc, json.loads((folder / 'source.json').read_text(encoding='utf-8')))

    def test_changed_graph_stays_in_main_review_even_when_only_starters_remain(self):
        current = starter()
        before = copy.deepcopy(current)
        before['graphs'][0]['body']['nodes'][2]['properties'].clear()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'before.json').write_text(json.dumps(before))
            (root / 'source.json').write_text(json.dumps(current))
            item = dict(source='source.json', before='before.json', status='changed')
            (root / 'manifest.json').write_text(json.dumps(dict(assets=[item])))
            generate(root / 'manifest.json', root / 'out')
            page = (root / 'out/index.html').read_text(encoding='utf-8')
            main, extra = page.split('Editor scaffolding (1)')
            self.assertIn('blueprint-000/graph-000.html', main)
            self.assertIn('blueprint-000/graph-000-before.html', main)
            self.assertIn('blueprint-000/graph-001.html', extra)
