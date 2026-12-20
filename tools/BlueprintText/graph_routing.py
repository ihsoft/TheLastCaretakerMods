"""Classify Blueprint execution cycles and stock macro exits before layout."""
import re


def break_edges(nodes, edges):
    """Only the known stock macro's Break input is an exit, not body re-entry."""
    macros = set()
    for node in nodes:
        reference = node.get('properties', {}).get('MacroGraphReference', '')
        graph = re.search(r'(?:^|[, (])MacroGraph="([^"]+)"', reference)
        if (node.get('kind') == 'MacroInstance' and graph and graph[1] ==
                "/Script/Engine.EdGraph'/Engine/EditorBlueprintResources/StandardMacros.StandardMacros:ForLoopWithBreak'"
                and {'in:Execute', 'in:Break', 'out:LoopBody', 'out:Completed'} <= node.get('pins', {}).keys()):
            macros.add(node['id'])
    return {i for i, (_, _, target, pin, execution) in enumerate(edges)
            if execution and target in macros and pin == 'Break'}


def feedback_lanes(nodes, edges, exits=()):
    """Identify actual execution-cycle returns, independent of wrapping/direction."""
    adjacent = {n: [] for n in nodes}
    incoming = {n: 0 for n in nodes}
    for index, (source, _, target, _, execution) in enumerate(edges):
        if execution and index not in exits:
            adjacent[source].append((index, target))
            incoming[target] += 1
    state, returns = {}, set()
    for root in sorted(nodes, key=lambda n: (incoming[n] != 0, n)):
        if root in state:
            continue
        state[root] = 1
        stack = [(root, iter(adjacent[root]))]
        while stack:
            node, links = stack[-1]
            edge = next(links, None)
            if edge is None:
                state[node] = 2
                stack.pop()
                continue
            index, target = edge
            if state.get(target) == 1:
                returns.add(index)
            elif target not in state:
                state[target] = 1
                stack.append((target, iter(adjacent[target])))
    return {index: lane for lane, index in enumerate(sorted(returns))}
