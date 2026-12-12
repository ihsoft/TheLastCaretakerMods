"""Schema-2 graph text codec. Keeps unknown native fields; never guesses their meaning.

compact/native convert complete envelopes. add-call inserts an engine-generated
call from the local Unreal catalogue. No Unreal process is launched here.
"""
import argparse
import copy
import hashlib
import json
import re
import uuid
from pathlib import Path
if __package__:
    from .graph_hierarchy import validate_hierarchy, select_graph, hierarchy_order
    from . import call_arguments, parameter_defaults
else:
    from graph_hierarchy import validate_hierarchy, select_graph, hierarchy_order
    import call_arguments
    import parameter_defaults


KINDS = {'K2Node_CallFunction': 'call', 'K2Node_Event': 'event',
         'K2Node_VariableGet': 'getVariable', 'K2Node_VariableSet': 'setVariable',
         'K2Node_IfThenElse': 'branch', 'K2Node_ExecutionSequence': 'sequence',
         'K2Node_Self': 'self', 'K2Node_DynamicCast': 'cast'}
PIN_SEPARATE = {'PinId', 'PinName', 'Direction', 'LinkedTo',
                'DefaultValue', 'DefaultObject', 'DefaultTextValue'}
FIELDS = {'schema', 'format', 'asset', 'objectName', 'parent', 'properties', 'variables', 'defaults', 'graphs', 'dependencies', 'root', 'components', 'interfaces', 'widget', 'editorRole', 'assetMetadata', 'nativeDefaults', 'componentClassOverrides'}


def check_keys(obj, allowed, context):
    extra = set(obj) - set(allowed)
    if extra:
        raise ValueError(f'Unknown {context} fields: {sorted(extra)}')


def validate_interfaces(document):
    classes, owned = set(), set()
    graphs = {g['name'] for g in document['graphs'] if g['kind'] == 'interface'}
    for interface in document.get('interfaces', []):
        check_keys(interface, {'class', 'graphs'}, 'interface')
        cls = interface['class']
        if not isinstance(cls, str) or not cls or cls in classes:
            raise ValueError('Duplicate or invalid interface class')
        classes.add(cls)
        for name in interface['graphs']:
            if name not in graphs or name in owned:
                raise ValueError('Unresolved or duplicate interface graph')
            owned.add(name)
    if owned != graphs:
        raise ValueError('Interface graph requires an owning interface')


def validate_object_tree(rows, owners=('$blueprint', '$class')):
    objects = {}
    for row in rows:
        check_keys(row, {'id', 'name', 'class', 'outer', 'flags', 'properties'}, 'component object')
        if any(not isinstance(row[k], str) or not row[k] for k in ('id', 'name', 'class', 'outer')):
            raise ValueError('Component object identities must be nonempty strings')
        if row['id'] in objects or row['id'] in owners:
            raise ValueError('Duplicate or reserved component object identity')
        if type(row['flags']) is not int or row['flags'] < 0:
            raise ValueError('Component flags must be a nonnegative integer')
        if not isinstance(row['properties'], dict) or any(not isinstance(v, str) for v in row['properties'].values()):
            raise ValueError('Component properties must contain native text values')
        objects[row['id']] = row
    resolved, pending = set(owners), set(objects)
    while pending:
        ready = {key for key in pending if objects[key]['outer'] in resolved}
        if not ready:
            raise ValueError('Unresolved or cyclic component object owners')
        resolved.update(ready)
        pending.difference_update(ready)
    return objects


def validate_components(document):
    overrides = document.get('componentClassOverrides', [])
    if not isinstance(overrides, list):
        raise ValueError('componentClassOverrides must be an array')
    names = set()
    for row in overrides:
        if not isinstance(row, dict):
            raise ValueError('Component class override must be an object')
        check_keys(row, {'name', 'class'}, 'component class override')
        name, cls = row.get('name'), row.get('class')
        if not isinstance(name, str) or not name or name.lower() in names or any(c in name for c in '.:/'):
            raise ValueError('Duplicate or invalid native component name')
        if not isinstance(cls, str) or not re.fullmatch(r'/Script/[^/.]+\.[^/.]+', cls):
            raise ValueError('Component override requires a native class path')
        names.add(name.lower())
    if overrides and document.get('parent') in ('/Script/CoreUObject.Object', '/Script/UMG.UserWidget', '/Script/Engine.BlueprintFunctionLibrary'):
        raise ValueError('Native component class overrides require an Actor Blueprint')
    library = document.get('parent') == '/Script/Engine.BlueprintFunctionLibrary'
    library_type = document.get('properties', {}).get('BlueprintType') == 'BPTYPE_FunctionLibrary'
    if library != library_type:
        raise ValueError('Function library requires its exact parent and BlueprintType')
    if library and (document.get('variables') or document.get('defaults') or document.get('interfaces') or
                    any(key in document for key in ('root', 'components', 'widget')) or
                    any(g['kind'] not in ('function', 'collapsed') for g in document.get('graphs', [])) or
                    document.get('nativeDefaults', {}).get('objects') or overrides):
        raise ValueError('Function library must contain functions only, without instance/component state')
    if 'nativeDefaults' in document:
        data = document['nativeDefaults']
        check_keys(data, {'objects'}, 'native CDO defaults')
        validate_object_tree(data['objects'], ('$cdo',))
    if sum(key in document for key in ('root', 'components', 'widget')) > 1:
        raise ValueError('Use exactly one of root, components or widget')
    if 'widget' in document:
        data = document['widget']
        check_keys(data, {'tree', 'objects', 'animations'}, 'widget')
        objects = validate_object_tree(data['objects'])
        if data['tree'] not in objects:
            raise ValueError('Unresolved WidgetTree root')
        animations = data.get('animations', [])
        if not isinstance(animations, list) or len(set(animations)) != len(animations) or any(a not in objects for a in animations):
            raise ValueError('Invalid widget animation references')
        validate_widget_links(document, objects)
    if 'components' not in document:
        return
    data = document['components']
    check_keys(data, {'objects', 'scs', 'templates', 'generatedTemplates'}, 'components')
    objects = validate_object_tree(data['objects'])
    if data['scs'] not in objects:
        raise ValueError('Unresolved component SCS root')
    for field in ('templates', 'generatedTemplates'):
        refs = data[field]
        if not isinstance(refs, list) or len(set(refs)) != len(refs) or any(r not in objects for r in refs):
            raise ValueError('Invalid component template references')


