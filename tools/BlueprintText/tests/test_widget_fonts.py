"""Synthetic cooked font references and resource bundles. No game data needed."""
import base64
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.BlueprintText.render_widget import bundle_fonts, render, widget_tree
from .test_render_widget import fixture
from tools.BlueprintText.widget_fonts import FontFace, collect, local_font, resolve, stock_fonts


FONT = '/Game/UI/Display.Display'
RAW = b'\0\1\0\0' + bytes(12)


class Reader:
    steam_build_id = 'test'

    def __init__(self):
        self.reads = []
        self.payloads = [RAW, b'OTTO' + bytes(12)]
        self.entries = [dict(Name=name, Font=dict(SubFaceIndex=0, LocalFontFaceAsset=dict(
            ObjectPath=f'/Game/UI/Faces.{index}'))) for index, name in enumerate(('Default', 'Bold'))]

    def inspect(self, package):
        if package == '/Game/UI/Display':
            items = {0: dict(Type='Font', Name='Display', Properties=dict(
                FontCacheType='EFontCacheType::Runtime', CompositeFont=dict(DefaultTypeface=dict(Fonts=self.entries))))}
        else:
            items = {i: dict(Type='FontFace', Name=name, Properties={'SourceFilename': 'ignore.ttf'})
                     for i, name in enumerate(('First', 'Second'))}
        return SimpleNamespace(status='ok', name=package, exports=items)

    def resolve(self, package):
        return 'Voyage/Content/UI/Faces.uasset'

    def font_bytes(self, package, *, export, key_folder):
        self.reads.append((package, export, key_folder))
        if self.payloads[export] is None:
            raise ValueError('Missing cooked font')
        return self.payloads[export]


