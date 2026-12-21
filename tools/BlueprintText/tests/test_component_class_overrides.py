"""Native component class substitutions survive exchange and remain visible in review."""
import copy
import unittest
from tools.BlueprintText import asset_text_codec as codec
from .test_asset_text_codec import fixture
from tools.BlueprintText.render_preview_index import component_class_summary


class ComponentClassOverrideTests(unittest.TestCase):
    def test_roundtrip_and_change_detection(self):
        base = codec.compact(fixture())
        edited = copy.deepcopy(base)
        edited['componentClassOverrides'] = [{'name': 'ModuleComponent', 'class': '/Script/Voyage.VoyageCustomModuleComponent'}]
        self.assertEqual(codec.compact(codec.native(edited)), edited)
        self.assertTrue(any('componentClassOverrides' in d['path'] for d in codec.compare(base, edited)))
        self.assertEqual(codec.compare(base, dict(base, componentClassOverrides=[])), [])

    def test_invalid_identity_rejected(self):
        for rows in ([{'name': 'Module', 'class': '/Game/Component.Component_C'}],
                     [{'name': 'Module.Nested', 'class': '/Script/Game.Component'}],
                     [{'name': 'Module', 'class': '/Script/Game.Component'},
                      {'name': 'module', 'class': '/Script/Game.Component'}]):
            doc = codec.compact(fixture());doc['componentClassOverrides'] = rows
            with self.subTest(rows=rows), self.assertRaises(ValueError): codec.native(doc)

    def test_preview_displays_replacement_and_return_to_inheritance(self):
        old = {'componentClassOverrides': [{'name': 'ModuleComponent', 'class': '/Script/Game.Custom'}]}
        html = component_class_summary({'source': {}, 'before': old})
        self.assertIn('ModuleComponent', html)
        self.assertIn('/Script/Game.Custom', html)
        self.assertIn('Inherited class', html)
        self.assertEqual(component_class_summary({'source': {}}), '')


if __name__ == '__main__': unittest.main()
