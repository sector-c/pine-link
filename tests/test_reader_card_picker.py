"""Per-cabinet card selector semantics: metadata only, never PINE writes."""
from pathlib import Path
import tempfile
import unittest

from hub.card_picker import CardPicker


class CardPickerTests(unittest.TestCase):
    def test_independent_cabinets_cycle_blank_and_named_players(self):
        with tempfile.TemporaryDirectory() as td:
            one = CardPicker(td, 'cobra.jp', 1)
            two = CardPicker(td, 'cobra.jp', 2)
            (one.cards_directory/'card.bin.1').write_bytes(b'A'*69)
            (one.cards_directory/'card.bin.2').write_bytes(b'B'*69)
            self.assertEqual(one.cards_directory, two.cards_directory)
            self.assertNotEqual(one.directory, two.directory)
            one.set_nickname('card.bin.1', 'ALICE')
            one.set_nickname('card.bin.2', 'BOB')
            self.assertEqual(one.choices(), (
                ('blank','Blank / New Player'), ('card.bin.1','ALICE'),
                ('card.bin.2','BOB')))
            self.assertEqual(two.choices(), (
                ('blank','Blank / New Player'), ('card.bin.1','ALICE'),
                ('card.bin.2','BOB')))
            self.assertEqual(one.cycle('blank', 1), ('card.bin.1','ALICE'))
            self.assertEqual(one.cycle('card.bin.2',1), ('blank','Blank / New Player'))
            self.assertEqual(one.cycle('blank',-1), ('card.bin.2','BOB'))
            self.assertIsNone(one.current_selection())
            (one.directory/'selected_card.current').write_text('card.bin.1\n')
            self.assertEqual(one.current_selection(), 'card.bin.1')
            one.request('card.bin.2')
            self.assertEqual((one.directory/'select_card.request').read_text(), 'card.bin.2\n')
            self.assertFalse((two.directory/'select_card.request').exists())
            self.assertEqual((one.cards_directory/'card.bin.2').read_bytes(), b'B'*69)
            self.assertEqual((two.cards_directory/'card.bin.1').read_bytes(), b'A'*69)

    def test_invalid_paths_and_malformed_names_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            picker = CardPicker(td,'cobra.ex',1)
            (picker.cards_directory/'card.bin.1').write_bytes(bytes(69))
            for name in ('../card.bin.1','card.bin','card.bin.0','card.bin.1000',
                         'card.bin.1.bak','card.bin.2'):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    picker.request(name)
            for bad in ('', '    ', 'x'*33, 'bad\nname'):
                with self.subTest(label=bad), self.assertRaises(ValueError):
                    picker.set_nickname('card.bin.1',bad)
            picker.request('blank')
            self.assertEqual((picker.directory/'select_card.request').read_text(), 'blank\n')

    def test_nicknames_are_sidecars_not_magnetic_changes(self):
        with tempfile.TemporaryDirectory() as td:
            picker = CardPicker(td,'cobra.jp',1)
            track = bytes(range(69))
            (picker.cards_directory/'card.bin.1').write_bytes(track)
            picker.set_nickname('card.bin.1','次郎')
            again = CardPicker(td,'cobra.jp',1)
            self.assertEqual(again.choices()[1],('card.bin.1','次郎'))
            self.assertEqual((picker.cards_directory/'card.bin.1').read_bytes(),track)


if __name__ == '__main__':
    unittest.main()