class FontTests(unittest.TestCase):
    def test_named_and_primary_face_use_exact_export_in_package_directory(self):
        reader = Reader()
        self.assertEqual(resolve(reader, FONT, 'bOLD'), FontFace('/Game/UI/Faces', 1, 'Second', 'Bold'))
        self.assertEqual(resolve(reader, FONT, 'Light'), FontFace('/Game/UI/Faces', 0, 'First', 'Default'))
        reader.entries[1]['Font']['SubFaceIndex'] = 1
        with self.assertRaisesRegex(ValueError, 'collection'):
            resolve(reader, FONT, 'Bold')
        with self.assertRaisesRegex(ValueError, 'stock Font'):
            resolve(reader, '/Game/UI/Display.Other', 'Light')

    def test_game_reads_one_payload_per_export_and_isolates_missing_faces(self):
        reader = Reader()
        keys = {(FONT, name) for name in ('Default', 'Light', 'Bold')}
        bold, default, light = collect(reader, None, keys)
        self.assertEqual(reader.reads, [('/Game/UI/Faces', 1, 'Latest'), ('/Game/UI/Faces', 0, 'Latest')])
        collect(reader, None, {(FONT, 'Bold')}, key_folder='Beta')
        self.assertEqual(reader.reads[-1], ('/Game/UI/Faces', 1, 'Beta'))
        self.assertEqual(bold['export'], 1)
        self.assertEqual((bold['origin'], bold['steamBuildId']), ('game', 'test'))
        self.assertEqual(base64.b64decode(bold['data']), reader.payloads[1])
        self.assertEqual(default['data'], light['data'])
        for bad, reason in [(None, 'Missing cooked font'), (b'not a font', 'TrueType')]:
            reader.payloads[1] = bad
            failed, good, _ = collect(reader, None, keys)
            self.assertIn(reason, failed['error'])
            self.assertNotIn('data', failed)
            self.assertEqual(good, default)

    def test_reader_opens_only_for_references_and_missing_game_is_reported(self):
        with patch.dict(sys.modules, {'tools.voyage_tools': SimpleNamespace(Game=SimpleNamespace())}) as modules:
            game = modules['tools.voyage_tools'].Game
            game.open = lambda: self.fail('Unexpected game lookup')
            self.assertEqual(stock_fonts([dict(kind='TextBlock', props={})]), [])
            with patch.object(game, 'open', side_effect=FileNotFoundError('Missing game')):
                label = dict(kind='TextBlock', props={'Font': dict(FontObject=FONT)})
                rows = stock_fonts([label, label])
                self.assertEqual(len(rows), 1)
                self.assertIn('Missing game', rows[0]['error'])

    def test_cooked_array_excludes_geometry_and_rejects_truncation_and_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            file = root / 'Face.ufont'
            count = len(RAW).to_bytes(4, 'little')
            file.write_bytes(count + RAW + b'geometry')
            self.assertEqual(local_font(root, Path(file.name)), (RAW, 'local .ufont'))
            file.write_bytes(count + RAW[:-1])
            with self.assertRaisesRegex(ValueError, 'Truncated'):
                local_font(root, Path(file.name))
            with self.assertRaisesRegex(ValueError, 'escapes'):
                local_font(root, Path('../Face.ufont'))

    def test_optional_font_snapshot_survives_offline_render_and_bad_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            doc = fixture()
            widget = doc['widget']['objects'][-1]
            widget['class'] = '/Script/UMG.TextBlock'
            widget['properties'] = {'Font': f"(FontObject=/Script/Engine.Font'{FONT}',TypefaceFontName=Bold,Size=25)",
                                    'Text': '007'}
            self.assertEqual(widget_tree(doc)[1][-1]['props']['Text'], '007')
            source = root / 'HUD.json'
            source.write_text(json.dumps(doc))
            output, manifest = root / 'HUD.html', root / 'manifest.json'
            manifest.write_text(json.dumps(dict(schema=1, asset=doc['asset'], textures={})))
            with patch('tools.BlueprintText.render_widget.stock_fonts', side_effect=AssertionError):
                legacy = render(source, output, manifest)
            self.assertEqual(legacy['fonts'], 0)
            self.assertIn('system font', legacy['warnings'][0])
            original = manifest.read_bytes()
            game = collect(Reader(), None, {(FONT, 'Bold')})
            with patch('tools.BlueprintText.render_widget.stock_fonts', return_value=game):
                self.assertEqual(render(source, output, manifest, game_fonts=True)['fonts'], 1)
            self.assertEqual(manifest.read_bytes(), original)
            with patch.dict(os.environ, BPT_FONT_ROOT=''), patch('tools.BlueprintText.render_widget.stock_fonts', return_value=game) as stock:
                bundle_fonts(doc, manifest)
                stock.assert_called_once_with(widget_tree(doc)[1], '', key_folder=None)
            self.assertEqual(json.loads(manifest.read_text())['fonts'], game)
            with patch('tools.BlueprintText.render_widget.stock_fonts', side_effect=AssertionError):
                self.assertEqual(render(source, output, manifest)['fonts'], 1)
            face = root / 'Voyage/Content/UI/Second.ttf'
            face.parent.mkdir(parents=True)
            face.write_bytes(RAW)
            reader = Reader()
            local = collect(reader, root, {(FONT, 'Bold')})
            self.assertEqual(reader.reads, [])
            self.assertEqual(local[0]['origin'], 'local .ttf')
            with patch.dict(os.environ, BPT_FONT_ROOT=str(root)), patch('tools.BlueprintText.render_widget.stock_fonts', return_value=local) as stock:
                bundle_fonts(doc, manifest)
                stock.assert_called_once_with(widget_tree(doc)[1], str(root), key_folder=None)
            face.unlink()
            self.assertEqual(render(source, output, manifest)['fonts'], 1)
            self.assertIn(base64.b64encode(RAW).decode(), output.read_text(encoding='utf-8'))
            data = json.loads(manifest.read_text())
            data['fonts'][0]['data'] = 'not base64'
            manifest.write_text(json.dumps(data))
            self.assertEqual(render(source, output, manifest)['fonts'], 0)
            rejection = "PAK key in folder 'Beta' rejected by stock.pak"
            errors = [dict(font=FONT, requested='Bold', error=rejection)]
            with patch.dict(os.environ, BPT_FONT_ROOT=str(root)), patch('tools.BlueprintText.render_widget.stock_fonts', return_value=errors) as stock:
                self.assertEqual(bundle_fonts(doc, manifest, key_folder='Beta'), [rejection])
                stock.assert_called_once_with(widget_tree(doc)[1], None, key_folder='Beta')
            with patch('tools.BlueprintText.render_widget.stock_fonts', return_value=errors) as stock:
                self.assertEqual(render(source, output, manifest, key_folder='Beta')['fonts'], 0)
                stock.assert_called_once()
                self.assertIsNone(stock.call_args.args[1])
                self.assertEqual(stock.call_args.kwargs['key_folder'], 'Beta')
            self.assertIn(rejection, render(source, output, manifest)['warnings'][0])
            self.assertEqual(json.loads(source.read_text()), doc)


if __name__ == '__main__':
    unittest.main()
