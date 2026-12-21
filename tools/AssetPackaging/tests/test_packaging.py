"""Parameter and representation boundaries that can silently select or preserve the wrong data."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from ..pak_files import ROOT, mappings, prepare, verify


class PackagingTests(unittest.TestCase):
    def setUp(self):
        parent = ROOT / 'Tmp/tests/asset-packaging'
        parent.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=parent)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def manifest(self, files):
        path = self.root / 'files.json'
        path.write_text(json.dumps({'schemaVersion': 1, 'files': files}), encoding='utf-8')
        return path

    def test_mount_paths_reject_aliases_before_creating_output(self):
        (self.root / 'a.bin').write_bytes(b'one')
        base = {'source': 'a.bin', 'mountPath': '../../../Voyage/Mods/Example/a.bin'}
        invalid = ['../../escape', '../../../Voyage/../escape', '../../../Voyage/a\n.bin',
                   '../../../Voyage/CON', '../../../Voyage/a\\b.bin']
        cases = [[dict(base, mountPath=path)] for path in invalid]
        cases += [[base, dict(base, mountPath=base['mountPath'].upper())],
                  [base, dict(base, mountPath=base['mountPath'] + '/child')],
                  [dict(base, source='missing')]]
        for files in cases:
            output = self.root / 'rejected'
            with self.assertRaises(ValueError):
                prepare(mappings(self.manifest(files)), output)
            self.assertFalse(output.exists())

    def test_mount_and_bytes_both_matter(self):
        (self.root / 'a.bin').write_bytes(b'one')
        (self.root / 'b.bin').write_bytes(b'two')
        files = [{'source': 'a.bin', 'mountPath': '../../../Voyage/A/same.bin'},
                 {'source': 'b.bin', 'mountPath': '../../../Voyage/B/same.bin'}]
        request = prepare(mappings(self.manifest(files)), self.root / 'pak')
        data = {'Voyage/B/same.bin': b'two', 'Voyage/A/same.bin': b'one'}
        reader = Mock(mount_point='Wrong/')
        reader.inventory.return_value = [Mock(path=path) for path in data]
        reader.read_bytes.side_effect = data.__getitem__
        with self.assertRaisesRegex(ValueError, 'mount point'):
            verify(request, reader)
        reader.mount_point = 'Voyage/'
        reader.inventory.return_value.append(Mock(path='Voyage/extra.bin'))
        with self.assertRaisesRegex(ValueError, 'extra.bin'):
            verify(request, reader)
        reader.read_bytes.assert_not_called()
        reader.inventory.return_value.pop()
        result = verify(request, reader)
        self.assertEqual(result['mountPoint'], '../../../Voyage/')
        self.assertEqual(result['fileCount'], 2)
        data['Voyage/B/same.bin'] = b'bad'
        with self.assertRaisesRegex(ValueError, 'bytes differ: Voyage/B/same.bin'):
            verify(request, reader)


if __name__ == '__main__':
    unittest.main()
