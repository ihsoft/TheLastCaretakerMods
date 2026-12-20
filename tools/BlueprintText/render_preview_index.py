"""Batch offline graph/widget previews and an index from an explicit asset list.

Manifest: {title?, description?, demo?, assets: [source-path | {
  source?, before?, placeholder?: bool, status?: unchanged|added|changed|removed,
  note?, reviews?: {graph-GUID-or-name: {added?: [id], changed?: [id], removed?: [id]}},
  resources?, beforeResources?
}]}. Paths are relative to the manifest. Changed entries require both snapshots;
removed entries require only before. Node overlays compare represented structure;
this does not simulate behavior or launch Unreal.
Review UI appears only when at least one asset has added/changed/removed status.
Output must be a new or empty directory. Existing input files are never edited.
"""
import argparse
import copy
import json
import subprocess
import sys
from html import escape
from pathlib import Path
from urllib.parse import quote

from graph_review import graph_signature, review_marks
from render_graph import load_graph, review_document, node_lines
from render_widget import render as render_widget
from preview_references import property_references, package as reference_package, label as reference_label
from preview_properties import property_review
from editor_scaffolding import editor_nodes, scaffolding
from graph_hierarchy import graph_key, select_graph, validate_hierarchy
from preview_graph_links import build_catalog, build_callers, displayed as entry_displayed, graph_pages, resolve_calls

STATUSES = ('unchanged', 'added', 'changed', 'removed')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write(path, document):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding='utf-8')


def keys(value, allowed, context):
    if not isinstance(value, dict) or set(value) - set(allowed):
        raise ValueError(f'Invalid or unknown {context} fields')


def graphs(document):
    if any('owner' in g for g in document.get('graphs', [])):
        validate_hierarchy(document)
    result = {}
    for graph in document.get('graphs', []):
        name = graph_key(graph)
        if name in result:
            raise ValueError(f'Duplicate graph: {name}')
        load_graph(document, name)
        result[name] = graph
    return result


def plan(manifest):
    manifest = Path(manifest).resolve()
    data = read(manifest)
    keys(data, {'title', 'description', 'demo', 'assets'}, 'manifest')
    for field in ('title', 'description'):
        if field in data and not isinstance(data[field], str):
            raise ValueError(f'{field} must be text')
    if not isinstance(data.get('demo', False), bool):
        raise ValueError('demo must be boolean')
    if not isinstance(data.get('assets'), list) or not data['assets']:
        raise ValueError('assets must be a nonempty list')
    entries, identities = [], set()
    for item in data['assets']:
        item = {'source': item} if isinstance(item, str) else dict(item)
        keys(item, {'source', 'before', 'placeholder', 'status', 'note', 'reviews', 'resources', 'beforeResources', 'context', 'propertyDefaults'}, 'asset')
        defaults = item.get('propertyDefaults', {})
        if not isinstance(defaults, dict) or any(not isinstance(fields, dict) or
                any(not isinstance(v, str) for v in fields.values()) for fields in defaults.values()):
            raise ValueError('Invalid preview property defaults')
        context = item.get('context')
        if context is not None:
            keys(context, {'asset', 'assetClass', 'role', 'reason', 'selected', 'dependencies', 'referencedBy'}, 'project context')
            for field in ('asset', 'assetClass', 'role', 'reason'):
                if not isinstance(context.get(field), str):
                    raise ValueError('Project context requires text ' + field)
            if not context['asset'] or context['role'] not in ('stub', 'unclassified') or not isinstance(context.get('selected'), bool):
                raise ValueError('Invalid project context identity, role or selection')
            for field in ('dependencies', 'referencedBy'):
                if not isinstance(context.get(field), list) or any(not isinstance(v, str) for v in context[field]):
                    raise ValueError('Project context requires a list of package paths: ' + field)
            if context['role'] == 'stub':
                item['placeholder'] = True
        status = item.get('status', 'unchanged')
        if status not in STATUSES:
            raise ValueError(f'Unknown status: {status}')
        expected = {'removed': {'before'}, 'changed': {'source', 'before'}}.get(status, {'source'})
        if context is not None and not any(k in item for k in ('source', 'before')):
            if status != 'unchanged' or not context['reason']:
                raise ValueError('Informational assets require unchanged status and an explicit reason')
            expected = set()
        if {key for key in ('source', 'before') if key in item} != expected:
            raise ValueError(f'{status} requires exactly these snapshots: {sorted(expected)}')
        if not isinstance(item.get('placeholder', False), bool) or not isinstance(item.get('note', ''), str):
            raise ValueError('placeholder must be boolean; note must be text')
        docs, paths = {}, {}
        for field in expected:
            if not isinstance(item[field], str) or not item[field]:
                raise ValueError(f'{field} must be a file path')
            paths[field] = (manifest.parent / item[field]).resolve()
            docs[field] = read(paths[field])
            if docs[field].get('schema') not in (1, 2) or not docs[field].get('asset'):
                raise ValueError('Expected a compact Blueprint envelope with asset identity')
            graphs(docs[field])
        document = docs.get('source', docs.get('before'))
        asset = document['asset'] if document else context['asset']
        if context and context['asset'] != asset:
            raise ValueError('Project context does not match Blueprint identity')
        if document and document.get('editorRole') == 'stub':
            item['placeholder'] = True
        if asset in identities or any(d['asset'] != asset for d in docs.values()):
            raise ValueError(f'Duplicate or mismatched asset identity: {asset}')
        identities.add(asset)
        reviews = item.get('reviews', {})
        if not isinstance(reviews, dict) or (reviews and status != 'changed'):
            raise ValueError('Per-graph reviews require a changed Blueprint')
        for name, marks in reviews.items():
            review_document(docs['source'], docs['before'], marks, name)
        bundles = {}
        for field, snapshot in (('resources', 'source'), ('beforeResources', 'before')):
            if field in item:
                if snapshot not in docs or not isinstance(item[field], str):
                    raise ValueError(f'{field} requires its matching snapshot and a path')
                bundles[snapshot] = (manifest.parent / item[field]).resolve()
        entries.append(dict(item=item, docs=docs, paths=paths, bundles=bundles, asset=asset, status=status))
    return data, entries


