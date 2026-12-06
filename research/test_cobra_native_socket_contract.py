"""Offline contract tests; original ELF tests opt in with local environment paths."""
import os
from pathlib import Path
import unittest
from research.cobra_native_socket_contract import EX, JP, OfflinePair, audit_original
from tools.audit_cobra_native_socket import envelope


class PairTests(unittest.TestCase):
    def test_every_send_length_both_directions(self):
        pair = OfflinePair()
        for n in range(1, 2048):
            for role in (0, 1):
                data = bytes((i + role) % 256 for i in range(n))
                ticket = pair.begin(1-role, 2048)
                self.assertIsNone(pair.poll(1-role, ticket))
                self.assertEqual(pair.send(role, data), n)
                self.assertEqual(pair.poll(1-role, ticket), data)
        self.assertEqual(pair.sent, [2047, 2047])
        self.assertEqual(pair.received, [2047, 2047])

    def test_every_receive_capacity(self):
        for n in range(1, 2049):
            self.assertLessEqual(envelope(False, n)[1], 2112)
        self.assertEqual(envelope(True, 2047), (2112, 64))
        self.assertEqual(envelope(False, 2048), (64, 2112))

    def test_fifo_and_independent_pending(self):
        p = OfflinePair()
        a, b = p.begin(0, 2048), p.begin(1, 2048)
        self.assertIsNone(p.poll(0, a))
        p.send(0, b'one'); p.send(0, b'two')
        self.assertEqual(p.poll(1, b), b'one')
        self.assertIsNone(p.poll(0, a))
        self.assertEqual(p.poll(1, p.begin(1, 2048)), b'two')
        p.send(1, b'peer')
        self.assertEqual(p.poll(0, a), b'peer')

    def test_reject_overlapping_and_stale_receives(self):
        p = OfflinePair(); a = p.begin(0, 5)
        with self.assertRaises(ValueError): p.begin(0, 5)
        with self.assertRaises(ValueError): p.poll(1, a)
        q = OfflinePair(); q.begin(0, 5)
        with self.assertRaises(ValueError): q.poll(0, a)
        p.send(1, b'x'); p.poll(0, a)
        with self.assertRaises(ValueError): p.poll(0, a)

    def test_overflow_closes_both(self):
        p = OfflinePair(1); p.begin(0, 2)
        p.send(0, b'x')
        with self.assertRaises(ValueError): p.send(0, b'y')
        self.assertTrue(p.closed); self.assertFalse(any(p.queues)); self.assertEqual(p.pending, [None,None])
        with self.assertRaises(ValueError): p.send(1, b'z')

    def test_unqualified_truncation_closes_both(self):
        p = OfflinePair(); a = p.begin(0, 1); p.send(1, b'xx')
        with self.assertRaises(ValueError): p.poll(0, a)
        self.assertTrue(p.closed); self.assertFalse(any(p.queues))

    def test_invalid_lengths_and_roles(self):
        p = OfflinePair()
        for n in (0, 2048, 2049):
            with self.assertRaises(ValueError): p.send(0, bytes(n))
        for n in (0, 2049, True):
            with self.assertRaises(ValueError): p.begin(1, n)
        for role in (-1, 2, True):
            with self.assertRaises(ValueError): p.send(role, b'a')
        with self.assertRaises(ValueError): p.send(0, bytearray(b'a'))
        self.assertEqual(p.sent, [0, 0])

    def test_close_retires_ticket(self):
        p = OfflinePair(); a = p.begin(0, 2); p.close()
        with self.assertRaises(ValueError): p.poll(0, a)
        q = OfflinePair(); q.begin(0, 2)
        with self.assertRaises(ValueError): q.poll(0, a)


class OriginalTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv('COBRA_EX_ELF'), 'local original EX required')
    def test_ex(self):
        self.assertEqual(audit_original(Path(os.environ['COBRA_EX_ELF']), EX)['timeout_cases'], 66)

    @unittest.skipUnless(os.getenv('COBRA_JP_ELF'), 'local original JP required')
    def test_jp(self):
        self.assertEqual(audit_original(Path(os.environ['COBRA_JP_ELF']), JP)['timeout_cases'], 66)
