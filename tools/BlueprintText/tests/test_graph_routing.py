"""Execution order and macro identity are determined before browser layout."""
import copy
import unittest

from tools.BlueprintText.graph_routing import break_edges, feedback_lanes
from tools.BlueprintText.render_graph import layers


class ExecutionTests(unittest.TestCase):
    def test_explicit_loop_body_follows_execution_not_node_names(self):
        nodes = [dict(id=n) for n in ('entry', 'zCheckRoom', 'yTake', 'xRemoved', 'bLoad', 'aAdded')]
        order = [n['id'] for n in nodes]
        edges = [(a, 'then', b, 'exec', True) for a, b in zip(order, order[1:])]
        edges.append(('aAdded', 'then', 'zCheckRoom', 'exec', True))
        ranks = layers(nodes, edges)
        self.assertTrue(all(ranks[a] < ranks[b] for a, b in zip(order, order[1:])))
        self.assertEqual(feedback_lanes(order, edges), {len(edges)-1: 0})

    def test_stock_break_exit_keeps_body_in_execution_order(self):
        macro = dict(id='loop', kind='MacroInstance', properties={'MacroGraphReference':
            '(MacroGraph="/Script/Engine.EdGraph\'/Engine/EditorBlueprintResources/StandardMacros.StandardMacros:ForLoopWithBreak\'")'},
            pins={p: {} for p in ('in:Execute', 'in:Break', 'out:LoopBody', 'out:Completed')})
        nodes = [macro] + [dict(id=n) for n in ('entry', 'zFirst', 'aLast', 'done')]
        edges = [('entry', 'then', 'loop', 'Execute', True),
                 ('loop', 'LoopBody', 'zFirst', 'exec', True),
                 ('zFirst', 'then', 'aLast', 'exec', True),
                 ('zFirst', 'else', 'loop', 'Break', True),
                 ('aLast', 'else', 'loop', 'Break', True),
                 ('loop', 'Completed', 'done', 'exec', True)]
        original = copy.deepcopy(nodes)
        exits = break_edges(nodes, edges)
        self.assertEqual(exits, {3, 4})
        self.assertFalse(feedback_lanes([n['id'] for n in nodes], edges, exits))
        ranks = layers(nodes, edges)
        self.assertLess(ranks['loop'], ranks['zFirst'])
        self.assertLess(ranks['zFirst'], ranks['aLast'])
        self.assertEqual(nodes, original, 'Preview semantics never rewrite a macro or its links')
        # A similarly named custom macro/input does not establish exit semantics.
        macro['properties']['MacroGraphReference'] = macro['properties']['MacroGraphReference'].replace(
            '/Engine/EditorBlueprintResources/StandardMacros.StandardMacros:', '/Game/MyMacros.MyMacros:')
        self.assertFalse(break_edges(nodes, edges))
        self.assertTrue(feedback_lanes([n['id'] for n in nodes], edges))

    def test_only_execution_cycles_get_return_lanes(self):
        nodes = ['CanContinue', 'Entry', 'MoveStack', 'WhileItemsRemain', 'Other']
        edges = [('CanContinue', 'then', 'WhileItemsRemain', 'exec', True),
                 ('Entry', 'then', 'WhileItemsRemain', 'exec', True),
                 ('WhileItemsRemain', 'then', 'MoveStack', 'exec', True),
                 ('MoveStack', 'then', 'CanContinue', 'exec', True),
                 ('MoveStack', 'value', 'Entry', 'input', False),
                 ('Entry', 'else', 'Other', 'exec', True)]
        self.assertEqual(feedback_lanes(nodes, edges), {0: 0})
        self.assertEqual(feedback_lanes(nodes, edges[1:]), {})
        self.assertEqual(feedback_lanes(['Self'], [('Self', 'then', 'Self', 'exec', True)]), {0: 0})
