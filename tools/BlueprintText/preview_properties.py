"""Offline Blueprint property review. Import evidence never supplies a current value."""
from dataclasses import dataclass
from html import escape
import json
import math
import re
from uuid import UUID

from tools.BlueprintText.editor_scaffolding import scaffolding
from tools.BlueprintText.graph_symbols import object_package, object_path

TAG = 'BlueprintText.ImportEdits'
NUMBER = r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?'
VECTOR = re.compile(r'\(\s*' + r'\s*,\s*'.join(axis + r'\s*=\s*(' + NUMBER + ')' for axis in 'XYZ') + r'\s*\)')


@dataclass
class Owner:
    key: tuple
    label: str
    object_id: str
    properties: dict


def guid(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-fA-F0-9]{32}|[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}', value):
        return None
    result = UUID(value)
    return result.hex if result.int else None


def owners(doc):
    yield Owner(('classDefaults', ''), 'Class defaults', '$cdo', doc.get('defaults', {}))
    if 'root' in doc:
        yield Owner(('root', ''), 'DefaultSceneRoot', '', doc['root'].get('template', {}))
    for row in doc.get('nativeDefaults', {}).get('objects', []):
        path = row['id'].partition(':')[2] or row['name']
        yield Owner(('native', path), path, row['id'], row['properties'])
    objects = doc.get('components', {}).get('objects', [])
    # SCS variable identity lives on the node. Its ComponentTemplate points
    # at the object containing the actual values, even after a rename.
    nodes = {}
    for row in objects:
        if row['class'] == '/Script/Engine.SCS_Node':
            props = row['properties']
            template = object_path(props.get('ComponentTemplate', ''))
            if template:
                nodes[template] = props
    for row in objects:
        if row['class'] in ('/Script/Engine.SCS_Node', '/Script/Engine.SimpleConstructionScript'):
            continue
        node = nodes.get(doc['asset'] + '.' + row['id'], {})
        label = node.get('InternalVariableName') or row['name'].removesuffix('_GEN_VARIABLE')
        identity = guid(node.get('VariableGuid'))
        key = ('component', identity) if identity else ('object', row['id'])
        yield Owner(key, label, row['id'], row['properties'])


def number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def vector(value):
    return isinstance(value, list) and len(value) == 3 and all(number(x) for x in value)


def import_edits(doc):
    raw = next((v for k, v in doc.get('assetMetadata', {}).items() if k.lower() == TAG.lower()), None)
    if raw is None:
        return {}, ''
    try:
        data = json.loads(raw)
    except (TypeError, ValueError, RecursionError):
        return {}, 'Invalid import history.'
    if (not isinstance(data, dict) or type(data.get('schema')) is not int or data['schema'] != 1
            or not isinstance(data.get('edits'), list)):
        return {}, 'Unsupported import history.'
    result = {}
    for edit in data['edits']:
        owner = edit.get('owner') if isinstance(edit, dict) else None
        if not isinstance(owner, dict):
            return {}, 'Invalid import owner.'
        kind, name = owner.get('kind'), owner.get('name')
        identity = ''
        if kind in ('component', 'native') and isinstance(name, str) and name:
            identity = guid(owner.get('guid')) if kind == 'component' else name
            if not identity:
                return {}, 'Invalid component identity.'
        elif kind != 'classDefaults':
            return {}, 'Unknown import owner.'
        field, source = edit.get('property'), edit.get('inheritedFrom')
        before, after = edit.get('before'), edit.get('after')
        if (not isinstance(field, str) or not field or '\0' in field
                or not ((number(before) and number(after)) or (vector(before) and vector(after)))
                or before == after or (source is not None and (not isinstance(source, str) or not source.startswith('/')))):
            return {}, 'Invalid import edit.'
        key = ((kind, identity), field)
        if key in result:
            return {}, 'Duplicate import edit.'
        result[key] = edit
    return result, ''


def default_queries(documents):
    """Resolve local proposals before asking UE for omitted defaults.

    A selected parent may itself have a pending change or a removed override.
    Query its baseline in that case, not the child's still-saved parent value.
    """
    selected = {doc['asset']: doc for doc in documents}
    queries, sources = {}, {}
    for doc in selected.values():
        edits, _ = import_edits(doc)
        if not edits:
            continue
        for owner in owners(doc):
            missing = [name for key, name in edits if key == owner.key and name not in owner.properties]
            for name in missing:
                source = doc
                if owner.object_id == '$cdo':
                    visited = set()
                    while name not in source.get('defaults', {}):
                        parent = object_package(source.get('parent', ''))
                        if parent not in selected or parent in visited:
                            break
                        visited.add(parent)
                        source = selected[parent]
                sources[(doc['asset'], owner.object_id, name)] = source['asset']
                if owner.object_id != '$cdo' or name not in source.get('defaults', {}):
                    fields = queries.setdefault(source['asset'], {}).setdefault(owner.object_id, [])
                    if name not in fields:
                        fields.append(name)
    return queries, sources


def resolved_defaults(sources, views, catalog):
    result = {}
    for (asset, owner, name), source in sources.items():
        baseline = catalog.get(source, {}).get('propertyDefaults', {}).get(owner, {})
        local = views[source].get('defaults', {}) if owner == '$cdo' else {}
        value = local.get(name, baseline.get(name))
        if value is not None:
            result.setdefault(asset, {}).setdefault(owner, {})[name] = value
    return result