def validate_widget_links(document, objects):
    """Check declared panel/slot references before Unreal recursively visits the tree."""
    prefix = document['asset'] + '.'
    def resolve(value):
        if value in ('None', ''):
            return None
        if value.startswith('"'):
            value = json.loads(value)
        if "'" in value and value.endswith("'"):
            value = value.split("'", 1)[1][:-1]
        key = value[len(prefix):] if value.startswith(prefix) else value
        if key not in objects:
            raise ValueError(f'Unresolved widget hierarchy reference: {value}')
        return key
    tree = document['widget']['tree']
    resolve(objects[tree]['properties'].get('RootWidget', 'None'))
    edges, parents = {}, {}
    for key, obj in objects.items():
        props = obj['properties']
        for field in ('RootWidget', 'Parent', 'Slot', 'Content'):
            if field in props:
                resolve(props[field])
        if 'Slots' not in props:
            continue
        slots = props['Slots']
        if not (slots.startswith('(') and slots.endswith(')')):
            raise ValueError(f'Invalid widget Slots: {key}')
        seen = set()
        for value in split_fields(slots[1:-1]):
            slot = resolve(value)
            if not slot or slot in seen:
                raise ValueError(f'Duplicate or empty widget slot: {key}')
            seen.add(slot)
            slot_props = objects[slot]['properties']
            if 'Parent' in slot_props and resolve(slot_props['Parent']) != key:
                raise ValueError(f'Widget slot parent mismatch: {slot}')
            child = resolve(slot_props.get('Content', 'None'))
            if not child:
                continue
            if child in parents:
                raise ValueError(f'Widget has multiple slots: {child}')
            parents[child] = key
            if 'Slot' in objects[child]['properties'] and resolve(objects[child]['properties']['Slot']) != slot:
                raise ValueError(f'Widget slot/content mismatch: {child}')
            edges.setdefault(key, []).append(child)
    # Iterate, rather than recursively walking potentially malformed input.
    active, finished = set(), set()
    for start in edges:
        pending = [(start, False)]
        while pending:
            key, leaving = pending.pop()
            if leaving:
                active.remove(key); finished.add(key)
            elif key in active:
                raise ValueError(f'Cyclic widget hierarchy: {key}')
            elif key not in finished:
                active.add(key); pending.append((key, True))
                pending.extend((child, False) for child in edges.get(key, []))


def split_fields(text, separator=','):
    """Split Unreal tuples without splitting quoted strings or nested structures."""
    items, start, depth, quoted, escaped = [], 0, 0, False, False
    for i, char in enumerate(text):
        if escaped:
            escaped = False
        elif quoted and char == '\\':
            escaped = True
        elif char == '"':
            quoted = not quoted
        elif not quoted:
            if char == '(':
                depth += 1
            elif char == ')':
                depth -= 1
                if depth < 0:
                    raise ValueError('Unbalanced Unreal text')
            elif char == separator and depth == 0:
                if text[start:i].strip():
                    items.append(text[start:i].strip())
                start = i + 1
    if depth or quoted or escaped:
        raise ValueError('Unbalanced Unreal text')
    if text[start:].strip():
        items.append(text[start:].strip())
    return items


def fields(text):
    result = {}
    for part in split_fields(text):
        key, sep, value = part.partition('=')
        if not sep or key in result:
            raise ValueError(f'Invalid or duplicate native field: {part}')
        result[key] = value
    return result


def quote(value):
    if not isinstance(value, str):
        raise ValueError('Pin defaults must be strings')
    return json.dumps(value, ensure_ascii=False)


def unquote(value):
    return json.loads(value) if value.startswith('"') else value


def parse_nodes(text):
    nodes, current = [], None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith('Begin Object '):
            if current is not None:
                raise ValueError('Nested native objects need explicit support; refusing to discard them')
            header = dict(re.findall(r'(\w+)=("(?:\\.|[^"\\])*"|\S+)', line[13:]))
            check_keys(header, {'Class', 'Name', 'ExportPath'}, 'object header')
            current = {'id': unquote(header['Name']), 'class': header['Class'], 'properties': {}, 'pins': [], 'custom': []}
        elif line == 'End Object':
            if current is None:
                raise ValueError('Unmatched End Object')
            nodes.append(current)
            current = None
        elif current is None:
            raise ValueError(f'Unexpected native line: {line[:100]}')
        elif line.startswith('CustomProperties Pin (') and line.endswith(')'):
            current['pins'].append(fields(line[len('CustomProperties Pin ('):-1]))
        elif line.startswith('CustomProperties '):
            current['custom'].append(line)
        else:
            key, sep, value = line.partition('=')
            if not sep or key in current['properties']:
                raise ValueError(f'Invalid or duplicate node property: {line[:100]}')
            current['properties'][key] = value
    if current is not None:
        raise ValueError('Unclosed object')
    if len({n['id'] for n in nodes}) != len(nodes):
        raise ValueError('Duplicate node names')
    return nodes


