"""Only harmless card lifecycle metadata is passed to the console."""
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest

from adapters.reader.c1231lr import C1231LR
from adapters.reader.card_inventory import CardInventory
from hub.card_picker import CardPicker
from hub.reader_auto import ReaderAuto
from hub.reader_paths import reader_cards_dir, reader_slot_dir
from tests.test_reader_physical_lifecycle import request, enq, eject


class ReaderCardEventTests(unittest.TestCase):
    def test_purchase_select_eject_then_next_game_reinsert(self):
        with tempfile.TemporaryDirectory() as temp:
            card_dir=reader_cards_dir(temp,'cobra.ex',1)
            slot=reader_slot_dir(temp,'cobra.ex',1)
            events=[]
            reader=C1231LR(card_dir, slot_directory=slot,
                           event_callback=lambda act,name: events.append((act,name)))
            reader.request(request(0xb0,b'1'))
            reader.request(request(0x53,b'010'+b'N'*69))
            eject(reader)
            self.assertEqual((card_dir/'card.bin.1').stat().st_size,69)
            self.assertEqual((slot/'selected_card.current').read_text().strip(),'card.bin.1')
            self.assertIn(('CREATED','card.bin.1'),events)
            self.assertIn(('SELECTED','card.bin.1'),events)
            self.assertIn(('EJECTED','card.bin.1'),events)
            self.assertIn(('REMOVED','card.bin.1'),events)
            reader.request(request(0x33,b'010'))
            enq(reader);enq(reader)
            self.assertIn(('WAITING','card.bin.1'),events)
            # Card selection is not physical insertion.
            self.assertEqual(reader.position,0x30)
            CardPicker(temp,'cobra.ex',1).insert()
            enq(reader)
            self.assertIn(('INSERTED','card.bin.1'),events)
            self.assertEqual(enq(reader)[6:-2],b'N'*69)
            eject(reader)
            self.assertEqual(CardInventory(card_dir).names(),('card.bin.1',))
            reader.close()

    def test_log_delivery_from_model_to_hub_validates_names_and_once_only(self):
        with tempfile.TemporaryDirectory() as temp:
            notices=[]
            hub=ReaderAuto(None,Path(temp)/'root',notice=notices.append)
            log_path=Path(temp)/'bridge.log'
            cards=reader_cards_dir(temp,'cobra.ex',1)
            cards.mkdir(parents=True)
            s=SimpleNamespace(log_path=log_path,log_offset=0,log_pending='',
                              authenticated=True,model_failure_reported=False,
                              slot=1,cards=cards,protocol_id='cobra.ex',adapter_id='sanwa_c1231lr',
                              ui_insert_dir=None)
            log_path.write_text('READER_CARD_EVENT CREATED card.bin.1\n'
                                'READER_CARD_EVENT SELECTED card.bin.1\n'
                                'READER_CARD_EVENT WAITING card.bin.1\n'
                                'READER_CARD_EVENT CREATED ../secret\n'
                                'READER_CARD_EVENT CREATED card.bin.2 EXTRA\n'
                                'READER_CARD_EVENT UPDATED card.bin.1', encoding='utf-8')
            hub._read_log(s)
            self.assertEqual(len(notices),3)
            self.assertIn(str(cards/'card.bin.1'),notices[0])
            self.assertIn('automatic reinsertion pending',notices[2])
            hub._read_log(s)
            self.assertEqual(len(notices),3)
            with log_path.open('a',encoding='utf-8') as log:
                log.write('\n')
            hub._read_log(s)
            self.assertEqual(len(notices),4)
            self.assertIn('READER CARD UPDATED',notices[3])
            self.assertNotIn('secret',' '.join(notices))
            hub.close()

    def test_blank_waiting_still_displays_manual_insertion_hint(self):
        with tempfile.TemporaryDirectory() as temp:
            notices=[]
            hub=ReaderAuto(None,Path(temp)/'root',notice=notices.append)
            path=Path(temp)/'reader.log'
            path.write_text('READER_CARD_EVENT WAITING blank\n'
                            'READER_CARD_EVENT WAITING -\n',encoding='utf-8')
            s=SimpleNamespace(log_path=path,log_offset=0,log_pending='',
                              authenticated=True,model_failure_reported=False,
                              slot=2,cards=reader_cards_dir(temp,'cobra.jp',2),
                              protocol_id='cobra.jp',adapter_id='sanwa_c1231lr')
            hub._read_log(s)
            self.assertEqual(len(notices),2)
            self.assertTrue(all('START_RELAY.cmd --card-insert 2 --revision jp' in x
                                for x in notices))
            hub.close()

    def test_logger_failure_does_not_affect_purchase(self):
        with tempfile.TemporaryDirectory() as temp:
            def broken(*args): raise RuntimeError('test diagnostic unavailable')
            reader=C1231LR(temp,event_callback=broken)
            reader.request(request(0xb0,b'1'))
            reader.request(request(0x53,b'010'+b'A'*69))
            eject(reader)
            self.assertEqual((Path(temp)/'card.bin.1').read_bytes(),b'A'*69)
            reader.close()


if __name__=='__main__':
    unittest.main()
