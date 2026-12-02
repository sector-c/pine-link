"""Player insertion, slot selection, ejection and removal are distinct events."""
import tempfile
from pathlib import Path
import unittest

from adapters.reader.c1231lr import C1231LR, ENQ, frame
from adapters.reader.card_inventory import CardInventory
from hub.card_picker import CardPicker
from hub.card_swap import main as card_action
from hub.reader_paths import reader_cards_dir, reader_slot_dir


def request(cmd, extra=b''):
    content = bytes((len(extra)+6, cmd,0,0,0)) + extra + b'\x03'
    crc = 0
    for value in content:
        crc ^= value
    return b'\x02' + content + bytes((crc,))


def enq(model):
    return model.request(bytes((ENQ,)))


def eject(model):
    model.request(request(0x80))
    return [enq(model) for _ in range(5)]


class PhysicalCardLifecycleTests(unittest.TestCase):
    def test_manual_insertion_mode_can_still_wait_for_operator_each_cycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            cards = reader_cards_dir(tmp,'cobra.ex',1)
            slot = reader_slot_dir(tmp,'cobra.ex',1)
            payload = b'A'*69
            CardInventory(cards).create(payload)
            picker=CardPicker(tmp,'cobra.ex',1)
            m=C1231LR(cards,slot_directory=slot,selected_card='card.bin.1',
                       auto_insert_selected=False)
            self.assertEqual(m.position,0x30)
            m.request(request(0x10,b'1'))
            self.assertEqual(enq(m),frame(0x10,0x30))
            self.assertEqual(eject(m)[-1],frame(0x80,0x30))
            m.request(request(0x33,b'010'))
            self.assertEqual(enq(m),frame(0x33,0x30,state=0x33))
            for _ in range(8):
                self.assertEqual(enq(m),frame(0x33,0x30,state=0x34))
            self.assertEqual(m.position,0x30)
            self.assertEqual(picker.current_selection(),'card.bin.1')
            self.assertEqual(picker.insert(),'card.bin.1')
            self.assertEqual(enq(m),frame(0x33,0x31,state=0x33))
            self.assertEqual(enq(m),frame(0x33,0x31,data=payload))
            rps=eject(m)
            self.assertEqual(rps[2],frame(0x80,0x34,state=0x33))
            self.assertEqual(rps[-1],frame(0x80,0x30))
            m.request(request(0x33,b'010'))
            self.assertEqual(enq(m),frame(0x33,0x30,state=0x33))
            for _ in range(4):
                self.assertEqual(enq(m),frame(0x33,0x30,state=0x34))
            self.assertEqual((cards/'card.bin.1').read_bytes(),payload)
            m.close()

    def test_retired_jvs_marker_cannot_insert_saved_card(self):
        for profile in ('cobra.ex', 'cobra.jp'):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory() as tmp:
                cards = reader_cards_dir(tmp, profile, 1)
                slot = reader_slot_dir(tmp, profile, 1)
                CardInventory(cards).create(b'A' * 69)
                m = C1231LR(cards, slot_directory=slot, selected_card='card.bin.1',
                            auto_insert_selected=False)
                m.request(request(0x33, b'010'))
                enq(m); enq(m)
                (slot / 'insert_card.jvs.request').write_text('card.bin.1\n')
                for _ in range(5):
                    self.assertEqual(enq(m), frame(0x33, 0x30, state=0x34))
                self.assertEqual(m.position, 0x30)
                CardPicker(tmp, profile, 1).insert()
                self.assertEqual(enq(m), frame(0x33, 0x31, state=0x33))
                self.assertEqual(enq(m), frame(0x33, 0x31, data=b'A' * 69))
                self.assertEqual(eject(m)[-1], frame(0x80, 0x30))
                m.close()

    def test_purchased_card_auto_inserts_each_new_game_after_waiting_reply(self):
        with tempfile.TemporaryDirectory() as tmp:
            cards=reader_cards_dir(tmp,'cobra.ex',1)
            slot=reader_slot_dir(tmp,'cobra.ex',1)
            events=[]
            m=C1231LR(cards,slot_directory=slot,
                       event_callback=lambda action,name: events.append((action,name)))
            # Real new-player dispense and magnetic write, then eject.
            m.request(request(0xB0,b'1'))
            m.request(request(0x53,b'010'+b'R'*69))
            eject(m)
            self.assertEqual(m.selected_card,'card.bin.1')
            self.assertEqual((slot/'selected_card.current').read_text().strip(),'card.bin.1')
            self.assertEqual(m.position,0x30)
            # On both following read cycles the original game sees a WAITING
            # response before the reader simulates the physical reinsertion.
            for cycle in range(2):
                with self.subTest(cycle=cycle):
                    m.request(request(0x33,b'010'))
                    self.assertEqual(m.position,0x30)
                    self.assertEqual(enq(m),frame(0x33,0x30,state=0x33))
                    self.assertEqual(enq(m),frame(0x33,0x30,state=0x34))
                    self.assertFalse((slot/'insert_card.request').exists())
                    self.assertEqual(enq(m),frame(0x33,0x31,state=0x33))
                    self.assertEqual(enq(m),frame(0x33,0x31,data=b'R'*69))
                    self.assertEqual(eject(m)[-1],frame(0x80,0x30))
            self.assertEqual(events.count(('INSERTED','card.bin.1')),2)
            self.assertEqual(CardInventory(cards).names(),('card.bin.1',))
            m.close()

    def test_selected_card_autoload_does_not_run_on_boot_or_before_waiting(self):
        with tempfile.TemporaryDirectory() as tmp:
            cards=reader_cards_dir(tmp,'cobra.ex',1)
            slot=reader_slot_dir(tmp,'cobra.ex',1)
            CardInventory(cards).create(b'A'*69)
            m=C1231LR(cards,slot_directory=slot,selected_card='card.bin.1')
            for _ in range(5):
                enq(m)
                self.assertEqual(m.position,0x30)
            m.request(request(0x33,b'010'))
            self.assertEqual(m.position,0x30)
            self.assertEqual(enq(m),frame(0x33,0x30,state=0x33))
            self.assertEqual(m.position,0x30)
            self.assertEqual(enq(m),frame(0x33,0x30,state=0x34))
            self.assertEqual(m.position,0x30)
            self.assertEqual(enq(m),frame(0x33,0x31,state=0x33))
            eject(m)
            m.close()

    def test_no_automatic_blank_or_unselected_insertion(self):
        for explicit_blank in (False,True):
            with self.subTest(blank=explicit_blank), tempfile.TemporaryDirectory() as tmp:
                cards=reader_cards_dir(tmp,'cobra.jp',1)
                CardInventory(cards).create(b'A'*69)
                m=C1231LR(cards,selected_card='blank' if explicit_blank else None,
                           slot_directory=reader_slot_dir(tmp,'cobra.jp',1))
                m.request(request(0x33,b'010'))
                self.assertEqual(enq(m),frame(0x33,0x30,state=0x33))
                for _ in range(7):
                    self.assertEqual(enq(m),frame(0x33,0x30,state=0x34))
                self.assertEqual(m.position,0x30)
                m.close()

    def test_manual_request_overrides_automatic_selected_card(self):
        with tempfile.TemporaryDirectory() as tmp:
            cards=reader_cards_dir(tmp,'cobra.ex',1)
            CardInventory(cards).create(b'A'*69)
            CardInventory(cards).create(b'B'*69)
            slot=reader_slot_dir(tmp,'cobra.ex',1)
            m=C1231LR(cards,slot_directory=slot,selected_card='card.bin.1')
            m.request(request(0x33,b'010'))
            self.assertEqual(enq(m),frame(0x33,0x30,state=0x33))
            self.assertEqual(enq(m),frame(0x33,0x30,state=0x34))
            CardPicker(tmp,'cobra.ex',1).insert('card.bin.2')
            self.assertEqual(enq(m),frame(0x33,0x31,state=0x33))
            self.assertEqual(m.selected_card,'card.bin.2')
            self.assertEqual(enq(m),frame(0x33,0x31,data=b'B'*69))
            self.assertEqual(CardInventory(cards).names(),('card.bin.1','card.bin.2'))
            eject(m)
            m.close()

    def test_two_cabinets_auto_insertion_respects_exclusive_card_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            cards=reader_cards_dir(tmp,'cobra.ex',1)
            CardInventory(cards).create(b'A'*69)
            a=C1231LR(cards,slot_directory=reader_slot_dir(tmp,'cobra.ex',1),
                      selected_card='card.bin.1')
            b=C1231LR(cards,slot_directory=reader_slot_dir(tmp,'cobra.ex',2),
                      selected_card='card.bin.1')
            for m in (a,b):
                m.request(request(0x33,b'010'))
                self.assertEqual(enq(m),frame(0x33,0x30,state=0x33))
                self.assertEqual(enq(m),frame(0x33,0x30,state=0x34))
            self.assertEqual(enq(a),frame(0x33,0x31,state=0x33))
            for _ in range(3):
                self.assertEqual(enq(b),frame(0x33,0x30,state=0x34))
            eject(a)
            self.assertEqual(enq(b),frame(0x33,0x31,state=0x33))
            self.assertEqual(enq(b),frame(0x33,0x31,data=b'A'*69))
            eject(b)
            a.close()
            b.close()

    def test_empty_inventory_explicit_blank_becomes_read_error_not_new_player(self):
        with tempfile.TemporaryDirectory() as tmp:
            cards=reader_cards_dir(tmp,'cobra.ex',1)
            slot=reader_slot_dir(tmp,'cobra.ex',1)
            m=C1231LR(cards,slot_directory=slot)
            m.request(request(0x33,b'010'))
            self.assertEqual(enq(m),frame(0x33,0x30,state=0x33))
            self.assertEqual(enq(m),frame(0x33,0x30,state=0x34))
            self.assertEqual(card_action(['--card-insert','1','--revision','ex',
                                         '--reader-state-dir',tmp]),0)
            self.assertEqual((slot/'insert_card.request').read_text().strip(),'blank')
            self.assertEqual(enq(m),frame(0x33,0x31,state=0x33))
            self.assertEqual(enq(m),frame(0x33,0x31,error=0x31,state=0x33))
            self.assertEqual(enq(m),frame(0x33,0x31,error=0x31,state=0x30))
            self.assertEqual(CardInventory(cards).names(),())
            self.assertFalse((slot/'insert_card.request').exists())
            m.close()

    def test_new_card_dispense_does_not_require_player_insertion(self):
        with tempfile.TemporaryDirectory() as tmp:
            cards=reader_cards_dir(tmp,'cobra.jp',1)
            slot=reader_slot_dir(tmp,'cobra.jp',1)
            m=C1231LR(cards,slot_directory=slot)
            self.assertEqual(m.position,0x30)
            m.request(request(0xB0,b'1'))
            self.assertEqual(m.position,0x31)
            m.request(request(0x53,b'010'+b'P'*69))
            eject(m)
            self.assertEqual((cards/'card.bin.1').read_bytes(),b'P'*69)
            self.assertEqual((slot/'selected_card.current').read_text().strip(),'card.bin.1')
            m.request(request(0x33,b'010'))
            self.assertEqual(enq(m),frame(0x33,0x30,state=0x33))
            self.assertEqual(enq(m),frame(0x33,0x30,state=0x34))
            self.assertEqual(card_action(['--card-insert','1','--revision','jp',
                                         '--reader-state-dir',tmp]),0)
            self.assertEqual(enq(m),frame(0x33,0x31,state=0x33))
            self.assertEqual(enq(m),frame(0x33,0x31,data=b'P'*69))
            eject(m)
            m.close()

    def test_explicit_player_insertion_activates_existing_saved_card_without_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            cards=reader_cards_dir(tmp,'cobra.ex',1)
            slot=reader_slot_dir(tmp,'cobra.ex',1)
            CardInventory(cards).create(b'A'*69)
            m=C1231LR(cards,slot_directory=slot)
            self.assertIsNone(m.selected_card)
            m.request(request(0x33,b'010'))
            self.assertEqual(enq(m),frame(0x33,0x30,state=0x33))
            self.assertEqual(enq(m),frame(0x33,0x30,state=0x34))
            picker=CardPicker(tmp,'cobra.ex',1)
            picker.insert('card.bin.1')
            self.assertTrue((slot/'select_card.request').is_file())
            self.assertTrue((slot/'insert_card.request').is_file())
            self.assertEqual(enq(m),frame(0x33,0x31,state=0x33))
            self.assertEqual(m.selected_card,'card.bin.1')
            self.assertEqual((slot/'selected_card.current').read_text().strip(),'card.bin.1')
            self.assertEqual(enq(m),frame(0x33,0x31,data=b'A'*69))
            m.request(request(0x53,b'010'+b'B'*69))
            eject(m)
            self.assertEqual((cards/'card.bin.1').read_bytes(),b'B'*69)
            self.assertEqual(CardInventory(cards).names(),('card.bin.1',))
            m.close()

    def test_newly_purchased_card_replaces_previous_default_not_previous_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            cards=reader_cards_dir(tmp,'cobra.ex',1)
            slot=reader_slot_dir(tmp,'cobra.ex',1)
            CardInventory(cards).create(b'A'*69)
            m=C1231LR(cards,slot_directory=slot,selected_card='card.bin.1')
            self.assertEqual(m.selected_card,'card.bin.1')
            m.request(request(0xB0,b'1'))
            m.request(request(0x53,b'010'+b'B'*69))
            eject(m)
            self.assertEqual(CardInventory(cards).names(),('card.bin.1','card.bin.2'))
            self.assertEqual((cards/'card.bin.1').read_bytes(),b'A'*69)
            self.assertEqual((cards/'card.bin.2').read_bytes(),b'B'*69)
            self.assertEqual(m.selected_card,'card.bin.2')
            self.assertEqual((slot/'selected_card.current').read_text().strip(),'card.bin.2')
            m.request(request(0x33,b'010'))
            self.assertEqual(enq(m),frame(0x33,0x30,state=0x33))
            self.assertEqual(enq(m),frame(0x33,0x30,state=0x34))
            CardPicker(tmp,'cobra.ex',1).insert()
            self.assertEqual(enq(m),frame(0x33,0x31,state=0x33))
            self.assertEqual(enq(m),frame(0x33,0x31,data=b'B'*69))
            eject(m)
            m.close()

    def test_busy_player_insertion_waits_until_other_cabinet_ejects(self):
        with tempfile.TemporaryDirectory() as tmp:
            cards=reader_cards_dir(tmp,'cobra.jp',1)
            CardInventory(cards).create(b'Z'*69)
            one=CardPicker(tmp,'cobra.jp',1)
            two=CardPicker(tmp,'cobra.jp',2)
            a=C1231LR(cards,slot_directory=one.directory,selected_card='card.bin.1')
            b=C1231LR(cards,slot_directory=two.directory,selected_card='card.bin.1')
            a.request(request(0x33,b'010'));b.request(request(0x33,b'010'))
            one.insert('card.bin.1');two.insert('card.bin.1')
            self.assertEqual(enq(a),frame(0x33,0x31,state=0x33))
            self.assertEqual(enq(b),frame(0x33,0x30,state=0x33))
            self.assertTrue((two.directory/'insert_card.request').is_file())
            eject(a)
            self.assertEqual(enq(b),frame(0x33,0x31,state=0x33))
            self.assertFalse((two.directory/'insert_card.request').exists())
            self.assertEqual(enq(b),frame(0x33,0x31,data=b'Z'*69))
            eject(b);a.close();b.close()

    def test_remove_request_takes_ejected_card_and_never_inserts_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            cards=reader_cards_dir(tmp,'cobra.ex',1)
            slot=reader_slot_dir(tmp,'cobra.ex',1)
            m=C1231LR(cards,slot_directory=slot)
            m.request(request(0xB0,b'1'))
            m.request(request(0x80))
            self.assertEqual(enq(m),frame(0x80,0x31,state=0x33))
            self.assertEqual(enq(m),frame(0x80,0x31,state=0x33))
            self.assertEqual(enq(m),frame(0x80,0x34,state=0x33))
            self.assertEqual(card_action(['--card-remove','1','--revision','ex',
                                         '--reader-state-dir',tmp]),0)
            self.assertEqual(enq(m),frame(0x80,0x30,state=0x33))
            self.assertEqual(enq(m),frame(0x80,0x30,state=0x30))
            self.assertFalse((slot/'remove_card.request').exists())
            m.close()

    def test_switch_selection_does_not_trigger_physical_insertion(self):
        with tempfile.TemporaryDirectory() as tmp:
            cards=reader_cards_dir(tmp,'cobra.ex',1)
            inventory=CardInventory(cards)
            inventory.create(b'A'*69);inventory.create(b'B'*69)
            slot=reader_slot_dir(tmp,'cobra.ex',1)
            m=C1231LR(cards,slot_directory=slot,selected_card='card.bin.1',
                       auto_insert_selected=False)
            self.assertEqual(card_action(['--card-swap','1:card.bin.2',
                                         '--revision','ex','--reader-state-dir',tmp]),0)
            enq(m)
            self.assertEqual(m.selected_card,'card.bin.2')
            self.assertEqual(m.position,0x30)
            m.request(request(0x33,b'010'))
            for _ in range(6):enq(m)
            self.assertEqual(m.position,0x30)
            self.assertEqual(card_action(['--card-insert','1','--revision','ex',
                                         '--reader-state-dir',tmp]),0)
            self.assertEqual(enq(m),frame(0x33,0x31,state=0x33))
            self.assertEqual(enq(m),frame(0x33,0x31,data=b'B'*69))
            eject(m);m.close()

if __name__=='__main__':
    unittest.main()
