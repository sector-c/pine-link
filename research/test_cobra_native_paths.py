"""Native Cobra uses the same path discovery as ordinary beta launchers."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


def load():
    path = Path(__file__).resolve().parents[1] / 'beta-tests/launch_pair.py'
    spec = importlib.util.spec_from_file_location('beta_launch_pair', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class NativePathTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.launch = load()
        self.launch.HERE = self.root
        self.launch.SETTINGS = self.root / 'local-paths.json'
        self.launch.ARCADE = self.root / 'arcade'
        self.exes = [self.root / f'emu{i}' / 'pcsx2-qt.exe' for i in (1, 2)]
        for exe in self.exes:
            exe.parent.mkdir()
            exe.touch()
        self.launch.save_paths({f'arcade.exe{i}': str(exe) for i, exe in enumerate(self.exes, 1)})

    def manifests(self, revision):
        root = self.launch.ARCADE / '_ACGAME'
        root.mkdir(parents=True, exist_ok=True)
        files = [root / f'NM00021-{revision}{suffix}.acgame' for suffix in ('', '-2P')]
        for file in files:
            file.touch()
        return files

    def test_both_revisions_discover_without_input_and_remember(self):
        import json
        for rev in ('EX', 'JP'):
            files = self.manifests(rev)
            with patch('builtins.input', side_effect=AssertionError('unexpected prompt')):
                self.assertEqual(self.launch.native_cobra_paths(rev), list(zip(self.exes, files)))
            saved = json.loads(self.launch.SETTINGS.read_text())
            for i, file in enumerate(files, 1):
                self.assertEqual(saved[f'COBRA_{rev}.pcb{i}'], str(file))
        self.assertIn('COBRA_EX.pcb1', saved)

    def test_saved_custom_paths(self):
        import json
        paths = json.loads(self.launch.SETTINGS.read_text())
        custom = [self.root / f'custom{i}.acgame' for i in (1, 2)]
        for i, file in enumerate(custom, 1):
            file.touch()
            paths[f'COBRA_EX.pcb{i}'] = str(file)
        self.launch.save_paths(paths)
        with patch('builtins.input', side_effect=AssertionError('unexpected prompt')):
            self.assertEqual(self.launch.native_cobra_paths('EX'), list(zip(self.exes, custom)))

    def test_missing_pcb2_does_not_create_source_manifest(self):
        first, second = self.manifests('EX')
        second.unlink()
        with patch('builtins.input', side_effect=EOFError):
            with self.assertRaises(EOFError):
                self.launch.native_cobra_paths('EX')
        self.assertFalse(second.exists())

    def test_native_launch_no_input_and_correct_arguments(self):
        import sys
        for rev in ('EX', 'JP'):
            files = self.manifests(rev)
            with patch('builtins.input', side_effect=AssertionError('unexpected prompt')), \
                    patch.dict(self.launch.os.environ, {'PINE_NATIVE_NO_READERS': '0'}), \
                    patch.object(self.launch.Path, 'home', return_value=self.root), \
                    patch.object(self.launch.subprocess, 'run') as run:
                run.return_value.returncode = 0
                self.launch.run_native_cobra(rev)
                run.assert_called_once()
                args = run.call_args.args[0]
                self.assertEqual(args[:3], [sys.executable, '-m', 'research.cobra_native_windows'])
                self.assertEqual(args[3:9], ['--exes', *map(str, self.exes), '--games', *map(str, files)])
                self.assertEqual(args[9:11], ['--revision', rev])
                self.assertEqual(args[11], '--output')
                self.assertEqual(Path(args[12]).parent, self.root / 'PiNE.LINK-Cobra-native-runs')
                self.assertEqual(args[13:], ['--confirm-in-place'])
                self.assertEqual(run.call_args.kwargs, {'cwd': self.launch.ROOT})

    def test_native_failure_propagates(self):
        self.manifests('EX')
        with patch.object(self.launch.Path, 'home', return_value=self.root), \
                patch.object(self.launch.subprocess, 'run') as run:
            run.return_value.returncode = 7
            with self.assertRaisesRegex(RuntimeError, 'code 7'):
                self.launch.run_native_cobra('EX')

    def test_link_only_by_default(self):
        self.manifests('EX')
        with patch.dict(self.launch.os.environ, {}, clear=False), \
                patch.object(self.launch.Path, 'home', return_value=self.root), \
                patch.object(self.launch.subprocess, 'run') as run:
            self.launch.os.environ.pop('PINE_NATIVE_READERS', None)
            run.return_value.returncode = 0
            self.launch.run_native_cobra('EX')
            self.assertEqual(run.call_args.args[0][-1], '--confirm-in-place')
            self.assertNotIn('--readers', run.call_args.args[0])

    def test_legacy_readers_are_opt_in(self):
        self.manifests('EX')
        with patch.dict(self.launch.os.environ, {'PINE_NATIVE_READERS': '1'}), \
                patch.object(self.launch.Path, 'home', return_value=self.root), \
                patch.object(self.launch.subprocess, 'run') as run:
            run.return_value.returncode = 0
            self.launch.run_native_cobra('EX')
            self.assertEqual(run.call_args.args[0][-2:], ['--confirm-in-place', '--readers'])
