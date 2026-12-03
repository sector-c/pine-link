"""Eject with no card completes on the first ENQ (Cobra name-entry freeze).

Experiment 4 (runs L1, u1): Cobra cancelled a card wait with 0x80 while no
card was present. The model answered RUNNING with R=30; Cobra resent 0x80 and
then never polled again, so both cabinets froze at name entry.
"""
import tempfile
import unittest

from adapters.reader.c1231lr import C1231LR
from hub.reader_paths import reader_cards_dir, reader_slot_dir
from tests.test_reader_physical_lifecycle import request, enq


def rps(reply):
    return reply[2], reply[3], reply[4], reply[5]


class EmptyEjectTests(unittest.TestCase):
    def reader(self, temp, events=None):
        return C1231LR(reader_cards_dir(temp, 'cobra.ex', 1),
                       slot_directory=reader_slot_dir(temp, 'cobra.ex', 1),
                       event_callback=(lambda a, n: events.append((a, n))) if events is not None else None)

    def test_card_wait_cancelled_by_eject_completes_immediately(self):
        with tempfile.TemporaryDirectory() as temp:
            events = []
            reader = self.reader(temp, events)
            reader.request(request(0x33, b'010'))
            enq(reader); self.assertEqual(rps(enq(reader)), (0x33, 0x30, 0x30, 0x34))
            self.assertEqual(reader.request(request(0x80)), b'\x06')
            self.assertEqual(rps(enq(reader)), (0x80, 0x30, 0x30, 0x30))
            # A duplicate eject is answered and completes too.
            self.assertEqual(reader.request(request(0x80)), b'\x06')
            self.assertEqual(rps(enq(reader)), (0x80, 0x30, 0x30, 0x30))
            self.assertIn(('REMOVED', '-'), events)
            reader.close()

    def test_eject_with_card_keeps_physical_sequence(self):
        with tempfile.TemporaryDirectory() as temp:
            reader = self.reader(temp)
            reader.request(request(0xb0, b'1'))
            reader.request(request(0x80))
            replies = [rps(enq(reader)) for _ in range(5)]
            self.assertEqual(replies[0], (0x80, 0x31, 0x30, 0x33))
            self.assertEqual(replies[2], (0x80, 0x34, 0x30, 0x33))
            self.assertEqual(replies[4], (0x80, 0x30, 0x30, 0x30))
            reader.close()


if __name__ == '__main__':
    unittest.main()