def pin_alias(node, pin):
    output = pin.get('Direction') == '"EGPD_Output"'
    name = unquote(pin['PinName'])
    alias = {'execute': 'exec', 'ReturnValue': 'result', 'self': 'target'}.get(name, name)
    if name.startswith('then_') and name[5:].isdigit():
        alias = 'then' + name[5:]
    if node['class'] in (call_arguments.LEGACY_CLASS, *call_arguments.CALL_CLASSES):
        inputs = [unquote(p['PinName']) for p in node['pins']
                  if p.get('Direction') != '"EGPD_Output"' and p.get('PinType.PinCategory') != '"exec"'
                  and unquote(p['PinName']) != 'self' and p.get('bHidden') != 'True']
        if inputs == ['A', 'B']:
            alias = {'A': 'left', 'B': 'right'}.get(name, alias)
    return ('out:' if output else 'in:') + alias


def validate_editor_metadata(document):
    if 'editorRole' in document and document['editorRole'] != 'stub':
        raise ValueError('editorRole must be stub when present')
    tags = document.get('assetMetadata', {})
    if not isinstance(tags, dict):
        raise ValueError('assetMetadata must be a string map')
    seen = {'blueprinttext.role'}
    for key, value in tags.items():
        if (not isinstance(key, str) or not key or not isinstance(value, str)
                or '\0' in key or '\0' in value or key.lower() in seen):
            raise ValueError('Invalid, duplicate or reserved assetMetadata tag: ' + str(key))
        seen.add(key.lower())


def compact(document):
    check_keys(document, FIELDS, 'native envelope')
    validate_editor_metadata(document)
    validate_components(document)
    validate_interfaces(document)
    if document['schema'] != 2 or document['format'] != 'native-asset':
        raise ValueError('Expected schema 2 native-asset')
    result = copy.deepcopy(document)
    result['format'] = 'compact-asset'
    result['variables'] = [fields(v[1:-1]) for v in document['variables']]
    parsed = [parse_nodes(g['text']) for g in document['graphs']]
    # Content-address the deduplicated metadata so unrelated templates never renumber pins.
    # These keys address this pool, not asset provenance or validation evidence.
    signatures = sorted({json.dumps({k: v for k, v in p.items() if k not in PIN_SEPARATE}, sort_keys=True)
                         for nodes in parsed for n in nodes for p in n['pins']})
    type_ids = {s: 'p_' + hashlib.sha256(s.encode('utf-8')).hexdigest() for s in signatures}
    if len(set(type_ids.values())) != len(signatures):
        raise ValueError('Conflicting pin template content keys')
    result['pinTemplates'] = {type_ids[s]: json.loads(s) for s in signatures}
    result['classes'] = {}
    for graph, nodes in zip(result['graphs'], parsed):
        check_keys(graph, {'name', 'kind', 'properties', 'text', 'nodeCount', 'owner', 'callArguments'}, 'native graph')
        calls = graph.pop('callArguments', {})
        if not isinstance(calls, dict) or set(calls) - {n['id'] for n in nodes}:
            raise ValueError('Transient call arguments refer to an unknown node')
        if len(nodes) != graph['nodeCount']:
            raise ValueError('Native node count does not match the envelope')
        lookup, all_pins, pin_ids = {}, {}, set()
        for node in nodes:
            for pin in node['pins']:
                alias = pin_alias(node, pin)
                endpoint = node['id'] + '.' + alias
                key = (node['id'], pin['PinId'])
                if pin['PinId'] in pin_ids or endpoint in all_pins:
                    raise ValueError('Duplicate pin identity or ambiguous pin name')
                pin_ids.add(pin['PinId'])
                lookup[key], all_pins[endpoint] = endpoint, pin
        output, links = [], []
        for node in sorted(nodes, key=lambda n: n['id']):
            declaration = parameter_defaults.decode(node)
            legacy_managed = node['class'] in call_arguments.CALL_CLASSES
            managed = legacy_managed or node['id'] in calls
            if legacy_managed:
                node['class'] = call_arguments.LEGACY_CLASS
            short = node['class'].rsplit('.', 1)[-1]
            kind = KINDS.get(short, short.removeprefix('K2Node_'))
            if kind in result['classes'] and result['classes'][kind] != node['class']:
                raise ValueError('Conflicting node class alias')
            result['classes'][kind] = node['class']
            item = {'id': node['id'], 'kind': kind, 'properties': node['properties'], 'pins': {}}
            if declaration is not None:
                item['parameterDefaults'] = declaration
            if managed:
                if legacy_managed:
                    # Migration exports the stored pin values, not a new intent contract.
                    item['properties'].pop(call_arguments.STATE, None)
                    item['properties'].pop(call_arguments.DECLARATION_STATE, None)
                    overrides = {unquote(p['PinName']): unquote(p.get('DefaultValue', '""'))
                                 for p in node['pins'] if call_arguments.eligible(pin_alias(node, p), p)}
                    declared_defaults = calls.get(node['id'], {}).get('declarationDefaults', {})
                else:
                    state = calls[node['id']]
                    check_keys(state, {'arguments', 'declarationDefaults'}, 'transient call arguments')
                    overrides = state['arguments']
                    declared_defaults = state.get('declarationDefaults', {})
                item['arguments'] = {}
                item['declarationDefaults'] = {}
            defaults = {}
            for pin in node['pins']:
                endpoint = lookup[node['id'], pin['PinId']]
                alias = endpoint[len(node['id']) + 1:]
                signature = json.dumps({k: v for k, v in pin.items() if k not in PIN_SEPARATE}, sort_keys=True)
                p = {'id': pin['PinId'], 'type': type_ids[signature]}
                name = unquote(pin['PinName'])
                if name != alias.split(':', 1)[1]:
                    p['name'] = name
                if 'DefaultValue' in pin and not (managed and call_arguments.eligible(alias, pin)):
                    defaults[alias] = unquote(pin['DefaultValue'])
                for key in ('DefaultObject', 'DefaultTextValue'):
                    if key in pin:
                        p[key] = pin[key]
                item['pins'][alias] = p
                if managed and name in overrides:
                    item['arguments'][alias] = overrides[name]
                if managed and name in declared_defaults:
                    item['declarationDefaults'][alias] = declared_defaults[name]
                linked = pin.get('LinkedTo', '()')
                for reference in split_fields(linked[1:-1]):
                    other = tuple(reference.split())
                    if other not in lookup:
                        raise ValueError(f'Unresolved native pin link: {other}')
                    target = lookup[other]
                    target_alias = target[len(other[0]) + 1:]
                    if alias.startswith('out:') == target_alias.startswith('out:'):
                        raise ValueError('Only output-to-input links are supported')
                    reciprocal = all_pins[target].get('LinkedTo', '()')
                    if f'{node["id"]} {pin["PinId"]}' not in split_fields(reciprocal[1:-1]):
                        raise ValueError('Non-reciprocal native pin link')
                    if alias.startswith('out:'):
                        links.append({'from': endpoint, 'to': target})
            if defaults:
                item['defaults'] = defaults
            if node['custom']:
                item['custom'] = node['custom']
            if managed and len(item['arguments']) != len(overrides):
                raise ValueError('BPT override refers to an unknown pin')
            if managed and len(item['declarationDefaults']) != len(declared_defaults):
                raise ValueError('BPT declaration snapshot refers to an unknown pin')
            call_arguments.validate(item, result['pinTemplates'])
            output.append(item)
        del graph['text'], graph['nodeCount']
        graph['format'] = 'compact'
        graph['body'] = {'nodes': output, 'links': sorted(links, key=lambda l: (l['from'], l['to']))}
    validate_hierarchy(result)
    return result


