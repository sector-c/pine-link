"""Shared Cobra player cards: independent cabinets, lock safety, and live swap."""
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from adapters.reader.c1231lr import C1231LR, ENQ
from adapters.reader.card_inventory import CardInventory
from hub.card_picker import CardPicker
from hub.card_swap import main as swap_main
from hub.reader_paths import reader_cards_dir, reader_slot_dir


def command(op, data=b''):
    body=bytes((len(data)+6, op,0,0,0))+data+b'\x03'
    checksum=0
    for byte in body:
        checksum^=byte
    return b'\x02'+body+bytes((checksum,))


def eject(model):
    model.request(command(0x80))
    for _ in range(5):
        model.request(bytes((ENQ,)))


class SharedCardTests(unittest.TestCase):
    def test_latest_issued_player_becomes_cabinet_default(self):
        with tempfile.TemporaryDirectory() as root:
            shared=reader_cards_dir(root,'cobra.ex',1)
            slot1=reader_slot_dir(root,'cobra.ex',1)
            slot2=reader_slot_dir(root,'cobra.ex',2)
            self.assertEqual(shared,reader_cards_dir(root,'cobra.ex',2))
            model=C1231LR(shared,slot_directory=slot1)
            self.assertIsNone(model.selected_card)
            model.request(command(0xb0,b'1'))
            model.request(command(0x53,b'010'+b'A'*69))
            eject(model)
            self.assertEqual(model.selected_card,'card.bin.1')
            self.assertEqual((slot1/'selected_card.current').read_text().strip(),'card.bin.1')
            self.assertFalse((slot2/'selected_card.current').exists())
            model.request(command(0xb0,b'1'))
            model.request(command(0x53,b'010'+b'B'*69))
            eject(model)
            self.assertEqual(model.selected_card,'card.bin.2')
            self.assertEqual((slot1/'selected_card.current').read_text().strip(),'card.bin.2')
            self.assertEqual((shared/'card.bin.1').read_bytes(),b'A'*69)
            self.assertEqual((shared/'card.bin.2').read_bytes(),b'B'*69)
            model.close()
            reopened=C1231LR(shared,slot_directory=slot1)
            self.assertEqual(reopened.selected_card,'card.bin.2')
            reopened.close()
            other=C1231LR(shared,slot_directory=slot2)
            self.assertIsNone(other.selected_card)
            self.assertEqual(other.inventory.names(),('card.bin.1','card.bin.2'))
            other.close()

    def test_shared_player_is_locked_until_eject_but_not_lost(self):
        with tempfile.TemporaryDirectory() as root:
            shared=reader_cards_dir(root,'cobra.jp',1)
            inventory=CardInventory(shared)
            self.assertEqual(inventory.create(b'Z'*69),'card.bin.1')
            first=C1231LR(shared,slot_directory=reader_slot_dir(root,'cobra.jp',1),
                          selected_card='card.bin.1')
            second=C1231LR(shared,slot_directory=reader_slot_dir(root,'cobra.jp',2),
                           selected_card='card.bin.1')
            first.request(command(0x33,b'010'))
            second.request(command(0x33,b'010'))
            self.assertTrue(first.insert_existing_card('card.bin.1'))
            self.assertFalse(second.insert_existing_card('card.bin.1'))
            self.assertEqual(inventory.load('card.bin.1'),b'Z'*69)
            eject(first)
            self.assertTrue(second.insert_existing_card('card.bin.1'))
            first.request(command(0x33,b'010'))
            self.assertFalse(first.insert_existing_card('card.bin.1'))
            second.close()  # process exit also releases a card lock
            self.assertTrue(first.insert_existing_card('card.bin.1'))
            first.close()
            self.assertEqual(inventory.load('card.bin.1'),b'Z'*69)

    def test_delayed_png_worker_keeps_new_card_locked_after_ejection(self):
        with tempfile.TemporaryDirectory() as root:
            shared=reader_cards_dir(root,'cobra.ex',1)
            slot1=reader_slot_dir(root,'cobra.ex',1)
            slot2=reader_slot_dir(root,'cobra.ex',2)
            started=threading.Event()
            resume=threading.Event()

            def delayed_render(*args,**kwargs):
                started.set()
                if not resume.wait(5):
                    raise TimeoutError('test print worker blocked')
                return b'PNG test payload'

            with patch('adapters.reader.print_jobs.render_job_png',
                       side_effect=delayed_render):
                first=C1231LR(shared,slot_directory=slot1,print_capture=True)
                second=None
                try:
                    first.request(command(0xB0,b'1'))
                    first.request(command(0x53,b'010'+b'Q'*69))
                    eject(first)
                    self.assertTrue(started.wait(3),'print worker never started')
                    second=C1231LR(shared,slot_directory=slot2,
                                   selected_card='card.bin.1')
                    second.request(command(0x33,b'010'))
                    self.assertFalse(second.insert_existing_card('card.bin.1'))
                finally:
                    resume.set()
                    first.close()
                self.assertIsNotNone(second)
                self.assertTrue(second.insert_existing_card('card.bin.1'))
                second.close()

    def test_gui_swap_marker_is_slot_local_and_inventory_is_game_shared(self):
        with tempfile.TemporaryDirectory() as root:
            shared=reader_cards_dir(root,'cobra.ex',1)
            CardInventory(shared).create(b'P'*69)
            one=CardPicker(root,'cobra.ex',1)
            two=CardPicker(root,'cobra.ex',2)
            self.assertEqual(one.cards_directory,two.cards_directory)
            self.assertNotEqual(one.directory,two.directory)
            self.assertEqual(one.choices(),two.choices())
            self.assertEqual(swap_main(['--card-swap','2:card.bin.1',
                                       '--revision','ex','--reader-state-dir',root]),0)
            self.assertFalse((one.directory/'select_card.request').exists())
            self.assertEqual((two.directory/'select_card.request').read_text().strip(),'card.bin.1')
            second=C1231LR(shared,slot_directory=two.directory)
            second.request(bytes((ENQ,)))
            self.assertEqual(second.selected_card,'card.bin.1')
            self.assertEqual(two.current_selection(),'card.bin.1')
            self.assertIsNone(one.current_selection())
            second.close()

    def test_no_legacy_slot_files_are_automatically_imported(self):
        with tempfile.TemporaryDirectory() as root:
            legacy=Path(root)/'games/cobra.ex/slot-1/cards'
            legacy.mkdir(parents=True)
            (legacy/'card.bin.1').write_bytes(b'L'*69)
            shared=reader_cards_dir(root,'cobra.ex',1)
            model=C1231LR(shared,slot_directory=reader_slot_dir(root,'cobra.ex',1))
            self.assertEqual(model.inventory.names(),())
            self.assertEqual((legacy/'card.bin.1').read_bytes(),b'L'*69)
            model.close()

    def test_revision_isolation_and_unsafe_swap_rejection(self):
        with tempfile.TemporaryDirectory() as root:
            ex=reader_cards_dir(root,'cobra.ex',1)
            jp=reader_cards_dir(root,'cobra.jp',1)
            CardInventory(ex).create(b'A'*69)
            self.assertEqual(CardInventory(jp).names(),())
            for choice in ('../card.bin.1','card.bin.0','0:card.bin.1',
                           '9:card.bin.1','2:card.bin.3'):
                with self.subTest(choice=choice),self.assertRaises(SystemExit) as out:
                    swap_main(['--card-swap',choice,'--revision','ex','--reader-state-dir',root])
                self.assertEqual(out.exception.code,2)


if __name__=='__main__':
    unittest.main()
