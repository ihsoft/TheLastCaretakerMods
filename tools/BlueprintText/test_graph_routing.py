"""Independent sampled-path checks for obstacle routing, without Unreal."""
import math
import re
import unittest
import copy

from graph_routing import edge_path, orthogonal_route, rounded_path, feedback_lanes, break_edges, route_paths
from graph_layout import port_fractions
from render_graph import layers


def sample_path(path, spacing=2):
    tokens = re.findall(r'[MLCQ]|-?\d+(?:\.\d+)?(?:e[+-]?\d+)?', path, re.I)
    cursor, point = 0, (0, 0)
    while cursor < len(tokens):
        command = tokens[cursor]
        cursor += 1
        count = {'M': 1, 'L': 1, 'Q': 2, 'C': 3}[command]
        controls = [point] + [tuple(map(float, tokens[i:i+2])) for i in range(cursor, cursor+2*count, 2)]
        cursor += 2*count
        if command != 'M':
            length = sum(math.dist(a, b) for a, b in zip(controls, controls[1:]))
            steps = max(1, math.ceil(length/spacing))
            for i in range(steps+1):
                t, points = i/steps, controls
                while len(points) > 1:
                    points = [tuple((1-t)*a[j]+t*b[j] for j in range(2)) for a, b in zip(points, points[1:])]
                yield points[0]
        point = controls[-1]


def crossings(path, boxes):
    return {name for x, y in sample_path(path) for name, (l, t, w, h) in boxes.items()
            if l+1e-6 < x < l+w-1e-6 and t+1e-6 < y < t+h-1e-6}


def straight_runs(path):
    tokens = re.findall(r'[MLCQ]|-?\d+(?:\.\d+)?(?:e[+-]?\d+)?', path, re.I)
    cursor, point = 0, None
    while cursor < len(tokens):
        command = tokens[cursor]
        cursor += 1
        count = {'M': 2, 'L': 2, 'Q': 4, 'C': 6}[command]
        end = tuple(map(float, tokens[cursor+count-2:cursor+count]))
        cursor += count
        if command == 'L' and point:
            for axis in (0, 1):
                if abs(point[axis]-end[axis]) < 1e-7:
                    yield axis, point[axis], min(point[1-axis], end[1-axis]), max(point[1-axis], end[1-axis])
        point = end


def overlaps(first, second):
    return [(axis, value, max(lo, left), min(hi, right))
            for axis, value, lo, hi in straight_runs(first)
            for other, coordinate, left, right in straight_runs(second)
            if axis == other and abs(value-coordinate) < 1e-7 and min(hi, right)-max(lo, left) > 1e-7]