def native(document):
    check_keys(document, FIELDS | {'classes', 'pinTemplates'}, 'compact envelope')
    validate_editor_metadata(document)
    validate_components(document)
    validate_interfaces(document)
    if document['schema'] != 2 or document['format'] != 'compact-asset':
        raise ValueError('Expected schema 2 compact-asset')
    validate_hierarchy(document)
    result = copy.deepcopy(document)
    # The native exporter visits each graph's descendants before its siblings.
    # Reparenting a composite can leave the flat authoring list interleaved.
    result['graphs'] = hierarchy_order(result['graphs'])
    result['format'] = 'native-asset'
    dependencies = set()
    result['variables'] = ['(' + ','.join(f'{k}={v}' for k, v in variable.items()) + ')' for variable in document['variables']]
    for graph in result['graphs']:
        check_keys(graph, {'name', 'kind', 'properties', 'format', 'body', 'owner'}, 'compact graph')
        if graph['format'] != 'compact':
            raise ValueError('Expected compact graph')
        check_keys(graph['body'], {'nodes', 'links'}, 'graph body')
        nodes, links = graph['body']['nodes'], graph['body']['links']
        endpoints, connections, pin_ids = {}, {}, set()
        if len({n['id'] for n in nodes}) != len(nodes):
            raise ValueError('Duplicate node ID')
        for node in nodes:
            check_keys(node, {'id', 'kind', 'properties', 'pins', 'defaults', 'arguments', 'declarationDefaults', 'parameterDefaults', 'custom'}, 'node')
            call_arguments.validate(node, document['pinTemplates'])
            parameter_defaults.validate(node, document['pinTemplates'])
            if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', node['id']):
                raise ValueError('Schema-2 node IDs must be Unreal object names')
            for alias, pin in node['pins'].items():
                if not alias.startswith(('in:', 'out:')):
                    raise ValueError('Pin aliases require in:/out: direction')
                check_keys(pin, {'id', 'type', 'name', 'DefaultObject', 'DefaultTextValue'}, 'pin')
                if not re.fullmatch('[A-Fa-f0-9]{32}', pin['id']):
                    raise ValueError('Invalid pin GUID')
                if pin['id'].upper() in pin_ids:
                    raise ValueError('Duplicate pin GUID')
                pin_ids.add(pin['id'].upper())
                endpoint = node['id'] + '.' + alias
                endpoints[endpoint] = (node['id'], pin['id'])
                connections[endpoint] = []
        seen = set()
        for link in links:
            check_keys(link, {'from', 'to'}, 'link')
            a, b = link['from'], link['to']
            if a not in endpoints or b not in endpoints or '.out:' not in a or '.in:' not in b or (a, b) in seen:
                raise ValueError(f'Invalid or duplicate link: {link}')
            seen.add((a, b))
            connections[a].append(endpoints[b]); connections[b].append(endpoints[a])
        blocks = []
        calls = {}
        for node in nodes:
            cls = document['classes'][node['kind']]
            if 'arguments' in node:
                if cls != call_arguments.LEGACY_CLASS or set(node['properties']) & {call_arguments.STATE,call_arguments.DECLARATION_STATE}:
                    raise ValueError('arguments requires an ordinary call without raw BPT state')
            lines = [f'Begin Object Class={cls} Name={quote(node["id"])}']
            props = copy.deepcopy(node['properties'])
            declared = {node['pins'][a].get('name',a[4:]): v for a,v in node.get('parameterDefaults',{}).items()}
            if 'parameterDefaults' in node:
                parameter_defaults.metadata(props, sorted(declared))
            lines += [f'   {k}={v}' for k, v in props.items()]
            if 'arguments' in node:
                state = {node['pins'][k].get('name', k[3:]): v for k, v in node['arguments'].items()}
                declared_snapshot = {node['pins'][k].get('name',k[3:]): v for k,v in node.get('declarationDefaults',{}).items()}
                calls[node['id']] = dict(arguments=state, declarationDefaults=declared_snapshot)
            if set(node.get('defaults', {})) - set(node['pins']):
                raise ValueError('Default refers to an unknown pin')
            for alias, pin in node['pins'].items():
                p = {'PinId': pin['id'], 'PinName': quote(pin.get('name', alias.split(':', 1)[1]))}
                if alias.startswith('out:'):
                    p['Direction'] = '"EGPD_Output"'
                template = document['pinTemplates'][pin['type']]
                if set(template) & PIN_SEPARATE:
                    raise ValueError('Pin template contains per-pin fields')
                p.update(template)
                if alias in node.get('defaults', {}):
                    p['DefaultValue'] = quote(node['defaults'][alias])
                if call_arguments.governed(node, alias, document['pinTemplates']):
                    p['DefaultValue'] = quote(node['arguments'].get(alias, unquote(p.get('AutogeneratedDefaultValue', '""'))))
                if alias in node.get('parameterDefaults', {}):
                    p['DefaultValue'] = p['AutogeneratedDefaultValue'] = quote(node['parameterDefaults'][alias])
                elif 'parameterDefaults' in node and parameter_defaults.supported(alias, template):
                    # A required parameter has no serialized declaration default.
                    p.pop('DefaultValue', None)
                    p.pop('AutogeneratedDefaultValue', None)
                for key in ('DefaultObject', 'DefaultTextValue'):
                    if key in pin:
                        p[key] = pin[key]
                if 'DefaultObject' in pin:
                    dependency = unquote(pin['DefaultObject'])
                    if dependency != 'None' and not dependency.startswith(document['asset'] + '.'):
                        dependencies.add(dependency)
                endpoint = node['id'] + '.' + alias
                if connections[endpoint]:
                    p['LinkedTo'] = '(' + ''.join(f'{n} {i},' for n, i in sorted(connections[endpoint])) + ')'
                lines.append('   CustomProperties Pin (' + ','.join(f'{k}={v}' for k, v in p.items()) + ',)')
            custom = node.get('custom', [])
            if 'parameterDefaults' in node:
                names = {p.get('name', a[4:]) for a,p in node['pins'].items() if parameter_defaults.supported(a, document['pinTemplates'][p['type']])}
                custom = parameter_defaults.user_pins(custom, declared, names)
            lines += ['   ' + line for line in custom]
            lines.append('End Object')
            blocks.append('\n'.join(lines))
        del graph['format'], graph['body']
        graph['text'], graph['nodeCount'] = '\n'.join(blocks) + '\n', len(nodes)
        if calls:
            graph['callArguments'] = calls
    del result['classes'], result['pinTemplates']
    result['dependencies'] = sorted(dependencies)
    return result