def graph_preview(document, name, directory, stem, marks=None, before=None, asset_context=None, navigation=None, columns=8):
    source = directory / f'{stem}.json'
    write(source, document)
    command = [sys.executable, '-B', str(Path(__file__).with_name('render_graph.py')),
               str(source), '--graph', name, '--output', str(directory / f'{stem}.html'), '--columns', str(columns)]
    if asset_context:
        command += ['--asset-context', str(asset_context)]
    if navigation:
        path = directory / f'{stem}.navigation.json'
        write(path, navigation)
        command += ['--graph-context', str(path)]
    if marks is not None:
        review = directory / f'{stem}.review.json'
        write(review, marks)
        command += ['--review', str(review)]
        if before is not None:
            old = directory / f'{stem}.before.json'
            write(old, before)
            command += ['--before', str(old)]
    completed = subprocess.run(command, capture_output=True, text=True)
    if completed.returncode:
        raise ValueError(f'Graph preview failed for {name}: {completed.stderr.strip()}')
    return directory / f'{stem}.html'


def one_graph(document, graph):
    # Keep each viewer's input small without changing its shared pin/class tables.
    result = {key: value for key, value in document.items() if key != 'graphs'}
    result['graphs'] = [graph]
    return result


def graph_navigation(document, other, key, pages):
    """Links stay in one snapshot; descendants expose changes at their parent call."""
    registry = graphs(document)
    other_registry = graphs(other or {})

    def locally_changed(identity):
        graph = registry[identity]
        return identity not in other_registry or graph_signature(document, graph) != graph_signature(other, other_registry[identity])

    def changed(identity):
        if locally_changed(identity):
            return True
        children = {k for k, g in registry.items() if g.get('owner', {}).get('graph') == identity}
        previous = {k for k, g in other_registry.items() if g.get('owner', {}).get('graph') == identity}
        return children != previous or any(changed(k) for k in children)

    breadcrumbs, cursor = [], registry[key]
    while 'owner' in cursor:
        owner = cursor['owner']
        parent = registry[owner['graph']]
        breadcrumbs.append(dict(name=parent['name'], href=pages[graph_key(parent)] + '#node-' + owner['node']))
        cursor = parent
    breadcrumbs.append(dict(name='Blueprints', href='../index.html'))
    children = {}
    for identity, graph in registry.items():
        if graph.get('owner', {}).get('graph') == key:
            children[graph['owner']['node']] = dict(id=identity, name=graph['name'], href=pages[identity],
                nodes=len(graph['body']['nodes']), changed=identity in other_registry and changed(identity))
    graph = registry[key]
    previous_graph = other_registry.get(key)
    def location(g):
        return tuple(g.get('owner', {}).get(field) for field in ('graph', 'node'))
    moved_from = None
    if previous_graph and location(graph) != location(previous_graph):
        path, cursor = [previous_graph['name']], previous_graph
        while 'owner' in cursor:
            cursor = other_registry[cursor['owner']['graph']]
            path.append(cursor['name'])
        path.append(other['asset'].rsplit('/', 1)[-1])
        moved_from = ' / '.join(reversed(path))
    entry_nodes = [graph['owner']['entry']] if 'owner' in graph else [
        n['id'] for n in graph['body']['nodes']
        if document.get('classes', {}).get(n.get('kind'), n.get('kind', '')).rsplit('.', 1)[-1]
        in ('FunctionEntry', 'K2Node_FunctionEntry')]
    return dict(breadcrumbs=list(reversed(breadcrumbs)), children=children, entryNodes=entry_nodes,
                changed=bool(other) and changed(key), localChanged=bool(other) and locally_changed(key),
                comparisonAvailable=key in other_registry,
                movedFrom=moved_from)


