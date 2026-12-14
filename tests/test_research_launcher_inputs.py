"""Research launchers accept cabinet paths without the retired beta resolver."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research import cobra_native_windows as cobra
from research.tc4 import automatic_windows as tc4


class ResearchLauncherInputs(unittest.TestCase):
    def test_standalone_paths_preserve_both_cabinets_and_retry_missing_file(self):
        for module, entry, prefix in ((cobra, cobra.interactive, ['JP']),
                                      (tc4, tc4.interactive_args, [])):
            with self.subTest(module=module.__name__), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                paths = [root / name for name in ('p1.exe', 'p2.exe', 'p1.acgame', 'p2.acgame')]
                for path in paths:
                    path.touch()
                answers = prefix + [str(root / 'missing')] + ['"' + str(p) + '"' for p in paths] + ['YES']
                with patch('builtins.input', side_effect=answers), patch.object(Path, 'home', return_value=root), contextlib.redirect_stdout(io.StringIO()):
                    args = entry()
                self.assertEqual(args[:6], ['--exes', str(paths[0]), str(paths[1]), '--games', str(paths[2]), str(paths[3])])
                self.assertIn('--confirm-disposable', args)
                if prefix:
                    self.assertEqual(args[args.index('--revision') + 1], 'JP')
                self.assertTrue(all(path.stat().st_size == 0 for path in paths))