class RoutingTests(unittest.TestCase):
    def test_shared_output_keeps_both_departures_free_at_a_narrow_gap(self):
        # In a review the same output can lead to both the old and new action.
        # The first bypass used to turn 8 units from the second departure.
        original = {'source': (0, 0, 330, 88), 'upper': (500, -20, 330, 64),
                    'lower': (500, 104, 330, 350), 'old': (1000, 110, 330, 90),
                    'new': (1000, 270, 330, 90)}
        edges = [('source', 'else', target, 'exec', True) for target in ('old', 'new')]
        outputs, inputs = port_fractions([dict(id=n) for n in original], edges)
        for horizontal in (True, False):
            boxes = original if horizontal else {n: (y, x, h, w) for n, (x, y, w, h) in original.items()}
            paths, joins = route_paths(boxes, edges, outputs, inputs, horizontal, {}, [])
            self.assertFalse(joins)
            self.assertFalse(overlaps(paths[0], paths[1]))
            for i, y in enumerate((155, 315)):
                points = list(sample_path(paths[i]))
                self.assertEqual(points[0], (330, 44) if horizontal else (44, 330))
                self.assertEqual(points[-1], (1000, y) if horizontal else (y, 1000))
                self.assertFalse(crossings(paths[i], boxes))

    def test_ordinary_bypasses_do_not_share_corridors(self):
        original = {'a': (0, 0, 100, 60), 'b': (0, 100, 100, 60),
                    'barrier': (220, -100, 100, 500), 'c': (440, 0, 100, 60), 'd': (440, 100, 100, 60)}
        for horizontal in (True, False):
            boxes = original if horizontal else {n: (y, x, h, w) for n, (x, y, w, h) in original.items()}
            nodes = [dict(id=n) for n in boxes]
            edges = [('a', 'then', 'c', 'exec', True), ('b', 'then', 'd', 'exec', True)]
            outputs, inputs = port_fractions(nodes, edges)
            paths, joins = route_paths(boxes, edges, outputs, inputs, horizontal, {}, [])
            self.assertFalse(overlaps(paths[0], paths[1]))
            self.assertFalse(joins)
            self.assertTrue(all(not crossings(p, boxes) for p in paths.values()))
            # A common pin can have a short shared final approach, explicitly marked.
            edges[1] = ('b', 'then', 'c', 'exec', True)
            outputs, inputs = port_fractions(nodes, edges)
            paths, joins = route_paths(boxes, edges, outputs, inputs, horizontal, {}, [])
            self.assertTrue(overlaps(paths[0], paths[1]))
            self.assertEqual(len(joins), 1)
            join = next(iter(joins.values()))
            for p in paths.values():
                self.assertLess(min(math.dist(join, point) for point in sample_path(p)), 4)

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

    def test_return_lane_is_outside_cards_and_separate_from_forward_bypass(self):
        for horizontal in (True, False):
            boxes = {'head': (500, 240, 330, 60), 'test': (500, 360, 330, 60),
                     'action': (500, 480, 330, 100)}
            start, end = (830, 390), (500, 270)
            if not horizontal:
                boxes = {n: (y, x, h, w) for n, (x, y, w, h) in boxes.items()}
                start, end = start[::-1], end[::-1]
            paths = [edge_path(start, end, boxes, 'test', 'head', horizontal, True, lane) for lane in (0, 1)]
            for path in paths:
                self.assertEqual(crossings(path, boxes), set())
                points = list(sample_path(path))
                self.assertEqual((points[0], points[-1]), (start, end))
            axis = 1 if horizontal else 0
            self.assertGreater(max(p[axis] for p in sample_path(paths[1])),
                               max(p[axis] for p in sample_path(paths[0])))
            ordinary = edge_path(start, end, boxes, 'test', 'head', horizontal, True)
            self.assertNotEqual(paths[0], ordinary)

    def test_branch_bypass_preserves_ports_and_avoids_middle_card(self):
        for horizontal in (False, True):
            boxes = {'branch': (40, 240, 100, 80), 'set': (240, 240, 100, 80), 'join': (440, 240, 100, 80)}
            start, end = (140, 285), (440, 280)
            if not horizontal:
                boxes = {n: (y, x, h, w) for n, (x, y, w, h) in boxes.items()}
                start, end = start[::-1], end[::-1]
            path = edge_path(start, end, boxes, 'branch', 'join', horizontal, True)
            self.assertIn(' Q', path)
            self.assertEqual(crossings(path, boxes), set())
            points = list(sample_path(path))
            self.assertEqual(points[0], start)
            self.assertEqual(points[-1], end)
            data_path = edge_path(start, end, boxes, 'branch', 'join', horizontal, False)
            self.assertIn(' C', data_path)
            self.assertNotIn(' Q', data_path)
            self.assertIn('set', crossings(data_path, boxes), 'Data curves are exempt from card avoidance')

    def test_clear_forward_connection_keeps_original_curve(self):
        boxes = {'a': (40, 240, 100, 80), 'b': (240, 240, 100, 80)}
        self.assertEqual(edge_path((140, 280), (240, 280), boxes, 'a', 'b', True, True),
                         'M140,280 C190.0,280 190.0,280 240,280')

    def test_self_and_back_edges_go_around_endpoint_cards(self):
        for horizontal in (True, False):
            boxes = {'a': (40, 240, 100, 80), 'b': (240, 240, 100, 80)}
            for source, target in [('a', 'a'), ('b', 'a')]:
                a, b = boxes[source], boxes[target]
                start, end = (a[0]+a[2], a[1]+a[3]/2), (b[0], b[1]+b[3]/2)
                transformed = boxes
                if not horizontal:
                    transformed = {n: (y, x, h, w) for n, (x, y, w, h) in boxes.items()}
                    start, end = start[::-1], end[::-1]
                path = edge_path(start, end, transformed, source, target, horizontal, True)
                self.assertEqual(crossings(path, transformed), set())
                data_path = edge_path(start, end, transformed, source, target, horizontal, False)
                self.assertIn(' C', data_path)
                self.assertNotIn(' Q', data_path)

    def test_visibility_grid_routes_between_opposing_pockets(self):
        rects = [(-20,-20,-10,20), (-10,-20,40,-10), (-10,10,40,20),
                 (110,-20,120,20), (60,-20,110,-10), (60,10,110,20), (45,-30,55,30)]
        points = orthogonal_route((0, 0), (100, 0), rects)
        self.assertGreaterEqual(len(points), 6)
        # Grid paths hug the clearance boundary; actual cards are inset by 14.
        cards = {str(i): (l+2,t+2,r-l-4,b-t-4) for i,(l,t,r,b) in enumerate(rects)}
        self.assertEqual(crossings(rounded_path(points), cards), set())


if __name__ == '__main__':
    unittest.main()
