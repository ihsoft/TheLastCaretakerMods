"""Parameter and representation boundaries that can silently select or preserve the wrong data."""
import json
from pathlib import Path
import tempfile
import unittest

from pak_files import ROOT, check_list, mappings, prepare, verify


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
        for case in ('valid', 'wrong-mount', 'wrong-bytes'):
            output = self.root / case
            request = prepare(mappings(self.manifest(files)), output)
            readback = output / 'readback'
            for name, content in [('A', b'one'), ('B', b'two')]:
                (readback / name).mkdir(parents=True)
                (readback / name / 'same.bin').write_bytes(content)
            log = output / 'list.log'
            mount = '../../../Wrong/' if case == 'wrong-mount' else '../../../Voyage/'
            log.write_text('LogPakFile: Display: Listing files.pak with mount point "' + mount + '"\n'
                           'LogPakFile: Display: "A/same.bin" offset: 0\n'
                           'LogPakFile: Display: "B/same.bin" offset: 3\n', encoding='utf-8')
            if case == 'wrong-bytes':
                (readback / 'B/same.bin').write_bytes(b'bad')
            if case == 'valid':
                self.assertEqual(verify(request, check_list(request, log))['fileCount'], 2)
                self.assertFalse(readback.exists())
            else:
                with self.assertRaises(ValueError):
                    verify(request, check_list(request, log))
                self.assertTrue(readback.exists())


if __name__ == '__main__':
    unittest.main()
