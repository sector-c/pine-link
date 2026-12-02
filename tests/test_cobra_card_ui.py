"""Native ownership-menu shots, actual reader lifecycle, and stale events."""
import tempfile
import unittest
from pathlib import Path
from adapters.reader.c1231lr import C1231LR, frame
from adapters.reader.card_inventory import CardInventory
from adapters.reader.ui_insert import UiInsertMailbox
from research.loco.cobra_card_ui import CardUiGate, PROFILES, TRIGGER, OFFSCREEN
from tests.test_reader_physical_lifecycle import request, enq, eject

WAIT = frame(0x33, 0x30, state=0x34)


class Peer:
    def __init__(self, gate):
        self.gate = gate
        self.phase = self.actual = 28
        self.selection = 1
        self.x, self.y = 171, 257
        self.valid = 1
        self.pointer = 0xce8cb0
        self.switches = self.edge = 0
        self.raw_x, self.raw_y = 0xbb49, 0x9357
        self.fail = False

    def words(self, addresses):
        if self.fail:
            raise OSError('unavailable')
        values = dict(zip(self.gate.addresses, (self.phase, self.selection,
                      self.x, self.y, 0, self.valid, self.pointer, self.edge, self.actual)))
        values.update({self.pointer+0x10: self.switches << 16,
                       self.pointer+0x64: self.raw_x << 16, self.pointer+0x68: self.raw_y})
        return tuple(values[a] for a in addresses)


class CardUiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.mailbox = root/'run'; self.mailbox.mkdir()
        self.cards = root/'cards'; self.cards.mkdir()
        self.slot = root/'slot'; self.slot.mkdir()
        CardInventory(self.cards).create(b'R'*69)
        self.reader = C1231LR(self.cards, slot_directory=self.slot,
                              selected_card='card.bin.1', auto_insert_selected=False,
                              ui_insert_dir=self.mailbox)
        self.addCleanup(self.reader.close)
        self.now = 0.
        self.gate = CardUiGate('cobra.ex', self.mailbox, clock=lambda:self.now)
        self.peer = Peer(self.gate)

    def wait_for_card(self):
        self.reader.request(request(0x33,b'010'))
        self.gate.delivered(enq(self.reader))
        self.assertEqual(enq(self.reader), WAIT)
        self.gate.delivered(WAIT)

    def poll(self, mask=0, edge=0):
        self.now += .01
        self.peer.switches, self.peer.edge = mask, edge
        return self.gate.poll(self.peer)

    def test_two_full_read_eject_cycles(self):
        for _ in range(2):
            self.wait_for_card()
            self.assertFalse(self.poll(TRIGGER))  # held before waiting
            self.assertFalse(self.poll())
            self.assertEqual(enq(self.reader), WAIT)
            self.assertTrue(self.poll(TRIGGER, TRIGGER))
            self.assertFalse(self.poll(TRIGGER))
            self.assertEqual(enq(self.reader), frame(0x33,0x31,state=0x33))
            self.assertEqual(enq(self.reader), frame(0x33,0x31,data=b'R'*69))
            self.gate.delivered(frame(0x33,0x31,data=b'R'*69))
            self.assertEqual(eject(self.reader)[-1], frame(0x80,0x30))
        self.assertEqual(self.gate.queued, 2)
        self.assertEqual((self.cards/'card.bin.1').read_bytes(), b'R'*69)

    def test_reject_no_offscreen_dead_zone_stale_aim_and_other_menus(self):
        self.wait_for_card()
        for field, value, mask in [('selection',2,TRIGGER), ('x',320,TRIGGER),
                                   ('y',448,TRIGGER), ('valid',0,TRIGGER),
                                   ('raw_x',0x45f1,TRIGGER), ('phase',29,TRIGGER),
                                   ('actual',29,TRIGGER), ('selection',1,TRIGGER|OFFSCREEN)]:
            with self.subTest(field=field, value=value, mask=mask):
                old = getattr(self.peer,field)
                setattr(self.peer,field,value)
                self.poll()
                self.assertFalse(self.poll(mask,TRIGGER))
                setattr(self.peer,field,old)
                self.assertFalse(self.poll(TRIGGER))  # moving while held cannot insert
                self.assertEqual(enq(self.reader), WAIT)
        self.poll()
        self.assertTrue(self.poll(TRIGGER))

    def test_old_read_token_cannot_cross_new_command(self):
        self.wait_for_card()
        old = self.gate.token
        self.poll(); self.assertTrue(self.poll(TRIGGER))
        self.reader.request(request(0x80))
        self.assertFalse(self.gate.mailbox.shoot(old))
        self.gate.reset()
        self.wait_for_card()
        self.assertNotEqual(self.gate.token, old)
        # Even a late old marker cannot authorize new read.
        self.gate.mailbox.pulse.write_text(old+'\n')
        self.assertEqual(enq(self.reader), WAIT)

    def test_unavailable_reads_disarm_and_missing_selection_is_not_blank(self):
        self.wait_for_card(); self.poll()
        self.peer.fail=True
        self.assertFalse(self.poll(TRIGGER))
        self.peer.fail=False
        self.assertFalse(self.poll(TRIGGER))
        self.reader.select_card('blank')
        self.poll(); self.assertTrue(self.poll(TRIGGER))
        self.assertEqual(enq(self.reader), WAIT)
        self.assertEqual(self.reader.position, 0x30)

    def test_jp_independent_profile_layout_and_same_lifecycle(self):
        self.gate = CardUiGate('cobra.jp', self.mailbox, clock=lambda:self.now)
        self.peer = Peer(self.gate)
        self.assertEqual(PROFILES['cobra.jp'][6:8], (0x59B620, 0x59B628))
        self.wait_for_card(); self.poll()
        self.assertFalse(self.poll(TRIGGER | OFFSCREEN, TRIGGER))
        self.poll()
        self.assertTrue(self.poll(TRIGGER, TRIGGER))
        self.assertEqual(enq(self.reader), frame(0x33,0x31,state=0x33))
        self.assertEqual(enq(self.reader), frame(0x33,0x31,data=b'R'*69))
        self.assertEqual(eject(self.reader)[-1], frame(0x80,0x30))

    def test_delayed_held_shot_without_edge_is_not_replayed(self):
        self.wait_for_card(); self.poll()
        self.now += .2
        self.assertFalse(self.poll(TRIGGER))
        self.poll()
        self.assertTrue(self.poll(TRIGGER, TRIGGER))

    def test_busy_saved_card_remains_locked_until_fresh_retry(self):
        other = C1231LR(self.cards, selected_card='card.bin.1')
        self.addCleanup(other.close)
        other.request(request(0x33,b'010'))
        enq(other); enq(other); enq(other)
        self.assertEqual(other.position,0x31)
        self.wait_for_card(); self.poll(); self.assertTrue(self.poll(TRIGGER,TRIGGER))
        self.assertEqual(enq(self.reader),WAIT)
        eject(other)
        self.assertEqual(enq(self.reader),WAIT)
        self.poll(); self.assertTrue(self.poll(TRIGGER,TRIGGER))
        self.assertEqual(enq(self.reader),frame(0x33,0x31,state=0x33))

    def test_manual_operator_request_takes_precedence(self):
        self.wait_for_card(); self.poll()
        self.assertTrue(self.poll(TRIGGER))
        (self.slot/'insert_card.request').write_text('blank\n')
        self.assertEqual(enq(self.reader), frame(0x33,0x31,state=0x33))
        self.assertIsNone(self.reader._loaded_name)

if __name__ == '__main__': unittest.main()
