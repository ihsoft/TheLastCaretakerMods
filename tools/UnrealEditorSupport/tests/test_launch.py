"""Unreal process contracts without starting an editor."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.UnrealEditorSupport import launch
from tools.UnrealEditorSupport.host import EditorHost


class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.output = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.engine = self.output / 'Unreal Engine'
        self.project = self.output / 'My Project.uproject'
        self.slot = self.enterContext(patch.object(launch, 'engine_slot'))
        self.enterContext(patch.object(launch, 'current_host', return_value=EditorHost.WINDOWS))

    def test_python_script_lifecycle_and_queue(self):
        script = self.output / 'a script.py'
        for full in (False, True):
            with self.subTest(full=full), patch.object(launch, 'execute', return_value={'status': 'passed'}) as run:
                def check_slot(*args, **kwargs):
                    self.slot.return_value.__enter__.assert_called_once()
                    self.slot.return_value.__exit__.assert_not_called()
                    return {'status': 'passed'}
                self.slot.reset_mock()
                run.side_effect = check_slot
                launch.run_editor_python(self.project, script, output=self.output, engine=self.engine,
                                         timeout=180, full_editor=full, environment={'STAGE': 'load'})
                self.slot.return_value.__exit__.assert_called_once()
                command = run.call_args.args[1]
                self.assertEqual(command[0].name, 'UnrealEditor.exe' if full else 'UnrealEditor-Cmd.exe')
                self.assertEqual(command[1], self.project)
                self.assertEqual('-run=pythonscript' in command, not full)
                self.assertEqual(f'-script={script}' in command, not full)
                self.assertEqual(f'-ExecutePythonScript={script}' in command, full)
                self.assertEqual('-RenderOffscreen' in command, full)
                self.assertEqual(run.call_args.kwargs['timeout'], 180)
                self.assertEqual(run.call_args.kwargs['environment'], {'STAGE': 'load'})

    def test_command_reports_first_dependency_compiler_error_and_stop(self):
        first = '[AssetLog] /Game/Peer.Peer: [Compiler] In use pin Target no longer exists on node Refresh Ui.'
        later = '[AssetLog] /Game/Selected.Selected: [Compiler] Manager type does not match the property.'
        stop = 'Rebuilt Blueprint failed compilation: /Game/Selected.Selected'
        lines = ['LogBlueprint: Error: ' + first, 'LogBlueprint: Error: ' + later,
                 'LogTemp: Error: ' + stop]
        # Unreal repeats these errors in its final summary.
        log_text = '\n'.join(['LogBlueprint: Warning: irrelevant'] + lines + lines)
        for separate_log in (True, False):
            with self.subTest(separate_log=separate_log):
                name = 'import-separate' if separate_log else 'import-stdout'
                def run(output, command, **kwargs):
                    console = output / (name + '.log')
                    console.write_text(log_text, encoding='utf-8')
                    if separate_log:
                        (output / (name + '-unreal.log')).write_text(log_text, encoding='utf-8')
                    return dict(status='exit-failed', exitCode=3, stderrPath=console, stdoutPath=console)
                with patch.object(launch, 'execute', side_effect=run):
                    with self.assertRaises(launch.UnrealError) as caught:
                        launch.run_commandlet(self.project, 'BlueprintAssetText', output=self.output,
                                              engine=self.engine, name=name)
                message = str(caught.exception)
                self.assertIn('first compiler error: ' + first, message)
                self.assertIn('stop: ' + stop, message)
                self.assertNotIn(later, message)
                self.assertEqual(message.count(first), 1)
                self.assertIn(f'{name} failed (3)', message)
                self.assertIn('diagnostic: ' + str(self.output / (name + ('-unreal.log' if separate_log else '.log'))), message)

    def test_engine_error_detail_keeps_stop_after_long_first_error(self):
        first = 'LogBlueprint: Error: [AssetLog] /Game/Peer.Peer: [Compiler] ' + 'x' * 1000
        detail = launch.engine_error_detail(first + '\nLogTemp: Error: Import stopped')
        self.assertIn('/Game/Peer.Peer', detail)
        self.assertIn('... | stop: Import stopped', detail)
        self.assertLess(len(detail), 400)

    def test_engine_error_detail_handles_single_and_noncompiler_failures(self):
        first = '[AssetLog] /Game/Peer.Peer: [Compiler] Missing function'
        self.assertEqual(launch.engine_error_detail('LogBlueprint: Error: ' + first),
                         ': first compiler error: ' + first)
        self.assertEqual(launch.engine_error_detail('LogTemp: Error: Missing resource\n'
                                              'LogTemp: Error: Import failed\n'
                                              'LogTemp: Error: Missing resource\n'
                                              'LogTemp: Error: Import failed'),
                         ': Missing resource | Import failed')
        self.assertEqual(launch.engine_error_detail('LogBlueprint: Warning: warning only'), '')
