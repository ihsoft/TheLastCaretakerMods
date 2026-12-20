"""Offline widget-tree preview from schema-2 JSON and Unreal-exported resources."""
import argparse
import base64
import json
import math
import os
import struct
from pathlib import Path

if __package__:
    from .asset_text_codec import split_fields
    from .widget_fonts import LIMIT, check_font, font_key, stock_fonts
else:
    from asset_text_codec import split_fields
    from widget_fonts import LIMIT, check_font, font_key, stock_fonts


def parse(value):
    """Read the native-text subset needed for layout; retain unknown values."""
    if not isinstance(value, str):
        return value
    if value.startswith('(') and value.endswith(')'):
        fields = split_fields(value[1:-1])
        if all('=' in f for f in fields):
            return {k: parse(v) for k, v in (f.split('=', 1) for f in fields)}
        return [parse(f) for f in fields]
    if value.startswith(('NSLOCTEXT(', 'INVTEXT(')):
        return parse(split_fields(value[value.index('(') + 1:-1])[-1])
    if value.startswith('"'):
        return json.loads(value)
    if value in ('True', 'False'):
        return value == 'True'
    try:
        number = float(value)
        return number if math.isfinite(number) else value
    except ValueError:
        return value


def resource_path(value):
    # Accept native Class'/Package.Object' and plain object paths.
    value = str(value)
    return value.split("'", 1)[1][:-1] if "'" in value and value.endswith("'") else value


def widget_tree(document):
    if document.get('schema') != 2 or 'widget' not in document:
        raise ValueError('Expected schema-2 source with a widget object tree')
    objects = {}
    for obj in document['widget']['objects']:
        if obj['id'] in objects:
            raise ValueError(f"Duplicate widget object: {obj['id']}")
        objects[obj['id']] = obj
    asset = document['asset']
    prefix = asset + '.'

    def ref(value):
        path = resource_path(parse(value))
        key = path[len(prefix):] if path.startswith(prefix) else path
        if key not in objects:
            raise ValueError(f'Unresolved widget reference: {value}')
        return key

    widgets, seen = [], set()
    root = ref(objects[document['widget']['tree']]['properties']['RootWidget'])
    pending = [(root, {}, None)]
    while pending:
        key, slot, parent = pending.pop()
        if key in seen:
            raise ValueError(f'Cycle or multiple parents in widget tree: {key}')
        seen.add(key)
        obj = objects[key]
        props = {k: parse(v) for k, v in obj['properties'].items()}
        # Numeric display text can include meaningful leading zeros or units.
        if obj['class'].endswith('.TextBlock') and isinstance(props.get('Text'), (int, float)):
            props['Text'] = obj['properties']['Text']
        item = dict(id=key, name=obj['name'], kind=obj['class'].split('.')[-1],
                    props=props, raw=obj['properties'], slot=slot, parent=parent, children=[])
        widgets.append(item)
        slots = obj['properties'].get('Slots', '()')
        if not slots.startswith('(') or not slots.endswith(')'):
            raise ValueError(f'Malformed Slots: {key}')
        children = []
        for value in split_fields(slots[1:-1]):
            slot_obj = objects[ref(value)]
            content = slot_obj['properties'].get('Content', 'None')
            if content == 'None':
                continue
            child = ref(content)
            item['children'].append(child)
            children.append((child, {k: parse(v) for k, v in slot_obj['properties'].items()}, key))
        pending.extend(reversed(children))
    return root, widgets


def font_warnings(rows):
    return sorted({str(row['error']) for row in rows if isinstance(row, dict) and 'error' in row}) if isinstance(rows, list) else []


def bundle_fonts(document, manifest, *, key_folder=None):
    """Enrich only a newly produced resource manifest, never a saved snapshot."""
    tree = document.get('widget')
    if not tree or not manifest.is_file():
        return []
    objects = tree['objects']
    if not any(o['class'].endswith('.TextBlock') for o in objects):
        return []
    root = next((o['properties'].get('RootWidget') for o in objects if o['id'] == tree['tree']), None)
    if not root or root == 'None':
        return []
    data = json.loads(manifest.read_text(encoding='utf-8-sig'))
    if data.get('asset') != document['asset']:
        return []
    local = os.environ.get('BPT_FONT_ROOT') if key_folder is None else None
    fonts = stock_fonts(widget_tree(document)[1], local, key_folder=key_folder)
    if fonts:
        data['fonts'] = fonts
        manifest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return font_warnings(fonts)


def load_resources(path, asset):
    manifest = json.loads(path.read_text(encoding='utf-8-sig'))
    return textures_from_manifest(path, asset, manifest)