def graph_tree(rows, registry, folded=()):
    def branch(key):
        children = [k for k, g in registry.items() if g.get('owner', {}).get('graph') == key]
        if not children:
            return '<li>' + rows[key] + '</li>'
        return '<li><details open><summary>' + rows[key] + '</summary><ul>' + ''.join(branch(k) for k in children) + '</ul></details></li>'
    roots = [key for key, graph in registry.items() if 'owner' not in graph]
    main = [branch(k) for k in roots if k not in folded]
    extra = [branch(k) for k in roots if k in folded]
    if extra:
        main.append(f'<li class="scaffolding"><details><summary>Editor scaffolding ({len(extra)})</summary>'
                    '<p>Empty event graphs, automatic starter events or construction scripts with no local work. '
                    'Parent construction can still run.</p><ul>' + ''.join(extra) + '</ul></details></li>')
    return main


def searchable_nodes(document, pages, directory, snapshot):
    if not document:
        return []
    registry = {graph_key(g): g for g in document.get('graphs', [])}
    children = {(g['owner']['graph'], g['owner']['node']): g['name']
                for g in registry.values() if 'owner' in g}
    result = []
    for key, graph in registry.items():
        path, cursor = [graph['name']], graph
        while 'owner' in cursor:
            cursor = registry[cursor['owner']['graph']]
            path.append(cursor['name'])
        path.append(document['asset'].rsplit('/', 1)[-1])
        for node in graph['body']['nodes']:
            title = children.get((key, node['id'])) or node_lines(node, set(),
                pin_templates=document.get('pinTemplates', {}), parent=document.get('parent'), wrap=False)[0]
            result.append(dict(id=node['id'], title=title, path=' / '.join(reversed(path)),
                asset=document['asset'], snapshot=snapshot,
                href=directory + '/' + pages[key] + '#node-' + quote(node['id'], safe='')))
    return result


def component_class_summary(docs):
    current = {r['name']: r['class'] for r in docs.get('source', docs.get('before', {})).get('componentClassOverrides', [])}
    before = {r['name']: r['class'] for r in docs.get('before', {}).get('componentClassOverrides', [])}
    rows = []
    for name in sorted(current.keys() | before.keys()):
        value = escape(current.get(name, 'Inherited class'))
        if 'before' in docs and before.get(name) != current.get(name):
            value = escape(before.get(name, 'Inherited class')) + ' → ' + value
        rows.append('<li><code>' + escape(name) + '</code>: ' + value + '</li>')
    heading = 'Native component class overrides' if 'source' in docs else 'Before: native component class overrides'
    return '<p>' + heading + '</p><ul>' + ''.join(rows) + '</ul>' if rows else ''


