"""Transaction/capability tests with synthetic DLL bytes; engine tests are separate."""
import json
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
import shutil
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tools.UnrealEditorSupport import editor_support as support, prepare


class SupportTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(support, 'current_host', return_value=support.EditorHost.WINDOWS))
        scratch = support.ROOT / 'Tmp/UnrealEditorSupport/tests'
        scratch.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        self.root = Path(self.temp.name)
        self.engine = self.root / 'engine'
        support.write(self.engine / 'Engine/Binaries/Win64/UnrealEditor.modules', {'BuildId': 'test-editor'})
        self.project = self.root / 'consumer/Example.uproject'
        support.write(self.project, {'FileVersion': 3, 'Description': 'Preserve this', 'Plugins': []})
        self.original = self.project.read_bytes()
        self.package = self.root / 'package'
        self.package.mkdir()
        support.write(self.package / 'ExampleSupport.uplugin', {'FileVersion': 3, 'Modules': [
            {'Name': 'ExampleNative', 'Type': 'Runtime', 'LoadingPhase': 'Default'}]})
        support.write(self.package / 'Binaries/Win64/UnrealEditor.modules',
                      {'BuildId': 'test-editor', 'Modules': {'ExampleNative': 'UnrealEditor-ExampleNative.dll'}})
        (self.package / 'Binaries/Win64/UnrealEditor-ExampleNative.dll').write_bytes(b'fake binary, only for transaction tests')
        self.inventory()
        self.output = self.root / 'output'
        self.output.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def inventory(self, schema=1):
        support.write(self.package / support.MANIFEST, dict(kind=support.KIND, schema=schema, plugin='ExampleSupport',
            modules=['ExampleNative'], engineBuildId='test-editor',
            files={n: len(b) for n, b in support.tree(self.package).items() if n != support.MANIFEST}))

    def attach(self, loader=lambda *args: None):
        return support.attach(self.project, self.package, self.engine, self.output, loader)

    def test_first_attach_and_idempotence(self):
        self.assertEqual(self.attach(), 'prepared')
        before = support.tree(self.project.parent)
        self.assertEqual(self.attach(), 'unchanged')
        self.assertEqual(support.tree(self.project.parent), before)
        self.assertEqual(support.read(self.project)['Description'], 'Preserve this')

    def test_uncooked_node_provider_attaches_and_keeps_precompiled_editor_boundary(self):
        path=self.package/'ExampleSupport.uplugin'
        descriptor=support.read(path);descriptor['Modules'][0]['Type']='UncookedOnly'
        support.write(path,descriptor);self.upgrade()
        self.assertEqual(self.attach(),'prepared')
        self.assertEqual(support.read(self.project.parent/'Plugins/ExampleSupport/ExampleSupport.uplugin')['Modules'][0]['Type'],'UncookedOnly')
        self.assertIn('TargetType.Editor',support.precompiled_rules('ExampleNative'))

    def upgrade(self):
        rule = self.package / 'Source/ExampleNative/ExampleNative.Build.cs'
        rule.parent.mkdir(parents=True)
        rule.write_bytes(support.precompiled_rules('ExampleNative').encode('utf-8'))
        self.inventory(support.PACKAGE_SCHEMA)
        return rule

    def test_legacy_package_upgrades_and_reuses_precompiled_rules(self):
        self.attach()
        self.upgrade()
        self.assertEqual(self.attach(), 'prepared')
        self.assertEqual(self.attach(), 'unchanged')

    def test_rule_tampering_and_missing_rule_rejected_before_mutation(self):
        rule = self.upgrade()
        rule.write_bytes(b'// not the precompiled contract')
        self.inventory(support.PACKAGE_SCHEMA)
        with self.assertRaisesRegex(ValueError, 'precompiled module rules'):
            self.attach()
        rule.unlink()
        self.inventory(support.PACKAGE_SCHEMA)
        with self.assertRaisesRegex(ValueError, 'precompiled module rules'):
            self.attach()
        self.assertEqual(self.project.read_bytes(), self.original)

    def test_failed_schema_upgrade_restores_legacy_package(self):
        self.attach()
        before = support.tree(self.project.parent)
        self.upgrade()
        def fail(*args):
            raise RuntimeError('upgrade load failure')
        with self.assertRaisesRegex(RuntimeError, 'upgrade load'):
            self.attach(fail)
        self.assertEqual(support.tree(self.project.parent), before)

    def test_load_probe_enables_all_attached_plugins_in_one_editor(self):
        def runner(command, **kwargs):
            self.assertIn('-EnablePlugins=PythonScriptPlugin,ExampleSupport,OtherSupport', command)
            self.assertFalse(any(str(arg).startswith('-DisablePlugins=') for arg in command))
            support.write(self.output / 'loaded.json', {'status': 'passed', 'modules': ['ExampleNative', 'Other']})
        with patch.object(support.launch, '_run', side_effect=runner) as run:
            support.probe(self.project, self.engine, ['ExampleNative', 'Other'], self.output,
                          plugins=('ExampleSupport', 'OtherSupport'))
        run.assert_called_once()

    def test_probe_exclusion_is_process_local_and_keeps_target_enabled(self):
        before = self.project.read_bytes()
        def runner(command, **kwargs):
            self.assertIn('-EnablePlugins=PythonScriptPlugin,ExampleSupport', command)
            self.assertIn('-DisablePlugins=PendingProvider', command)
            support.write(self.output / 'loaded.json', {'status': 'passed', 'modules': ['ExampleNative']})
        with patch.object(support.launch, '_run', side_effect=runner):
            support.probe(self.project, self.engine, ['ExampleNative'], self.output,
                          plugins=('ExampleSupport',), disabled_plugins=('PendingProvider',))
        self.assertEqual(self.project.read_bytes(), before)
        for excluded in ('ExampleSupport', 'pythonscriptplugin', 'One,Two'):
            with self.subTest(excluded=excluded), self.assertRaises(ValueError):
                support.probe(self.project, self.engine, ['ExampleNative'], self.output,
                              plugins=('ExampleSupport',), disabled_plugins=(excluded,))

    def test_wrong_editor_build_before_mutation(self):
        support.write(self.engine / 'Engine/Binaries/Win64/UnrealEditor.modules', {'BuildId': 'other'})
        with self.assertRaisesRegex(ValueError, 'another editor build'):
            self.attach()
        self.assertEqual(self.project.read_bytes(), self.original)
        self.assertFalse((self.project.parent / 'Plugins').exists())

    def test_missing_dll(self):
        (self.package / 'Binaries/Win64/UnrealEditor-ExampleNative.dll').unlink()
        with self.assertRaises(ValueError):
            self.attach()

    def test_unexpected_source(self):
        (self.package / 'unexpected.cpp').write_text('source')
        self.inventory()
        with self.assertRaisesRegex(ValueError, 'unsupported source'):
            self.attach()

    def test_module_manifest_disagreement(self):
        support.write(self.package / 'Binaries/Win64/UnrealEditor.modules', {'BuildId': 'test-editor', 'Modules': {}})
        self.inventory()
        with self.assertRaisesRegex(ValueError, 'disagrees'):
            self.attach()

    def test_unmanaged_plugin_preserved(self):
        existing = self.project.parent / 'Plugins/ExampleSupport/Keep.txt'
        existing.parent.mkdir(parents=True)
        existing.write_text('user-owned')
        with self.assertRaisesRegex(ValueError, 'unmanaged'):
            self.attach()
        self.assertEqual(existing.read_text(), 'user-owned')

    def test_project_module_conflict(self):
        support.write(self.project, {'Modules': [{'Name': 'ExampleNative'}]})
        with self.assertRaisesRegex(ValueError, 'Project already owns'):
            self.attach()

    def test_other_plugin_conflict(self):
        support.write(self.project.parent / 'Plugins/Other/Other.uplugin', {'Modules': [{'Name': 'ExampleNative'}]})
        with self.assertRaisesRegex(ValueError, 'Another plugin'):
            self.attach()

    def test_disabled_plugin_not_silently_enabled(self):
        support.write(self.project, {'Plugins': [{'Name': 'ExampleSupport', 'Enabled': False}]})
        with self.assertRaisesRegex(ValueError, 'explicitly disables'):
            self.attach()

    def test_editor_failure_rolls_back_first_install(self):
        def fail(*args):
            raise RuntimeError('injected editor failure')
        with self.assertRaisesRegex(RuntimeError, 'injected'):
            self.attach(fail)
        self.assertEqual(self.project.read_bytes(), self.original)
        self.assertFalse((self.project.parent / 'Plugins/ExampleSupport').exists())
        self.assertFalse(support.recovery_path(self.project).exists())

    def test_editor_failure_restores_previous_plugin(self):
        self.attach()
        previous = support.tree(self.project.parent / 'Plugins')
        descriptor = self.project.read_bytes()
        (self.package / 'Binaries/Win64/UnrealEditor-ExampleNative.dll').write_bytes(b'replacement')
        self.inventory()
        def fail(*args):
            raise RuntimeError('injected update failure')
        with self.assertRaises(RuntimeError):
            self.attach(fail)
        self.assertEqual(support.tree(self.project.parent / 'Plugins'), previous)
        self.assertEqual(self.project.read_bytes(), descriptor)

    def test_interrupted_install_recovery(self):
        owner = support.recovery_path(self.project).parent
        stage = owner / 'transaction-test'
        stage.mkdir(parents=True)
        (stage / 'project-before.json').write_bytes(self.original)
        support.write(self.project, {'broken': 'partial preparation'})
        support.write(self.project.parent / 'Plugins/ExampleSupport/partial.json', {})
        support.write(support.recovery_path(self.project), dict(project=str(self.project), plugin='ExampleSupport', stage=str(stage), existed=False))
        with self.assertRaisesRegex(ValueError, 'Interrupted'):
            self.attach()
        self.assertTrue(support.recover(self.project))
        self.assertEqual(self.project.read_bytes(), self.original)
        self.assertFalse((self.project.parent / 'Plugins/ExampleSupport').exists())

    def test_recovery_rejects_outside_stage(self):
        support.write(support.recovery_path(self.project), dict(project=str(self.project), plugin='ExampleSupport', stage=str(self.root), existed=False))
        with self.assertRaisesRegex(ValueError, 'Invalid recovery'):
            support.recover(self.project)

    def test_existing_output_is_not_overwritten_by_error_report(self):
        (self.output / 'keep.txt').write_text('user result')
        before = support.tree(self.output)
        arguments = ['tool', '--project', str(self.project), '--engine', str(self.engine),
                     '--package', str(self.package), '--output', str(self.output)]
        with patch.object(sys, 'argv', arguments), contextlib.redirect_stdout(io.StringIO()), \
                patch.object(prepare, 'engine_slot', return_value=contextlib.nullcontext()):
            self.assertEqual(prepare.main(), 1)
        self.assertEqual(support.tree(self.output), before)

    def test_managed_plugin_with_new_user_files_is_not_erased(self):
        self.attach()
        added = self.project.parent / 'Plugins/ExampleSupport/Notes.txt'
        added.write_text('keep this')
        with self.assertRaisesRegex(ValueError, 'Unexpected or missing'):
            self.attach()
        self.assertEqual(added.read_text(), 'keep this')

    def test_uat_cannot_write_filter_file_into_owner_sources(self):
        source = self.root / 'source-plugin'
        source.mkdir()
        shutil.copy2(self.package / 'ExampleSupport.uplugin', source / 'ExampleSupport.uplugin')
        (source / 'Source').mkdir()
        (source / 'Source/native.cpp').write_text('// synthetic input')
        original = support.tree(source)
        def fake_uat(command, **kwargs):
            supplied = Path(next(arg[8:] for arg in command if isinstance(arg, str) and arg.startswith('-Plugin=')))
            packaged = Path(next(arg[9:] for arg in command if isinstance(arg, str) and arg.startswith('-Package=')))
            self.assertLess(len(str(packaged)), 100)
            support.write(supplied.parent / 'Config/FilterPlugin.ini', {'uat': 'creates this'})
            shutil.copytree(self.package, packaged)
        with patch.object(support.launch, '_run', side_effect=fake_uat):
            package = support.build_package(source / 'ExampleSupport.uplugin', self.engine, self.output)
        self.assertEqual(support.tree(source), original)
        self.assertTrue((package / support.MANIFEST).is_file())
        self.assertFalse((self.output / 'input-plugin').exists())
        self.assertFalse((self.output / 'build-scratch.json').exists())


if __name__ == '__main__':
    unittest.main()
