"""Portable reader storage does not depend on AppData or the launch directory."""
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch

from hub.reader_paths import default_reader_state_dir, reader_cards_dir, reader_slot_dir, parse_reader_card_selections


class ReaderPathsTests(unittest.TestCase):
    def test_source_checkout_default_is_app_local_even_if_cwd_and_environment_change(self):
        expected = Path(__file__).resolve().parents[1] / 'reader'
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {
            'APPDATA': str(Path(d) / 'Roaming'),
            'LOCALAPPDATA': str(Path(d) / 'Local'),
            'HOME': str(Path(d) / 'Home'),
        }):
            original = Path.cwd()
            try:
                os.chdir(d)
                self.assertEqual(default_reader_state_dir(), expected)
            finally:
                os.chdir(original)

    def test_bundled_executable_uses_exe_folder(self):
        with patch('hub.reader_paths.sys.frozen', True, create=True):
            with patch('hub.reader_paths.sys.executable', r'C:\PortablePiNE\PiNE.LINK.exe'):
                result = default_reader_state_dir()
        self.assertEqual(result, Path(r'C:\PortablePiNE\PiNE.LINK.exe').resolve().parent / 'reader')

    def test_exact_game_and_slot_namespaces(self):
        root = Path('reader')
        ex = reader_cards_dir(root, 'cobra.ex', 1)
        jp = reader_cards_dir(root, 'cobra.jp', 1)
        other = reader_cards_dir(root, 'cobra.ex', 2)
        self.assertEqual(ex, root / 'games/cobra.ex/cards')
        self.assertEqual(jp, root / 'games/cobra.jp/cards')
        self.assertEqual(other, ex)
        self.assertEqual(len({ex,jp,other}), 2)
        self.assertEqual(reader_slot_dir(root,'cobra.ex',1), root / 'games/cobra.ex/slots/slot-1')
        self.assertNotEqual(reader_slot_dir(root,'cobra.ex',1),reader_slot_dir(root,'cobra.ex',2))

    def test_untrusted_ids_cannot_escape_reader_root(self):
        for game in ('../temp', 'cobra/../jp', '..', '.hidden', 'COBRA.EX', 'cobra\\jp', '', 'cobra..ex'):
            with self.subTest(game=game), self.assertRaises(ValueError):
                reader_cards_dir('/safe/reader', game, 1)
        for slot in (0,9,True,1.0):
            with self.subTest(slot=slot), self.assertRaises(ValueError):
                reader_cards_dir('/safe/reader', 'cobra.ex', slot)



    def test_explicit_per_cabinet_card_selection_is_bounded(self):
        self.assertEqual(parse_reader_card_selections(
            ['1:blank','2:card.bin.6'], (1,2)),
            {1:'blank',2:'card.bin.6'})
        self.assertEqual(parse_reader_card_selections([], (1,2)), {})
        for bad in (['3:card.bin.1'], ['1:blank','1:card.bin.1'],
                    ['1:../card.bin.1'], ['1:/tmp/card.bin.1'],
                    ['1:card.bin'], ['1:card.bin.0'],
                    ['1:card.bin.1000'], ['1:card.bin.bak'],
                    ['1:CARD.BIN.1'], ['01:card.bin.1'],
                    ['0:blank'], ['-1:blank'], ['1:card.bin.1/other'],
                    ['1:card.bin.1:extra'], ['garbage']):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_reader_card_selections(bad,(1,2))

if __name__ == '__main__':
    unittest.main()