def generate(manifest, output, columns=8):
    data, entries = plan(manifest)
    reviewing = any(entry['status'] != 'unchanged' for entry in entries)
    output = Path(output).resolve()
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError('Output directory must be new or empty')
    output.mkdir(parents=True, exist_ok=True)
    cards, inventory, other_assets, node_search = [], [], [], []
    anchors = {e['asset']: f'asset-{i:03d}' for i, e in enumerate(entries)}
    asset_context = {e['asset']: dict(stub=e['item'].get('placeholder', False),
                                    missing=e['item'].get('context', {}).get('reason', '').startswith('Missing dependency'),
                                    href='../index.html#' + anchors[e['asset']]) for e in entries}
    asset_context_path = output / 'asset-context.json'
    write(asset_context_path, asset_context)
    graph_catalog = build_catalog(entries)
    callers = build_callers(entries, graph_catalog)

    def reference(target):
        asset = reference_package(target)
        label = escape(reference_label(target, asset_context))
        title = escape(target, quote=True)
        return f'<a href="#{anchors[asset]}" title="{title}">{label}</a>' if asset in anchors else f'<code title="{title}">{label}</code>'

    def link(path, label):
        return f'<a href="{escape(path.relative_to(output).as_posix(), quote=True)}">{escape(label)}</a>'

    for number, entry in enumerate(entries):
        item, docs, status = entry['item'], entry['docs'], entry['status']
        context = item.get('context')
        placeholder = item.get('placeholder', False)
        # A dependency stub's empty editor graphs are not the game's editable logic.
        # Explicitly selected stubs can still be reviewed when editing their contract.
        shown = entry_displayed(entry)
        if not shown:
            reason = context['reason'] or 'Editor stub; game implementation is not present.'
            badge = ' <span class="badge">STUB</span>' if placeholder else ''
            kind = context['assetClass'].rsplit('.', 1)[-1] or 'Not in project'
            other_assets.append(f'<li id="{anchors[entry["asset"]]}" title="{escape(reason, quote=True)}"><code>{escape(entry["asset"])}</code><span>{escape(kind)}{badge}</span></li>')
            inventory.append(dict(asset=entry['asset'], status=status, placeholder=placeholder, graphs=0, displayed=False, context=context))
            continue
        directory = output / f'blueprint-{number:03d}'
        directory.mkdir()
        snapshots, widgets, graph_links = [], [], []
        for snapshot, doc in docs.items():
            saved = directory / f'{snapshot}.json'
            write(saved, doc)
            snapshots.append(link(saved, 'Before source' if snapshot == 'before' else 'Source'))
            if 'widget' in doc:
                tree = next(o for o in doc['widget']['objects'] if o['id'] == doc['widget']['tree'])
                if tree['properties'].get('RootWidget', 'None') == 'None':
                    widgets.append(f'{snapshot.title()}: no local widget layout.')
                else:
                    bundle = entry['bundles'].get(snapshot, entry['paths'][snapshot].with_suffix('.resources') / 'manifest.json')
                    if not bundle.is_file():
                        widgets.append(f'{snapshot.title()}: widget preview needs an exported resource manifest (-PreviewResources).')
                    else:
                        target = directory / f'{snapshot}.widget.html'
                        render_widget(entry['paths'][snapshot], target, bundle)
                        widgets.append(link(target, 'Before widget preview' if snapshot == 'before' else 'Widget preview'))
        current, old = docs.get('source'), docs.get('before')
        if status == 'unchanged' and reviewing:
            old = current
        current_graphs, old_graphs = graphs(current or {}), graphs(old or {})
        names = list(current_graphs) + [n for n in old_graphs if n not in current_graphs]
        current_pages, old_pages = graph_pages(current, old)
        node_search.extend(searchable_nodes(current, current_pages, directory.name, 'Current'))
        node_search.extend(searchable_nodes(old, old_pages, directory.name, 'Before'))
        registry = {n: current_graphs.get(n, old_graphs.get(n)) for n in names}
        def descendant_count(identity):
            return sum(len(g['body']['nodes']) + descendant_count(k) for k, g in registry.items()
                       if g.get('owner', {}).get('graph') == identity)
        rows, folded = {}, set()
        reviews = review_marks(old, current) if old and current else {}
        # Explicit annotations supplement comparison; an incomplete list cannot
        # hide changes visible in the two snapshots.
        for selection, explicit in item.get('reviews', {}).items():
            identity = graph_key(select_graph(current, selection))
            automatic = reviews.get(identity, {})
            reviews[identity] = {status: sorted(set(automatic.get(status, [])) | set(explicit.get(status, [])))
                                 for status in ('added', 'changed', 'removed')}
        for index, name in enumerate(names):
            after = one_graph(current, current_graphs[name]) if name in current_graphs else None
            before = one_graph(old, old_graphs[name]) if name in old_graphs else None
            marks = reviews.get(name)
            displayed = current_graphs.get(name, old_graphs.get(name))
            caption = displayed['name']
            graph_status = None
            if after is None:
                after = copy.deepcopy(before)
                after['graphs'][0]['body'] = {'nodes': [], 'links': []}
                marks = {'removed': [n['id'] for n in old_graphs[name]['body']['nodes']]}
                graph_status = 'removed'
            elif before is None and status in ('added', 'changed'):
                marks = {'added': [n['id'] for n in current_graphs[name]['body']['nodes']]}
                graph_status = 'added'
            navigation = graph_navigation(current, old, name, current_pages) if name in current_graphs else graph_navigation(old, None, name, old_pages)
            if graph_status is None and navigation['comparisonAvailable'] and navigation['changed']:
                graph_status = 'changed'
            # The disclosure is for unchanged editor structure. A review of an
            # actual edit, including deactivating an event, must stay discoverable.
            if (not graph_status and not any((marks or {}).values()) and not navigation['children']
                    and scaffolding(current, displayed)):
                folded.add(name)
            navigation['calls'] = resolve_calls(current, name, graph_catalog['source']) if name in current_graphs else {}
            navigation['beforeCalls'] = resolve_calls(old, name, graph_catalog['before']) if before else {}
            snapshot = 'source' if name in current_graphs else 'before'
            navigation['callers'] = callers[snapshot].get((entry['asset'], name), [])
            target = graph_preview(after, name, directory, f'graph-{index:03d}', marks, before, asset_context_path, navigation, columns)
            links = link(target, caption)
            if graph_status:
                caption_status = ('Nested changes' if graph_status == 'changed' and not navigation['localChanged']
                                  else graph_status.title())
                links += f' <span class="badge {graph_status} graph-status">{caption_status}</span>'
            if navigation.get('movedFrom'):
                previous_location = escape('Previously: ' + navigation['movedFrom'], quote=True)
                links += f' <span class="badge moved graph-status" title="{previous_location}">Moved</span>'
            if before is not None:
                before_navigation = graph_navigation(old, None, name, old_pages)
                before_navigation['calls'] = navigation['beforeCalls']
                before_navigation['callers'] = callers['before'].get((entry['asset'], name), [])
                target = graph_preview(before, name, directory, f'graph-{index:03d}-before', asset_context=asset_context_path,
                    navigation=before_navigation, columns=columns)
                if navigation['comparisonAvailable'] and (navigation['changed'] or navigation.get('movedFrom')):
                    links += ' · ' + link(target, 'Before')
            counted = current_graphs.get(name, old_graphs.get(name))['body']
            version = 'Before' if name not in current_graphs else 'Current'
            descendants = descendant_count(name)
            scope = 'local' if descendants or 'owner' in displayed else 'full'
            extra = f' · {descendants} nested nodes' if descendants else ''
            if name not in folded and not graph_status and current:
                automatic = editor_nodes(current, counted)
                if automatic and len(automatic) < len(counted['nodes']):
                    extra += f' · {len(automatic)} editor nodes hidden'
            stats = f'<span class="graph-stats" title="{version} {scope} graph">{len(counted["nodes"])} nodes · {len(counted["links"])} links{extra}</span>'
            rows[name] = '<span>' + links + '</span>' + stats
        graph_links = graph_tree(rows, registry, folded)
        label = entry['asset'].rsplit('/', 1)[-1]
        placeholder = item.get('placeholder', False)
        warning = '<p class="placeholder-warning">STUB — Editor dependency placeholder; not the complete game asset.</p>' if placeholder else ''
        badge = f'<span class="badge {status}">{status.title()}</span>' if reviewing else ''
        information = ''
        if context:
            scope = 'Selected for editing' if context['selected'] else 'Available for BPT editing'
            badge += f'<span class="badge">{scope}</span>'
            if context['reason']:
                information = f'<p>{escape(context["reason"])}</p>'
        information += property_review(docs, reference, item.get('propertyDefaults'), stub=placeholder, workspace=bool(context))
        information += component_class_summary(docs)
        # These are actual editable fields, never the registry's flat dependency list.
        for snapshot, doc in docs.items():
            uses = [(field, target) for field, target in property_references(doc)
                    if reference_package(target) != entry['asset']]
            if uses:
                heading = 'Before: asset references in properties' if snapshot == 'before' else 'Asset references in properties'
                information += f'<details class="property-references"><summary>{heading}</summary><ul>' + ''.join(
                    '<li><code>' + escape(field) + '</code><span>→ ' + reference(target) + '</span></li>'
                    for field, target in uses) + '</ul></details>'
        cards.append(f'<section id="{anchors[entry["asset"]]}" class="blueprint {status}{" placeholder" if placeholder else ""}" data-status="{status}"><h2>{escape(label)}{badge}</h2><code>{escape(entry["asset"])}</code>{warning}{information}<p>{escape(item.get("note", ""))}</p><ul>{"".join(graph_links)}</ul><p>{" · ".join(widgets)}</p><p>{" · ".join(snapshots)}</p></section>')
        inventory.append(dict(asset=entry['asset'], status=status, placeholder=placeholder, graphs=len(names), displayed=True, **({'context':context} if context else {})))
    counts = {status: sum(e['status'] == status for e in entries) for status in STATUSES}
    legend = ('<nav aria-label="Blueprint review status">' +
              ' '.join(f'<span class="badge {s}">{s.title()}: {counts[s]}</span>' for s in STATUSES) + '</nav>') if reviewing else ''
    template = Path(__file__).with_name('preview_index.html').read_text(encoding='utf-8')
    replacements = dict(TITLE=escape(data.get('title', 'Blueprint previews')), DESCRIPTION=escape(data.get('description', '')),
                        DEMO='<p class="demo">DEMO — fictional changes for review. No mod assets were edited or rebuilt.</p>' if data.get('demo') else '',
                        LEGEND=legend, CARDS=''.join(cards),
                        NODE_SEARCH_DATA=json.dumps(node_search, ensure_ascii=True).replace('<', '\\u003c'),
                        NODE_SEARCH_SCRIPT=Path(__file__).with_name('node_search.js').read_text(encoding='utf-8'),
                        OTHER_ASSETS=('<section class="other-assets"><h2>Other assets (' + str(len(other_assets)) + ')</h2>'
                                      '<p>Reference inventory only. These entries do not expose editable BPT graphs. STUB means an editor placeholder, not the game implementation.</p><ul>'
                                      + ''.join(other_assets) + '</ul></section>') if other_assets else '',
                        REVIEW_NOTICE=' Review badges and colored left borders indicate changes in represented Blueprint state.' if reviewing else '',
                        REVIEW_FOOTER=' Node and nested-graph changes compare the supplied snapshots. Explicit annotations may supplement them; this page does not claim a complete behavioral diff.' if reviewing else '')
    # One substitution pass: user text cannot become another template marker.
    import re
    page = re.sub(r'__(TITLE|DESCRIPTION|DEMO|LEGEND|CARDS|OTHER_ASSETS|REVIEW_NOTICE|REVIEW_FOOTER|NODE_SEARCH_DATA|NODE_SEARCH_SCRIPT)__', lambda m: replacements[m[1]], template)
    (output / 'index.html').write_text(page, encoding='utf-8')
    summary = dict(index=str(output / 'index.html'), mode='review' if reviewing else 'browse', assets=len(entries),
                   editableAssets=len(cards), listedAssets=len(other_assets),
                   graphs=sum(a['graphs'] for a in inventory), counts=counts, items=inventory)
    write(output / 'summary.json', summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--output', required=True, type=Path, help='New or empty preview directory')
    parser.add_argument('--columns', type=int, choices=range(1, 13), default=8,
                        help='Initial target row width in node widths; fragments stay intact')
    args = parser.parse_args()
    try:
        result = generate(args.manifest, args.output, args.columns)
        print(json.dumps({k: v for k, v in result.items() if k != 'items'}))
    except (ValueError, TypeError, KeyError, OSError, StopIteration) as exc:
        parser.exit(2, f'Blueprint preview batch failed: {exc}\n')


if __name__ == '__main__':
    main()
