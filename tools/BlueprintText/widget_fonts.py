"""Collect HUD fonts from stock FontFace exports or explicit local overrides."""
import base64
from dataclasses import dataclass
from pathlib import Path
import sys


def font_key(widget):
    font = widget['props'].get('Font')
    if widget['kind'] != 'TextBlock' or not isinstance(font, dict):
        return None
    value = font.get('FontObject')
    if not value or value == 'None':
        return None
    path = str(value).split("'", 1)[-1].removesuffix("'")
    return path, str(font.get('TypefaceFontName') or 'None')


def export(reader, package, kind, identity):
    result = reader.inspect(package)
    if result.status != 'ok' or result.name != package:
        raise ValueError(f'Incomplete stock package {package}')
    matches = [obj for i, obj in result.exports.items() if obj['Type'] == kind
               and (i == identity if isinstance(identity, int) else obj['Name'] == identity)]
    if len(matches) != 1:
        raise ValueError(f'Expected one stock {kind} in {package}')
    return matches[0]


@dataclass(frozen=True)
class FontFace:
    package: str
    ordinal: int
    name: str
    typeface: str


def resolve(reader, path, requested):
    package, _, name = path.rpartition('.')
    if not package.startswith('/'):
        raise ValueError('Expected a virtual font object path')
    props = export(reader, package, 'Font', name)['Properties']
    if props.get('FontCacheType') != 'EFontCacheType::Runtime':
        raise ValueError('Only runtime composite fonts are supported')
    entries = props['CompositeFont']['DefaultTypeface']['Fonts']
    if not entries:
        raise ValueError('Empty default typeface')
    # FCompositeFontCache::GetDefaultFontData falls back to the primary face.
    entry = next((e for e in entries if e['Name'].casefold() == requested.casefold()), entries[0])
    font = entry['Font']
    if font.get('SubFaceIndex', 0) != 0:
        raise ValueError('Unsupported font collection index')
    face, _, index = font['LocalFontFaceAsset']['ObjectPath'].rpartition('.')
    if not face.startswith('/') or not index.isdecimal():
        raise ValueError('Expected a stock FontFace export reference')
    obj = export(reader, face, 'FontFace', int(index))
    return FontFace(face, int(index), obj['Name'], entry['Name'])


LIMIT = 16 * 1024 * 1024


def check_font(raw):
    if not 12 <= len(raw) <= LIMIT or raw[:4] not in (b'\0\1\0\0', b'OTTO'):
        raise ValueError('Expected a single TrueType or OpenType font')
    return raw


def local_font(root, relative):
    for suffix in ('.ufont', '.ttf', '.otf'):
        file = (root / relative.with_suffix(suffix)).resolve()
        if not file.is_relative_to(root):
            raise ValueError('Font path escapes local resources')
        if not file.is_file():
            continue
        with file.open('rb') as stream:
            if suffix == '.ufont':
                # FFontFaceData starts with a serialized byte array. Later
                # versions may append preprocessed geometry after that array.
                size = int.from_bytes(stream.read(4), 'little', signed=True)
                if not 0 < size <= LIMIT:
                    raise ValueError('Invalid cooked font length')
                raw = stream.read(size)
                if len(raw) != size:
                    raise ValueError('Truncated cooked font')
            else:
                raw = stream.read(LIMIT + 1)
        return check_font(raw), 'local ' + suffix
    raise ValueError(f'No local font for {relative.as_posix()}')


def collect(reader, root, keys, *, key_folder=None):
    resources = []
    payloads = {}
    for path, requested in sorted(keys):
        row = dict(font=path, requested=requested, steamBuildId=reader.steam_build_id)
        try:
            face = resolve(reader, path, requested)
            row.update(face=face.package + '.' + face.name, resolved=face.typeface, export=face.ordinal)
            identity = (face.package, face.ordinal)
            if identity not in payloads:
                if root is None:
                    raw = check_font(reader.font_bytes(face.package, export=face.ordinal,
                                                       key_folder='Latest' if key_folder is None else key_folder))
                    origin = 'game'
                else:
                    relative = Path(reader.resolve(face.package)).with_name(face.name + '.ufont')
                    raw, origin = local_font(root, relative)
                payloads[identity] = dict(origin=origin, data=base64.b64encode(raw).decode('ascii'))
            row.update(payloads[identity])
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as exc:
            row['error'] = str(exc)
        resources.append(row)
    return resources


def stock_fonts(widgets, root=None, *, key_folder=None):
    keys = {key for w in widgets if (key := font_key(w))}
    if not keys:
        return []
    try:
        repo = str(Path(__file__).resolve().parents[2])
        if repo not in sys.path:
            sys.path.insert(0, repo)
        from tools.voyage_tools import Game
        with Game.open().open_assets() as reader:
            return collect(reader, Path(root).resolve() if root else None, keys, key_folder=key_folder)
    except (ImportError, OSError, ValueError, RuntimeError) as exc:
        return [dict(font=path, requested=name, error=f'Stock fonts unavailable: {exc}') for path, name in sorted(keys)]
