"""Review the selected revisions with their own editor support dependencies."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from tools.BlueprintText.blueprint_workspace import OWNER, read, write
from tools.BlueprintText.asset_text_codec import compact
from .test_asset_text_codec import fixture
from tools.BlueprintText import git_review


class GitReviewTests(unittest.TestCase):
    def test_review_distinguishes_unchanged_changed_added_removed(self):
        with tempfile.TemporaryDirectory(dir=OWNER) as directory:
            root = Path(directory)
            old, new = root / 'before.json', root / 'after.json'
            doc = compact(fixture())
            write(old, doc); write(new, doc)
            exports = dict(before={'same': old, 'removed': old}, after={'same': new, 'added': new})
            records = git_review.blueprint_records(['same', 'added', 'removed'], exports)
            self.assertEqual([r['status'] for r in records], ['unchanged', 'added', 'removed'])
            self.assertNotIn('before', records[0])
            doc['defaults']['Amount'] = '2.500000'
            write(new, doc)
            changed = git_review.blueprint_records(['same'], exports)[0]
            self.assertEqual(changed, dict(before=str(old), source=str(new), status='changed'))

    def test_snapshot_rebinds_plugins_and_overlays_to_the_selected_revision(self):
        with tempfile.TemporaryDirectory(dir=OWNER) as directory:
            root = Path(directory)
            revision = Mock()
            revision.repository.root = root / 'repo'
            dest = root / 'snapshot'
            plugin = dict(source='../Support/Test.uplugin', overlays=[dict(source='../Overlay.h')])
            declaration = dest / 'Project/EditorSupport.json'
            write(declaration, dict(schema=1, plugins=[plugin]))
            git_review.snapshot(revision, 'Project/Test.uproject', dest)
            revision.export.assert_called_with([Path('Support'), Path('Overlay.h')], dest)
            bound = read(declaration)['plugins'][0]
            self.assertEqual(Path(bound['source']), dest / 'Support/Test.uplugin')
            self.assertEqual(Path(bound['overlays'][0]['source']), dest / 'Overlay.h')


if __name__ == '__main__':
    unittest.main()
