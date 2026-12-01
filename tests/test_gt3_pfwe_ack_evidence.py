import hashlib
import shutil
import unittest
from dataclasses import replace

from research.gt3.pfwe_ack_evidence import AckEvidence, AckRejected, AckSample
from research.gt3.pfwe_handoff_candidate import build_handoff_guest
from research.gt3.build_guest import Arena, load_segment
from research.gt3.reloc_hooks import guest_symbols
from research.gt3.paused_pfim_bridge import verified_pfim_entry


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.e = AckEvidence(7)
        self.sample = AckSample(7, 0, 0, 0, 0)

    def test_idle_not_delivery(self):
        self.assertFalse(self.e.observe(self.sample))
        self.e.expect(1)
        self.assertFalse(self.e.observe(self.sample))
        self.assertEqual(self.e.pending, 1)

    def test_ack_requires_matching_id_generation_and_retirement(self):
        self.e.expect(1)
        self.assertFalse(self.e.observe(replace(self.sample, returned_generation=7, event_state=1)))
        self.assertFalse(self.e.observe(AckSample(7, 1, 7, 0, 1)))
        self.assertTrue(self.e.observe(AckSample(7, 1, 7, 0, 0)))
        self.assertEqual(self.e.retired, 1)
        self.e.expect(2)
        self.assertTrue(self.e.observe(AckSample(7, 2, 7, 0, 0)))

    def test_wrong_generation_is_sticky(self):
        self.e.expect(1)
        with self.assertRaises(AckRejected):
            self.e.observe(replace(self.sample, generation=8))
        with self.assertRaises(AckRejected):
            self.e.observe(self.sample)
        self.assertEqual(self.e.pending, 1)

    def test_wrong_ack_generation(self):
        self.e.expect(1)
        with self.assertRaises(AckRejected):
            self.e.observe(AckSample(7, 1, 8, 0, 0))

    def test_missing_ack_generation(self):
        self.e.expect(1)
        with self.assertRaises(AckRejected):
            self.e.observe(AckSample(7, 1, 0, 0, 0))

    def test_untracked_ack(self):
        with self.assertRaises(AckRejected):
            self.e.observe(AckSample(7, 1, 7, 0, 0))

    def test_skipped_id(self):
        self.e.expect(1)
        with self.assertRaises(AckRejected):
            self.e.observe(AckSample(7, 2, 7, 0, 0))

    def test_replayed_id(self):
        self.e.expect(1)
        self.e.observe(AckSample(7, 1, 7, 0, 0))
        with self.assertRaises(AckRejected):
            self.e.expect(1)

    def test_fault_preserves_pending(self):
        self.e.expect(1)
        with self.assertRaises(AckRejected):
            self.e.observe(replace(self.sample, fault=4))
        self.assertEqual(self.e.pending, 1)

    def test_invalid_generation(self):
        for v in (0, -1, True, 2**32):
            with self.assertRaises(ValueError):
                AckEvidence(v)
            with self.assertRaises(ValueError):
                build_handoff_guest(Arena(0x1801000, 0x8000), generation=v)


@unittest.skipUnless(shutil.which('clang') and shutil.which('ld.lld'), 'cross tools required')
class BuildTests(unittest.TestCase):
    def test_generation_build_at_two_addresses(self):
        for base in (0x1801000, 0x1d205c0):
            arena = Arena(base, 0x8000)
            first = build_handoff_guest(arena, generation=7)
            _, code = load_segment(first, arena)
            self.assertEqual(code, load_segment(build_handoff_guest(arena, generation=7), arena)[1])
            self.assertNotEqual(code, load_segment(build_handoff_guest(arena, generation=8), arena)[1])
            self.assertIn('pfwe_ack_pump', guest_symbols(first, required=('pfwe_ack_pump',)))
            verified_pfim_entry(first, code, base=base, mailbox=arena.mailbox)

    def test_previous_handoff_build_unchanged(self):
        arena = Arena(0x1801000, 0x8000)
        _, code = load_segment(build_handoff_guest(arena), arena)
        self.assertEqual(len(code), 2384)
        # No acknowledgement extension in the original experimental build.
        self.assertEqual(len(code), len(load_segment(build_handoff_guest(arena), arena)[1]))