def template(catalog, operation, node_id):
    entries = [e for e in catalog['entries'] if e['identity'] == operation]
    if len(entries) != 1:
        raise ValueError('Expected one catalogue operation')
    if len(parse_nodes(entries[0]['nativeInsertion'])) != 1:
        raise ValueError('Catalogue template must contain one node')
    # Use the codec itself so factory output follows the same complete field contract.
    envelope = {'schema': 2, 'format': 'native-asset', 'asset': '/Game/Template', 'parent': '/Script/Engine.Actor',
                'properties': {}, 'variables': [], 'defaults': {}, 'dependencies': [], 'graphs': [
                    {'name': 'EventGraph', 'kind': 'event', 'properties': {}, 'nodeCount': 1, 'text': entries[0]['nativeInsertion']}]}
    data = compact(envelope)
    n = data['graphs'][0]['body']['nodes'][0]
    call_arguments.enable(n, data['pinTemplates'])
    snapshot = entries[0].get('declarationDefaults', {})
    n['declarationDefaults'] = {a:snapshot[p.get('name',a[3:])] for a,p in n['pins'].items() if p.get('name',a[3:]) in snapshot}
    # Arithmetic/logic always shows its operands. Other native calls can omit
    # declared defaults without asking the author to enumerate them first.
    if 'KismetMathLibrary' not in n['properties'].get('FunctionReference',''):
        for alias in n['declarationDefaults']:
            n['arguments'].pop(alias,None)
    n['id'] = node_id
    n['properties']['NodeGuid'] = uuid.uuid4().hex.upper()
    for pin in n['pins'].values():
        pin['id'] = uuid.uuid4().hex.upper()
    return {'node': n, 'classes': data['classes'], 'pinTemplates': data['pinTemplates'],
            **({'contextParent': catalog['contextParent']} if 'contextParent' in catalog else {}),
            'note': 'Merge pinTemplates with unique keys and remap node pin.type values before insertion.'}


def add_call(document, catalog, operation, node_id, graph_name):
    if catalog.get('contextParent', document['parent']) != document['parent']:
        raise ValueError('Call template parent context differs; request templates for this Blueprint')
    result = copy.deepcopy(document)
    graph = select_graph(result, graph_name)
    if any(n['id'] == node_id for n in graph['body']['nodes']):
        raise ValueError('Select one existing graph and a new node ID')
    item = template(catalog, operation, node_id)
    for kind, cls in item['classes'].items():
        if kind in result['classes'] and result['classes'][kind] != cls:
            raise ValueError('Conflicting class alias')
        result['classes'][kind] = cls
    remap = {}
    for key, value in item['pinTemplates'].items():
        existing = next((k for k, v in result['pinTemplates'].items() if v == value), None)
        if existing is None:
            i = len(result['pinTemplates'])
            while f'p{i}' in result['pinTemplates']:
                i += 1
            existing = f'p{i}'
            result['pinTemplates'][existing] = value
        remap[key] = existing
    for pin in item['node']['pins'].values():
        pin['type'] = remap[pin['type']]
    graph['body']['nodes'].append(item['node'])
    # Canonicalize pooled metadata and validate the inserted declaration.
    return compact(native(result))


