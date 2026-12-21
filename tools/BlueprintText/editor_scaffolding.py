"""Recognize UE starter content for presentation only, never for asset edits."""
from collections import defaultdict

from tools.BlueprintText.graph_symbols import node_kind, reference_fields


def editor_nodes(document, body):
    """Return isolated ghost events and their automatic parent calls.

    UE's IsAutomaticallyPlacedGhostNode tests Disabled and !bUserSetEnabledState.
    The latter defaults to false and may be absent from exported property text.
    MakeAutomaticallyPlacedGhostNode also writes a localized NodeComment.
    Require a native event island too: never drop part of a user's connected work.
    """
    if document.get('schema') != 2:
        return set()
    events, parents = set(), set()
    for node in body['nodes']:
        props = node.get('properties', {})
        if (props.get('EnabledState') != 'Disabled'
                or props.get('bUserSetEnabledState', 'False') not in ('False', False)
                or node.get('_reviewStatus') or node.get('_reviewBoundary')):
            continue
        kind = node_kind(document, node)
        if kind in ('K2Node_Event', 'event'):
            events.add(node['id'])
        elif kind in ('K2Node_CallParentFunction', 'CallParentFunction'):
            parents.add(node['id'])
    if not events:
        return set()
    neighbors = defaultdict(set)
    for link in body['links']:
        a, b = (link[key].rpartition('.')[0] for key in ('from', 'to'))
        neighbors[a].add(b)
        neighbors[b].add(a)
    hidden = set()
    for event in events:
        adjacent = neighbors[event]
        if not adjacent:
            hidden.add(event)
        elif len(adjacent) == 1:
            parent = next(iter(adjacent))
            if parent in parents and neighbors[parent] == {event}:
                hidden.update((event, parent))
    return hidden


def scaffolding(document, graph):
    """Keep declarations, nested graphs and arbitrary no-op overrides visible."""
    if document.get('schema') != 2 or 'owner' in graph:
        return False
    body = graph['body']
    nodes, links = body['nodes'], body['links']
    if graph.get('kind') == 'event':
        return len(editor_nodes(document, body)) == len(nodes)
    if graph['name'] != 'UserConstructionScript' or graph.get('kind') != 'function':
        return False
    if not nodes:
        return not links
    if len(nodes) > 2:
        return False
    roles = {}
    for node in nodes:
        props = node.get('properties', {})
        role = node_kind(document, node).removeprefix('K2Node_')
        if (role not in ('FunctionEntry', 'CallParentFunction') or role in roles
                or props.get('EnabledState', 'Enabled') != 'Enabled' or node.get('enabled') is False
                or props.get('NodeComment') or node.get('comment') or props.get('LocalVariables')
                or reference_fields(props.get('FunctionReference')).get('MemberName') != graph['name']):
            return False
        roles[role] = node['id']
    if 'FunctionEntry' not in roles:
        return False
    if 'CallParentFunction' not in roles:
        return not links
    return (len(links) == 1 and links[0]['from'] == roles['FunctionEntry'] + '.out:then'
            and links[0]['to'] == roles['CallParentFunction'] + '.in:exec')
