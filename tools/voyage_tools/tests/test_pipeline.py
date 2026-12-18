"""Exercise project preparation and staging boundaries without an editor or game."""
from contextlib import nullcontext
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.UnrealEditorSupport.host import EditorHost
from .. import project
from ..build import BuildRun
from ..paths import REPO
from ..project_mod import _stage_cooked, cook_selection


class PipelineTests(unittest.TestCase):
    def setUp(self):
        owner = REPO / 'Tmp/tests'
        owner.mkdir(exist_ok=True, parents=True)
        self.repo = Path(self.enterContext(tempfile.TemporaryDirectory(dir=owner)))
        self.mod = self.repo / 'mods/Example'
        self.source = self.mod / 'Project'
        (self.source / 'Content').mkdir(parents=True)
        (self.source / 'Voyage.uproject').write_text('{}')
        (self.source / 'Content/Owned.uasset').write_bytes(b'changed')
        (self.source / 'Tests').mkdir()
        (self.source / 'Tests/ValidateEditor.py').touch()
        (self.mod / 'version.txt').write_text('0')
        self.root = self.repo / 'Tmp/Example'
        self.enterContext(patch.object(project, 'REPO', self.repo))
        self.enterContext(patch.object(project, 'engine_slot', return_value=nullcontext()))
        self.enterContext(patch('tools.voyage_tools.project_mod.engine_slot', return_value=nullcontext()))

    def test_editor_failures_keep_copy_and_report(self):
        def run(*args, env, **kwargs):
            root = Path(env['VOYAGE_EDITOR_TEST_RUN'])
            if root.name != 'missing':
                (root / 'editor-validation.json').write_text(json.dumps({'status': root.name}))
            return SimpleNamespace(returncode=int(root.name == 'nonzero'))

        with patch.object(project, 'prepare_blueprints', return_value={}) as prepare, \
                patch.object(project.subprocess, 'run', side_effect=run) as editor:
            for case in ('missing', 'failed', 'nonzero', 'prepare', 'passed'):
                with self.subTest(case=case):
                    root = self.root / case
                    def check():
                        return project.run_editor_tests('Example', engine_root=self.repo, output_root=root)
                    editor.reset_mock()
                    prepare.side_effect = RuntimeError('no provider') if case == 'prepare' else None
                    if case == 'passed':
                        self.assertTrue(Path(check()['reportPath']).is_file())
                        self.assertFalse((root / 'Project').exists())
                    else:
                        with self.assertRaises((RuntimeError, FileNotFoundError)):
                            check()
                        self.assertTrue((root / 'Project/Voyage.uproject').is_file())
                        if case == 'prepare':
                            editor.assert_not_called()

    def test_selection_checks_inventory_and_prepares_before_cook(self):
        with BuildRun.create(self.mod, repo=self.repo) as run, \
                patch.object(EditorHost, 'require_cook_target'), \
                patch.object(project, 'prepare_blueprints', side_effect=ValueError('MissingCompiler')) as prepare, \
                patch('tools.voyage_tools.project_mod.cook_assets') as cook:
            copy = project.copy_project(self.mod, run.scratch / 'Project')
            def select(*packages):
                cook_selection(run, copy, self.repo, packages, run.root / 'workspace')
            for names in ((), ('/Game/Owned', '/Game/owned'), ('/Game/Missing',), ('/Game/../Owned',)):
                with self.assertRaises(ValueError):
                    select(*names)
            prepare.assert_not_called()
            with self.assertRaisesRegex(ValueError, 'MissingCompiler'):
                select('/Game/Owned')
            cook.assert_not_called()
            prepare.side_effect = None
            prepare.return_value = {'status': 'prepared'}
            select('/Game/Owned')
            cook.assert_called_once()
            self.assertTrue((run.root / 'prepare.json').is_file())

    def test_failed_import_stops_staging_even_after_zero_exit(self):
        with BuildRun.create(self.mod, repo=self.repo) as run:
            copy = project.copy_project(self.mod, run.scratch / 'Project')
            cooked = copy.parent / 'Saved/Cooked/Windows/Voyage/Content'
            cooked.mkdir(parents=True)
            for suffix in ('.uasset', '.uexp'):
                (cooked / ('Owned' + suffix)).write_bytes(b'cooked')
            log = run.root / 'cook.log'
            log.write_text('LogLinker: Warning: Owned.uasset: VerifyImport: Failed to find script package MissingCompiler')
            with self.assertRaisesRegex(RuntimeError, 'Owned.uasset.*MissingCompiler'):
                _stage_cooked(run, copy, ['/Game/Owned'], log)
            self.assertFalse(any(run.stage.iterdir()))
            log.write_text('LogTemp: Warning: harmless fixture warning')
            _stage_cooked(run, copy, ['/Game/Owned'], log)
            self.assertTrue((run.stage / 'Voyage/Content/Owned.uexp').is_file())
