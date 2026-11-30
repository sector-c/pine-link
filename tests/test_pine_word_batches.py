import struct
import unittest
from pine_sol import Pine


class FakePine(Pine):
    def __init__(self):
        super().__init__('unused')
        self.calls = []
        self.responses = []
        self.closed = 0

    def call(self, command):
        self.calls.append(command)
        if self.responses:
            response = self.responses.pop(0)
            if isinstance(response, Exception):
                raise response
            return response
        if command[0] == 2:
            return b''.join(struct.pack('<I', a) for _, a in struct.iter_unpack('<BI', command))
        return b''

    def close(self):
        self.closed += 1


class BatchTests(unittest.TestCase):
    def test_order_and_read_chunking(self):
        p = FakePine()
        addresses = tuple(range(800, 0, -4))
        self.assertEqual(p.words(iter(addresses)), addresses)
        self.assertEqual([len(c) for c in p.calls], [128 * 5, 72 * 5])

    def test_write_order_and_chunking(self):
        p = FakePine()
        entries = tuple((i * 4, i) for i in range(201))
        p.write_words(iter(entries))
        self.assertEqual([len(c) for c in p.calls], [900, 900, 9])
        self.assertEqual(tuple((a, v) for _, a, v in struct.iter_unpack('<BII', b''.join(p.calls))), entries)

    def test_invalid_later_item_causes_no_io(self):
        p = FakePine()
        for entries in ([(0, 1)] * 100 + [(1, 2)], [(0, True)], [(0, -1)], [(True, 0)]):
            with self.assertRaises(ValueError):
                p.write_words(entries)
        with self.assertRaises(ValueError):
            p.words([0] * 128 + [0xffffffff])
        self.assertFalse(p.calls)

    def test_short_read_closes(self):
        p = FakePine(); p.responses = [b'']
        with self.assertRaises(RuntimeError):
            p.words([0])
        self.assertEqual(p.closed, 1)

    def test_failed_write_not_replayed_or_continued(self):
        p = FakePine(); p.responses = [b'', OSError('disconnected')]
        with self.assertRaises(OSError):
            p.write_words((i * 4, i) for i in range(201))
        self.assertEqual(len(p.calls), 2)

    def test_unexpected_write_reply_closes(self):
        p = FakePine(); p.responses = [b'bad']
        with self.assertRaises(RuntimeError):
            p.write_words([(0, 1)])
        self.assertEqual(p.closed, 1)

    def test_empty_and_limits(self):
        p = FakePine()
        self.assertEqual(p.words([]), ())
        p.write_words([])
        with self.assertRaises(ValueError):
            p.words([0] * 1025)
        with self.assertRaises(ValueError):
            p.write_words([(0, 0)] * 1025)
        self.assertFalse(p.calls)