def compare_materialized(expected, actual):
    """Compare requested values with saved native pins, without persistent intent.

    Only declaration snapshots from the fresh exporter resolve omissions; an
    incorrect saved pin cannot serve as its own expected value.
    """
    expected, actual = copy.deepcopy(expected), copy.deepcopy(actual)
    def identity(g):
        return g['properties'].get('GraphGuid', (g['name'], str(g.get('owner', {}))))
    graphs = {identity(g): g for g in actual['graphs']}
    for graph in expected['graphs']:
        saved_graph = graphs.get(identity(graph), {})
        saved = {n['id']: n for n in saved_graph.get('body', {}).get('nodes', [])}
        for node in graph['body']['nodes']:
            peer = saved.get(node['id'], {})
            if 'arguments' not in node:
                continue
            for alias in node['pins']:
                if not call_arguments.governed(node, alias, expected['pinTemplates']):
                    continue
                if alias not in node['arguments']:
                    defaults = peer.get('declarationDefaults', {})
                    connected = any(l['to'] == node['id'] + '.' + alias for l in graph['body']['links'])
                    if alias not in defaults and not connected:
                        raise ValueError('Missing required argument (no declaration default): ' + alias)
                    # Wired literals are inactive; retain their saved representation.
                    node['arguments'][alias] = defaults.get(alias, peer.get('arguments', {}).get(alias, ''))
    # Native-equal defaults may be omitted in the fresh snapshot. Resolve them
    # independently; explicit-equal author intent does not survive native save.
    for graph in actual['graphs']:
        for node in graph['body']['nodes']:
            if 'arguments' not in node:
                continue
            for alias in node['pins']:
                if call_arguments.governed(node, alias, actual['pinTemplates']) and alias not in node['arguments']:
                    if alias not in node.get('declarationDefaults', {}):
                        raise ValueError('Export omitted an argument without a declaration default: ' + alias)
                    node['arguments'][alias] = node['declarationDefaults'][alias]
    # Legacy sources can still supply literal defaults; compare effective state.
    for document in (expected, actual):
        for graph in document['graphs']:
            for node in graph['body']['nodes']:
                if 'arguments' in node:
                    node.setdefault('defaults', {}).update(node.pop('arguments'))
                    node.pop('declarationDefaults', None)
                if node['kind'] == 'call':
                    for alias, pin in node['pins'].items():
                        if call_arguments.eligible(alias, document['pinTemplates'][pin['type']]):
                            # Native text omits an empty FString DefaultValue;
                            # the explicit exchange snapshot spells it out.
                            node.setdefault('defaults', {}).setdefault(alias, '')
                            key = '__materialized_' + pin['id']
                            document['pinTemplates'][key] = {k:v for k,v in document['pinTemplates'][pin['type']].items() if k != 'AutogeneratedDefaultValue'}
                            pin['type'] = key
                if not node.get('defaults'):
                    node.pop('defaults', None)
    return compare(expected, actual)


def compare(expected, actual):
    """Canonical field comparison; only node.pins mappings have significant key order."""
    def comparison_source(document):
        document = copy.deepcopy(document)
        # Compare pending requests, including explicit overrides. Derived snapshots
        # may change when a selected callee changes. Apply acceptance separately
        # compares effective values through compare_materialized.
        for graph in document['graphs']:
            for node in graph['body']['nodes']:
                if 'arguments' in node:
                    node.pop('declarationDefaults',None)
                for alias, pin in node['pins'].items():
                    if call_arguments.governed(node, alias, document['pinTemplates']):
                        key = '__argument_' + pin['id']
                        document['pinTemplates'][key] = {k:v for k,v in document['pinTemplates'][pin['type']].items() if k != 'AutogeneratedDefaultValue'}
                        pin['type'] = key
        return compact(native(document))
    expected, actual = comparison_source(expected), comparison_source(actual)
    # Older empty-parent sources have no native subobjects. Absence is compatible
    # only with an empty set, never with an omitted nonempty native object tree.
    for document in (expected, actual):
        document.setdefault('nativeDefaults', {'objects': []})
        document.setdefault('componentClassOverrides', [])
        document['componentClassOverrides'].sort(key=lambda row: row['name'].lower())
    differences = []
    def visit(a, b, path):
        if isinstance(a, dict) and isinstance(b, dict):
            # Native pin order can control execution (for example, Sequence outputs).
            if (re.fullmatch(r'/graphs/\d+/body/nodes/\d+/pins', path) and
                    a.keys() == b.keys() and list(a) != list(b)):
                differences.append({'path': path, 'expected': list(a), 'actual': list(b)})
            for key in sorted(set(a) | set(b)):
                if key not in a or key not in b:
                    differences.append({'path': path + '/' + key, 'expected': a.get(key), 'actual': b.get(key)})
                else:
                    visit(a[key], b[key], path + '/' + key)
        elif isinstance(a, list) and isinstance(b, list):
            if len(a) != len(b):
                differences.append({'path': path + '/length', 'expected': len(a), 'actual': len(b)})
            else:
                for i, (left, right) in enumerate(zip(a, b)):
                    visit(left, right, path + '/' + str(i))
        elif a != b:
            differences.append({'path': path, 'expected': a, 'actual': b})
    visit(expected, actual, '')
    return differences


def register_widget(document, name):
    """Allocate editor identity for a newly declared widget/animation; keep all existing GUIDs."""
    result = copy.deepcopy(document)
    validate_components(result)
    widget = result['widget']
    objects = [o for o in widget['objects'] if o['name'] == name and
               (o['outer'] == widget['tree'] or o['id'] in widget.get('animations', []))]
    if len(objects) != 1:
        raise ValueError('Select one declared source widget or animation by name')
    field = 'WidgetVariableNameToGuidMap'
    value = result.setdefault('properties', {}).get(field, '()')
    entries = split_fields(value[1:-1]) if value != '()' else []
    for entry in entries:
        pair = split_fields(entry[1:-1])
        if len(pair) != 2:
            raise ValueError('Invalid widget GUID map')
        if json.loads(pair[0]) == name:
            return result
    entries.append('(' + json.dumps(name, ensure_ascii=False) + ', ' + uuid.uuid4().hex.upper() + ')')
    result['properties'][field] = '(' + ','.join(entries) + ')'
    return result


