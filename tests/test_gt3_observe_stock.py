"""Offline, never writes guest memory or starts an emulator."""
import unittest

from research.gt3.observe_stock import (
    EXPECTED_IDENTITY, ProbeRejected, SIGNATURES, WATCHES, snapshot,
)


class FakePine:
    def __init__(self):
        self.identity = EXPECTED_IDENTITY
        self.status = 0
        self.values = dict(SIGNATURES)
        self.values.update({address: i for i, (_, address) in enumerate(WATCHES)})
        self.calls = []

    def info(self):
        self.calls.append(('info',))
        return self.identity, self.status

    def read(self, address):
        self.calls.append(('read', address))
        return self.values[address]

    def write_block(self, *_):
        raise AssertionError('probe must never write')


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.p = FakePine()

    def test_complete_read_only_observation(self):
        report = snapshot(self.p)
        self.assertEqual(report.identity, EXPECTED_IDENTITY)
        self.assertEqual(report.fields['sequence'], 2)
        self.assertEqual(report.lifecycle, 'unclassified')
        self.assertFalse(report.installation_allowed)
        self.assertEqual(sum(call[0] == 'read' for call in self.p.calls), len(SIGNATURES) + 2 * len(WATCHES) + 1)

    def test_wrong_revision_rejects_before_any_reads(self):
        for identity in (("pbpx-95503", "8aa991b0", "1.00"),
                         ("pbpx-95503", "ffffffff", "1.10"),
                         ("slus-20645", "8aa991b0", "1.10")):
            with self.subTest(identity=identity):
                p = FakePine(); p.identity = identity
                with self.assertRaises(ProbeRejected):
                    snapshot(p)
                self.assertEqual(p.calls, [('info',)])

    def test_not_running_rejects_before_any_reads(self):
        self.p.status = 1
        with self.assertRaises(ProbeRejected):
            snapshot(self.p)
        self.assertEqual(self.p.calls, [('info',)])

    def test_unknown_signature_rejected(self):
        address, _ = SIGNATURES[5]
        self.p.values[address] = 0
        with self.assertRaisesRegex(ProbeRejected, 'signature mismatch'):
            snapshot(self.p)

    def test_watch_transition_rejected(self):
        original = self.p.read
        address = WATCHES[2][1]
        count = 0
        def mutate(target):
            nonlocal count
            if target == address:
                count += 1
                if count == 2:
                    self.p.values[address] += 1
            return original(target)
        self.p.read = mutate
        with self.assertRaisesRegex(ProbeRejected, 'ambiguous'):
            snapshot(self.p)

    def test_watch_transition_reported_without_claiming_coherence(self):
        original = self.p.read
        address = WATCHES[2][1]
        count = 0
        def mutate(target):
            nonlocal count
            if target == address:
                count += 1
                if count == 2:
                    self.p.values[address] += 1
            return original(target)
        self.p.read = mutate
        report = snapshot(self.p, allow_changing=True)
        self.assertEqual(report.unstable_fields, {'sequence': (2, 3)})
        self.assertEqual(report.fields['sequence'], 3)
        self.assertFalse(report.installation_allowed)
        self.assertEqual(report.lifecycle, 'unclassified')

    def test_identity_change_mid_sample_rejected(self):
        original = self.p.info
        calls = 0
        def mutate():
            nonlocal calls
            calls += 1
            if calls == 2:
                self.p.identity = ('other', '00000000', '1.0')
            return original()
        self.p.info = mutate
        with self.assertRaises(ProbeRejected):
            snapshot(self.p)

    def test_code_change_mid_sample_rejected(self):
        original = self.p.read
        first_addr = SIGNATURES[0][0]
        seen = 0
        def mutate(address):
            nonlocal seen
            if address == first_addr:
                seen += 1
                if seen == 2:
                    self.p.values[address] = 0
            return original(address)
        self.p.read = mutate
        with self.assertRaisesRegex(ProbeRejected, 'code changed'):
            snapshot(self.p)

    def test_invalid_read_rejected(self):
        address = SIGNATURES[0][0]
        for value in (-1, 2**32, True, '0x3c020035'):
            with self.subTest(value=value):
                p = FakePine(); p.values[address] = value
                with self.assertRaises(ProbeRejected):
                    snapshot(p)


if __name__ == '__main__':
    unittest.main()