def numeric(text):
    if re.fullmatch(NUMBER, text):
        try:
            return int(text) if re.fullmatch(r'[+-]?\d+', text) else float(text)
        except ValueError:
            return None
    match = VECTOR.fullmatch(text)
    if match:
        return [float(x) for x in match.groups()]


def display(value):
    if isinstance(value, list):
        return '(' + ', '.join(display(x) for x in value) + ')'
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def short(text):
    if text is None:
        return 'No local value'
    if re.fullmatch(r'[+-]?\d+\.0+', text):
        return text.split('.')[0]
    return escape(text[:96]) + ('…' if len(text) > 96 else '')


def section(title, rows, style='', limit=12):
    if not rows:
        return ''
    more = ''
    if len(rows) > limit:
        more = f'<details><summary>Show {len(rows) - limit} more</summary>{"".join(rows[limit:])}</details>'
    return f'<div class="prop-section {style}"><h3>{title}</h3>{"".join(rows[:limit])}{more}</div>'


def value_cell(label, text):
    return f'<span><small>{label}</small>{text}</span>'


def line(label, field, values, note=''):
    caption = f'<span><small>{escape(label)}</small><strong>{escape(field)}</strong></span>'
    return f'<div class="prop-line">{caption}<div>{values}</div>{note}</div>'


def history_rows(doc, groups, edits, defaults, reference):
    rows = []
    for (key, field), edit in edits.items():
        matches = [o for o in groups if o.key == key]
        owner = matches[0] if len(matches) == 1 else None
        label = owner.label if owner else edit['owner'].get('name', 'Class defaults')
        raw = owner.properties.get(field) if owner else None
        inherited = owner and raw is None
        if inherited:
            raw = defaults.get(owner.object_id, {}).get(field)
        value = numeric(raw) if raw is not None else None
        valid = vector(value) if vector(edit['after']) else number(value)
        note = ''
        if edit.get('inheritedFrom'):
            note = '<small>Stock value inherited from ' + reference(edit['inheritedFrom']) + '</small>'
        cells = value_cell('Stock', display(edit['before']))
        if not valid or value != edit['after']:
            cells += value_cell('Imported', display(edit['after']))
        if not valid:
            note += '<small class="prop-warning">Check the import record. Owner or value unavailable.</small>'
        current = 'Current'
        if inherited and valid:
            current += ' · inherited' if key[0] == 'classDefaults' else ' · default'
        cells += value_cell(current, short(raw) if valid else 'Unresolved')
        rows.append(line(label, field, cells, note))
    return rows


def exported(groups, title):
    blocks = []
    total = 0
    for group in groups:
        if not group.properties:
            continue
        total += len(group.properties)
        fields = ''.join(f'<dt>{escape(k)}</dt><dd>{escape(v)}</dd>' for k, v in group.properties.items())
        blocks.append(f'<h4 title="{escape(group.object_id)}">{escape(group.label)} · {len(group.properties)}</h4><dl>{fields}</dl>')
    if not total:
        return ''
    return f'<details class="prop-all"><summary>{title} · {total}</summary>{"".join(blocks)}</details>'


def workspace_rows(previous, groups):
    def flatten(items):
        return {(o.key, k): (o.label, v) for o in items for k, v in o.properties.items()}
    old, new = flatten(previous), flatten(groups)
    rows = []
    for key in dict.fromkeys([*new, *old]):
        label = (new.get(key) or old[key])[0]
        before, current = old.get(key, ('', None))[1], new.get(key, ('', None))[1]
        if before != current:
            rows.append(line(label, key[1], value_cell('Before', short(before)) + value_cell('Current', short(current))))
    return rows


def simple_values(groups):
    values = []
    for group in groups:
        for field, text in group.properties.items():
            if field == 'bVisualizeComponent' and group.label == 'DefaultSceneRoot':
                continue
            if text in ('True', 'False') or re.fullmatch(NUMBER, text):
                values.append((group.label, field, short(text)))
    if not values:
        return ''

    def chips(items):
        result = []
        previous = None
        for label, field, value in items:
            if previous != label:
                result.append(f'<h4>{escape(label)}</h4>')
                previous = label
            result.append(f'<span>{escape(field)} <b>{value}</b></span>')
        return ''.join(result)

    limit = 12
    html = chips(values[:limit])
    if len(values) > limit:
        html += f'<details><summary>Show {len(values) - limit} more</summary>{chips(values[limit:])}</details>'
    return section('Current values', [html], 'prop-values')


def property_review(docs, reference, defaults=None, stub=False, workspace=False):
    doc, before = docs.get('source'), docs.get('before')
    if (doc or before).get('schema') != 2:
        return ''
    if not doc:
        return exported(list(owners(before)), 'Before · exported properties')
    groups = list(owners(doc))
    edits, warning = import_edits(doc)
    html = f'<p class="prop-warning">{warning} Stock comparison unavailable.</p>' if warning else ''
    html += section('Import history', history_rows(doc, groups, edits, defaults or {}, reference), 'prop-stock')
    if before:
        previous = list(owners(before))
        changes = workspace_rows(previous, groups)
        html += section('Workspace changes' if workspace else 'Property changes', changes, 'prop-work')
    if not edits and not stub and all(scaffolding(doc, graph) for graph in doc.get('graphs', [])):
        html += simple_values(groups)
    html += exported(groups, 'All exported class and component values')
    if before and changes:
        html += exported(previous, 'Before · exported values')
    return html