def relocate(document, asset):
    """Copy a plain Object or function library into a new package, retaining object identity.

    Only known reference fields are rewritten. Unknown fields mentioning the old
    package fail closed; string/text defaults and editor annotations stay literal.
    This is intentionally narrower than arbitrary Unreal property serialization.
    """
    native(document)  # Validate before producing another editable source.
    if document['parent'] not in ('/Script/CoreUObject.Object', '/Script/Engine.BlueprintFunctionLibrary') or any(
            key in document for key in ('root', 'components', 'widget')) or document.get('nativeDefaults', {}).get('objects'):
        raise ValueError('relocate currently supports direct UObject/function library sources without component/widget state')
    pattern = r'/Game/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+'
    old = document['asset']
    if not re.fullmatch(pattern, old) or not isinstance(asset, str) or not re.fullmatch(pattern, asset):
        raise ValueError('relocate requires a /Game package path without an object suffix')
    if old == asset:
        raise ValueError('relocate requires a different destination package')
    own = re.compile(re.escape(old) + r'(?=[.\'"\s)]|$)')
    reference_fields = {'MemberParent', 'MemberScope', 'PinSubCategoryObject',
                        'TerminalSubCategoryObject', 'SignatureClass', 'TargetType',
                        'ClassToSpawn', 'Blueprint', 'MacroGraph', 'SourceClass',
                        'InterfaceClass', 'Enum', 'StructType'}
    literal_fields = {'NodeComment', 'CommentText', 'DefaultTextValue', 'AutogeneratedDefaultValue',
                      'FriendlyName', 'PinFriendlyName', 'Category', 'DataValue', 'DataKey',
                      'Tooltip', 'ToolTip', 'DefaultValue', 'PinDefaultValue'}

    def reference(value):
        return own.sub(lambda _: asset, value)

    def value(text, key='', location=''):
        short = key.rsplit('.', 1)[-1].split('(', 1)[0]
        if short in literal_fields:
            return text
        if short in reference_fields:
            return reference(text)
        if text.startswith('(') and text.endswith(')'):
            parts = split_fields(text[1:-1])
            if any(part.startswith('VarType=') for part in parts):
                variable = fields(text[1:-1])
                updated = properties(variable, location)
                if 'DefaultValue' in variable:
                    updated['DefaultValue'] = typed_default(variable['DefaultValue'], variable, location)
                return '(' + ','.join(f'{k}={v}' for k, v in updated.items()) + ')' if updated != variable else text
            output = []
            for part in parts:
                name, sep, item = part.partition('=')
                output.append(name + sep + value(item, name, location + '.' + name)
                              if sep and re.fullmatch(r'[\w.]+(?:\(\d+\))?', name) else value(part, '', location))
            # Preserve spelling/spacing when there is no actual relocation.
            rewritten = '(' + ','.join(output) + ')'
            return rewritten if output != parts else text
        if own.search(text):
            raise ValueError('Unsupported relocation reference field: ' + location)
        return text

    def properties(items, location):
        return {key: value(text, key, location + '.' + key) for key, text in items.items()}

    def typed_default(text, description, location):
        pin_type = fields(description.get('VarType', '()')[1:-1])
        category = unquote(pin_type.get('PinCategory', '""'))
        container = pin_type.get('ContainerType', 'None')
        if category in ('string', 'text', 'name') and container in ('None', 'Array', 'Set'):
            return text
        terminal = fields(pin_type.get('PinValueType', '()')[1:-1])
        if category in ('string', 'text', 'name') and container == 'Map' and unquote(
                terminal.get('TerminalCategory', '""')) in ('string', 'text', 'name'):
            return text
        if category in ('object', 'class', 'softobject', 'softclass') and container == 'None':
            return reference(text)
        if own.search(text):
            raise ValueError('Unsupported relocation default type: ' + location)
        return text

    result = copy.deepcopy(document)
    result['asset'] = asset
    name = document.get('objectName', old.rsplit('/', 1)[-1])
    if 'objectName' in document or name != asset.rsplit('/', 1)[-1]:
        result['objectName'] = name
    result['properties'] = properties(document['properties'], 'properties')
    descriptions = {}
    for index, var in enumerate(document['variables']):
        name = unquote(var['VarName'])
        descriptions[name] = var
        result['variables'][index] = properties(var, 'variables.' + name)
        if 'DefaultValue' in var:
            result['variables'][index]['DefaultValue'] = typed_default(var['DefaultValue'], var, name)
    result['defaults'] = {key: typed_default(text, descriptions.get(key, {}), 'defaults.' + key)
                          for key, text in document['defaults'].items()}
    result['pinTemplates'] = {key: properties(item, 'pinTemplates.' + key)
                              for key, item in document['pinTemplates'].items()}
    result['dependencies'] = [reference(item) for item in document.get('dependencies', [])]
    for graph in result['graphs']:
        graph['properties'] = properties(graph['properties'], graph['name'])
        for node in graph['body']['nodes']:
            node['properties'] = properties(node['properties'], node['id'])
            for pin in node['pins'].values():
                if 'DefaultObject' in pin:
                    pin['DefaultObject'] = reference(pin['DefaultObject'])
            for alias, text in node.get('defaults', {}).items():
                template = result['pinTemplates'][node['pins'][alias]['type']]
                category = unquote(template.get('PinType.PinCategory', '""'))
                if category in ('object', 'class', 'softobject', 'softclass'):
                    node['defaults'][alias] = reference(text)
                elif category not in ('string', 'text', 'name') and own.search(text):
                    raise ValueError('Unsupported relocation pin default: ' + node['id'] + '.' + alias)
            for index, text in enumerate(node.get('custom', [])):
                prefix, separator, payload = text.partition(' (')
                if prefix == 'CustomProperties UserDefinedPin' and separator and payload.endswith(')'):
                    original = fields(payload[:-1])
                    updated = properties(original, node['id'] + '.UserDefinedPin')
                    if 'PinDefaultValue' in original:
                        updated['PinDefaultValue'] = typed_default(original['PinDefaultValue'],
                            {'VarType': original.get('PinType', '()')}, node['id'] + '.PinDefaultValue')
                    if updated != original:
                        node['custom'][index] = prefix + ' (' + ','.join(f'{k}={v}' for k, v in updated.items()) + ')'
                else:
                    node['custom'][index] = prefix + ' ' + value('(' + payload, '', node['id'] + '.' + prefix) if separator else value(text, '', node['id'])
    # Interfaces/classes are external for this bounded source kind. Never silently
    # retain an unexpected own-package reference there.
    for key in ('interfaces', 'classes'):
        if own.search(json.dumps(result.get(key, {}))):
            raise ValueError('Unsupported relocation reference in ' + key)
    native(result)
    return result