def textures_from_manifest(path, asset, manifest):
    if manifest.get('schema') != 1 or manifest.get('asset') != asset:
        raise ValueError('Preview resource manifest schema/asset does not match the widget source')
    textures = {}
    folder = path.parent.resolve()
    for resource, item in manifest['textures'].items():
        file = (folder / item['file']).resolve()
        if not file.is_relative_to(folder):
            raise ValueError(f'Resource file escapes bundle: {item["file"]}')
        raw = file.read_bytes()
        if len(raw) < 24 or raw[:8] != b'\x89PNG\r\n\x1a\n':
            raise ValueError(f'Expected exported PNG: {file}')
        width, height = struct.unpack('>II', raw[16:24])
        if (width, height) != (item['width'], item['height']) or not width or not height:
            raise ValueError(f'PNG dimensions differ from resource manifest: {file}')
        textures[resource] = dict(src='data:image/png;base64,' + base64.b64encode(raw).decode('ascii'),
                                  width=width, height=height, source=resource)
    return textures, manifest.get('unsupported', [])


def bind_fonts(widgets, rows, warnings):
    faces = []
    assigned = {}
    if not isinstance(rows, list):
        rows = []
    for widget in widgets:
        key = font_key(widget)
        if not key:
            continue
        if key not in assigned:
            matches = [r for r in rows if isinstance(r, dict) and (r.get('font'), r.get('requested')) == key]
            try:
                if len(matches) != 1:
                    raise ValueError('Missing or ambiguous font in preview resources')
                row = matches[0]
                if 'error' in row:
                    raise ValueError(str(row['error']))
                if not all(isinstance(row.get(k), str) and row[k] for k in ('face', 'resolved', 'origin')):
                    raise ValueError('Missing face identity')
                if not isinstance(row.get('data'), str) or len(row['data']) > 4*((LIMIT+2)//3):
                    raise ValueError('Invalid font payload')
                check_font(base64.b64decode(row['data'], validate=True))
                assigned[key] = len(faces)
                faces.append(row)
            except ValueError as exc:
                warnings.append(f'{key[0]} ({key[1]}): {exc}. Using system font.')
                assigned[key] = None
        widget['fontIndex'] = assigned[key]
    return faces


def render(source, output, resources=None, *, font_root=None, game_fonts=False, key_folder=None):
    if font_root and key_folder is not None:
        raise ValueError('--key-folder cannot be combined with --font-root')
    source, output = Path(source), Path(output)
    if source.resolve() == output.resolve():
        raise ValueError('Output must not overwrite widget source')
    document = json.loads(source.read_text(encoding='utf-8-sig'))
    root, widgets = widget_tree(document)
    manifest = Path(resources) if resources else source.with_suffix('.resources') / 'manifest.json'
    bundle = json.loads(manifest.read_text(encoding='utf-8-sig'))
    textures, unsupported = textures_from_manifest(manifest, document['asset'], bundle)
    # Retain the original resource strings for inspection; the viewer lookup uses them.
    lookup = {}
    warnings = [f"{item['resource']}: {item['reason']}" for item in unsupported]
    refresh_fonts = game_fonts or font_root or key_folder is not None
    rows = stock_fonts(widgets, font_root, key_folder=key_folder) if refresh_fonts else bundle.get('fonts', [])
    fonts = bind_fonts(widgets, rows, warnings)
    supported = {'InvalidationBox', 'CanvasPanel', 'HorizontalBox', 'VerticalBox',
                 'ScaleBox', 'TextBlock', 'Image', 'RadialSlider'}
    for widget in widgets:
        if widget['kind'] not in supported:
            warnings.append(f"{widget['name']}: {widget['kind']} is a placeholder; custom content is not expanded")
        brush = widget['props'].get('Brush', {})
        resource = brush.get('ResourceObject')
        if resource and resource != 'None':
            path = resource_path(resource)
            if path in textures:
                lookup[resource] = textures[path]
            else:
                warnings.append(f"{widget['name']}: no preview image for {path}")
    data = dict(asset=document['asset'], source=str(source), root=root, widgets=widgets,
                textures=lookup, fonts=fonts, fontWarnings=font_warnings(rows), warnings=sorted(set(warnings)))
    template = Path(__file__).with_name('widget_viewer.html').read_text(encoding='utf-8')
    html = template.replace('__DATA__', json.dumps(data, ensure_ascii=False, allow_nan=False).replace('<', '\\u003c'))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding='utf-8')
    return dict(html=str(output), widgets=len(widgets), textures=len(lookup), fonts=len(fonts), warnings=data['warnings'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--resources', type=Path, help='Manifest; default: <source stem>.resources/manifest.json')
    parser.add_argument('--key-folder', help='Read game fonts using this local PAK key folder instead of Latest')
    fonts = parser.add_mutually_exclusive_group()
    fonts.add_argument('--game-fonts', action='store_true', help='Read fonts from the installed game instead of the saved snapshot')
    fonts.add_argument('--font-root', type=Path, help='Resolve stock font identities using local cooked paths under this directory')
    args = parser.parse_args()
    try:
        print(json.dumps(render(**vars(args))))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(2, f'Widget preview failed: {exc}\n')


if __name__ == '__main__':
    main()
