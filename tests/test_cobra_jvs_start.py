"""Read-only JVS Start edges and original C1231LR card handoff."""
import tempfile
import unittest

from adapters.reader.c1231lr import C1231LR, frame
from adapters.reader.card_inventory import CardInventory
from hub.card_picker import CardPicker
from hub.reader_paths import reader_cards_dir, reader_slot_dir
from research.loco.cobra_jvs_start import JvsStartCardGate, SWITCH_WORDS
from tests.test_reader_physical_lifecycle import request, enq, eject

WAIT = frame(0x33, 0x30, state=0x34)


class FakePine:
    def __init__(self):
        self.raw = 0
        self.transformed = 0
        self.fail = False
        self.addresses_seen = []

    def words(self, addresses):
        self.addresses_seen.append(tuple(addresses))
        if self.fail:
            raise OSError('PINE input unavailable')
        return ((self.raw & 0xFFFF) << 16, (self.transformed & 0xFFFF) << 16)

    def switch(self, *, start=False, pedal=False, trigger=False):
        # The original game byte-swaps the physical JVS switch bytes.
        self.raw = ((0x8000 if start else 0) |
                    (0x0080 if pedal else 0) |
                    (0x0800 if trigger else 0))
        self.transformed = self.raw & 0xFFFC


class CobraJvsStartTests(unittest.TestCase):
    def test_known_revision_specific_original_ee_switch_words(self):
        self.assertEqual(SWITCH_WORDS, {
            'cobra.ex': (0x00CF8530, 0x00CF8B10),
            'cobra.jp': (0x00CF8730, 0x00CF8D10),
        })

    def test_requires_original_waiting_then_released_to_pressed_start(self):
        for revision in SWITCH_WORDS:
            with self.subTest(revision=revision):
                calls = []
                now = [0.0]
                peer = FakePine()
                gate = JvsStartCardGate(revision, lambda: calls.append(1) or True,
                                        interval=.01, clock=lambda: now[0])
                peer.switch(start=True)
                self.assertFalse(gate.poll(peer))
                gate.on_delivered_reader_status(frame(0x33, 0x30, state=0x33))
                self.assertFalse(gate.poll(peer))
                gate.on_delivered_reader_status(WAIT)
                self.assertFalse(gate.poll(peer))  # held Start must NOT insert
                peer.switch(start=False, pedal=True, trigger=True)
                now[0] += .02
                self.assertFalse(gate.poll(peer))
                peer.switch(start=True, pedal=True, trigger=True)
                now[0] += .02
                self.assertTrue(gate.poll(peer))
                self.assertEqual(len(calls), 1)
                self.assertEqual(peer.addresses_seen[-1], SWITCH_WORDS[revision])
                now[0] += .02
                self.assertFalse(gate.poll(peer))
                self.assertEqual(len(calls), 1)
                gate.on_delivered_reader_status(frame(0x80, 0x30))
                gate.on_delivered_reader_status(WAIT)
                self.assertFalse(gate.poll(peer))
                peer.switch(start=False)
                now[0] += .02
                gate.poll(peer)
                peer.switch(start=True)
                now[0] += .02
                self.assertTrue(gate.poll(peer))
                self.assertEqual(len(calls), 2)

    def test_inconsistent_or_unreadable_guest_input_fails_closed(self):
        peer = FakePine()
        calls = []
        now = [0.0]
        gate = JvsStartCardGate('cobra.ex', lambda: calls.append(1) or True,
                                interval=.01, clock=lambda: now[0])
        gate.on_delivered_reader_status(WAIT)
        peer.switch(start=False)
        self.assertFalse(gate.poll(peer))
        peer.switch(start=True)
        peer.transformed = 0  # Original raw/processed guest words disagree.
        now[0] += .02
        self.assertFalse(gate.poll(peer))
        peer.fail = True
        now[0] += .02
        self.assertFalse(gate.poll(peer))
        self.assertEqual(gate.read_failures, 1)
        self.assertFalse(calls)
        gate.on_delivered_reader_status(frame(0x10, 0x30))
        peer.fail = False
        now[0] += .02
        self.assertFalse(gate.poll(peer))
        self.assertFalse(calls)

    def test_actual_reader_waits_then_inserts_on_start_and_ejects_itself(self):
        with tempfile.TemporaryDirectory() as root:
            cards = reader_cards_dir(root, 'cobra.ex', 1)
            slot = reader_slot_dir(root, 'cobra.ex', 1)
            CardInventory(cards).create(b'V' * 69)
            reader = C1231LR(cards, slot_directory=slot,
                             selected_card='card.bin.1', auto_insert_selected=False)
            picker = CardPicker(root, 'cobra.ex', 1)
            peer = FakePine()
            now = [0.0]
            gate = JvsStartCardGate('cobra.ex', picker.insert_selected_from_jvs,
                                    interval=.01, clock=lambda: now[0])
            reader.request(request(0x33, b'010'))
            self.assertEqual(enq(reader), frame(0x33, 0x30, state=0x33))
            self.assertEqual(enq(reader), WAIT)
            gate.on_delivered_reader_status(WAIT)
            for _ in range(4):
                self.assertEqual(enq(reader), WAIT)
            peer.switch(start=False)
            gate.poll(peer)
            peer.switch(start=True)
            now[0] += .02
            self.assertTrue(gate.poll(peer))
            self.assertEqual(enq(reader), frame(0x33, 0x31, state=0x33))
            self.assertEqual(enq(reader), frame(0x33, 0x31, data=b'V' * 69))
            self.assertEqual(eject(reader)[-1], frame(0x80, 0x30))
            self.assertEqual(reader.position, 0x30)
            self.assertEqual(CardInventory(cards).names(), ('card.bin.1',))
            reader.close()

    def test_jvs_start_does_not_override_manual_or_blank_insertion(self):
        with tempfile.TemporaryDirectory() as root:
            picker = CardPicker(root, 'cobra.jp', 1)
            CardInventory(picker.cards_directory).create(b'A' * 69)
            self.assertFalse(picker.insert_selected_from_jvs())  # no selected card
            picker.request('card.bin.1')
            # Only an accepted selection counts; request marker is pending.
            self.assertFalse(picker.insert_selected_from_jvs())
            (picker.directory / 'selected_card.current').write_text('card.bin.1\n')
            (picker.directory / 'insert_card.request').write_text('blank\n')
            self.assertFalse(picker.insert_selected_from_jvs())
            self.assertEqual((picker.directory / 'insert_card.request').read_text(), 'blank\n')
            (picker.directory / 'insert_card.request').unlink()
            self.assertTrue(picker.insert_selected_from_jvs())
            self.assertEqual((picker.directory / 'insert_card.jvs.request').read_text(), 'card.bin.1\n')


    def test_jvs_pulse_expires_if_guest_abandons_original_read(self):
        with tempfile.TemporaryDirectory() as root:
            cards = reader_cards_dir(root, 'cobra.ex', 1)
            slot = reader_slot_dir(root, 'cobra.ex', 1)
            CardInventory(cards).create(b'C' * 69)
            reader = C1231LR(cards, slot_directory=slot,
                             selected_card='card.bin.1', auto_insert_selected=False)
            picker = CardPicker(root, 'cobra.ex', 1)
            reader.request(request(0x33, b'010'))
            self.assertEqual(enq(reader), frame(0x33, 0x30, state=0x33))
            self.assertEqual(enq(reader), WAIT)
            self.assertTrue(picker.insert_selected_from_jvs())
            self.assertTrue((slot / 'insert_card.jvs.request').is_file())
            # Cobra abandons the read before another ENQ; no stale pulse.
            reader.request(request(0x10, b'1'))
            self.assertFalse((slot / 'insert_card.jvs.request').exists())
            reader.request(request(0x33, b'010'))
            self.assertEqual(enq(reader), frame(0x33, 0x30, state=0x33))
            for _ in range(5):
                self.assertEqual(enq(reader), WAIT)
            self.assertEqual(reader.position, 0x30)
            reader.close()


if __name__ == '__main__':
    unittest.main()