def batch_sources(manifest, folder):
    check_keys(manifest, {'assets'}, 'batch manifest')
    if not isinstance(manifest['assets'], list) or not manifest['assets']:
        raise ValueError('Batch assets must be a nonempty list of compact source paths')
    sources, identities = [], set()
    for path in manifest['assets']:
        if not isinstance(path, str) or not path:
            raise ValueError('Batch source paths must be nonempty strings')
        source = json.loads((folder / path).read_text(encoding='utf-8-sig'))
        if source['asset'] in identities:
            raise ValueError('Duplicate batch asset identity')
        identities.add(source['asset'])
        sources.append(source)
    for source in sources:
        parent_package = source['parent'].split('.', 1)[0]
        if parent_package in identities:
            raise ValueError('Batch parent classes must already exist; import the parent first: ' + parent_package)
    return sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('compact', 'native', 'template', 'add-call', 'use-arguments', 'use-parameter-defaults', 'compare', 'batch-native', 'batch-compare', 'register-widget', 'relocate'))
    parser.add_argument('input', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--operation')
    parser.add_argument('--id')
    parser.add_argument('--graph', default='EventGraph')
    parser.add_argument('--catalog', type=Path)
    parser.add_argument('--actual', type=Path)
    parser.add_argument('--materialized', action='store_true',
                        help='Compare effective values after Unreal save; only for compare/batch-compare')
    parser.add_argument('--asset', help='Destination /Game package for relocate')
    args = parser.parse_args()
    try:
        if args.materialized and args.mode not in ('compare', 'batch-compare'):
            raise ValueError('--materialized requires compare or batch-compare')
        comparator = compare_materialized if args.materialized else compare
        if args.mode in ('template', 'add-call') and (not args.operation or not args.id):
            raise ValueError('template/add-call require --operation and --id')
        if args.mode == 'add-call' and args.catalog is None:
            raise ValueError('add-call requires --catalog')
        if args.mode in ('compare', 'batch-compare') and args.actual is None:
            raise ValueError('compare requires --actual')
        if args.input.resolve() == args.output.resolve():
            raise ValueError('Output must not overwrite input')
        data = json.loads(args.input.read_text(encoding='utf-8-sig'))
        if args.mode == 'relocate':
            if not args.asset:
                raise ValueError('relocate requires --asset')
            if args.output.exists():
                raise ValueError('relocate output must not already exist')
            output = relocate(data, args.asset)
        elif args.mode == 'register-widget':
            if not args.id:
                raise ValueError('register-widget requires --id NAME')
            output = register_widget(data, args.id)
        elif args.mode in ('use-arguments','use-parameter-defaults'):
            graph = select_graph(data, args.graph)
            nodes = [n for n in graph['body']['nodes'] if n['id'] == args.id]
            if len(nodes) != 1:
                raise ValueError(args.mode + ' requires --graph and one existing --id')
            (call_arguments if args.mode == 'use-arguments' else parameter_defaults).enable(nodes[0], data['pinTemplates'])
            output = compact(native(data))
        elif args.mode.startswith('batch-'):
            if any((args.input.parent / path).resolve() == args.output.resolve() for path in data.get('assets', [])):
                raise ValueError('Output must not overwrite a batch source')
            sources = batch_sources(data, args.input.parent)
            if args.mode == 'batch-native':
                output = {'assets': [native(source) for source in sources]}
            else:
                rows = []
                for index, source in enumerate(sources):
                    actual = compact(json.loads((args.actual / f'{index}.native.json').read_text(encoding='utf-8-sig')))
                    diffs = comparator(source, actual)
                    rows.append({'asset': source['asset'], 'equal': not diffs, 'differences': diffs})
                    (args.actual / f'{index}.json').write_text(json.dumps(actual,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                output = {'equal': all(row['equal'] for row in rows), 'assets': rows}
        elif args.mode == 'add-call':
            output = add_call(data, json.loads(args.catalog.read_text(encoding='utf-8-sig')), args.operation, args.id, args.graph)
        elif args.mode == 'compare':
            diffs = comparator(data, json.loads(args.actual.read_text(encoding='utf-8-sig')))
            output = {'equal': not diffs, 'differences': diffs}
        else:
            output = template(data, args.operation, args.id) if args.mode == 'template' else (compact(data) if args.mode == 'compact' else native(data))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps({'output': str(args.output.resolve())}))
        if args.mode == 'compare' and output['differences']:
            parser.exit(1, f'{len(output["differences"])} asset-text differences; see {args.output}\n')
        if args.mode == 'batch-compare' and not output['equal']:
            parser.exit(1, f'Batch asset-text differences; see {args.output}\n')
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.exit(2, f'Cannot convert asset text: {error}\n')


if __name__ == '__main__':
    main()
