import unittest
from research.cobra_continuous_ex_jp_candidate import (
    phase89_sequence_allowed, phase89_release_sequence_allowed, cold_ex_sequence_budget)
from arcade_profiles import EX, JP


class Phase89SequenceTests(unittest.TestCase):
    def test_strict_rejects_observed_eight_mismatches(self):
        self.assertEqual([phase89_sequence_allowed(79, 78, strict=True) for _ in range(8)], [False]*8)

    def test_native_exact_sequence_and_wrap(self):
        for seq in (0, 79, 255):
            self.assertTrue(phase89_sequence_allowed(seq, seq, strict=True))
            self.assertFalse(phase89_sequence_allowed(seq, (seq-1)&255, strict=True))
            self.assertFalse(phase89_sequence_allowed(seq, (seq+1)&255, strict=True))

    def test_existing_behavior_preserved_outside_opt_in(self):
        self.assertTrue(phase89_sequence_allowed(79, 78))
        self.assertTrue(phase89_sequence_allowed(0, 255))
        self.assertFalse(phase89_sequence_allowed(79, 77))

    def test_budgeted_release_uses_only_original_current_or_previous_sequence(self):
        for expected in (0, 40, 255):
            for count in range(7):
                self.assertTrue(phase89_release_sequence_allowed(expected, expected, count))
                self.assertTrue(phase89_release_sequence_allowed(expected, (expected-1)&255, count))
                self.assertFalse(phase89_release_sequence_allowed(expected, (expected-2)&255, count))
            self.assertFalse(phase89_release_sequence_allowed(expected, (expected-1)&255, 7))
            self.assertTrue(phase89_release_sequence_allowed(expected, expected, 7))
            self.assertTrue(phase89_release_sequence_allowed(expected, expected, 8))
            self.assertFalse(phase89_release_sequence_allowed(expected, (expected-1)&255, 8))
            self.assertFalse(phase89_release_sequence_allowed(expected, expected, 9))


class ColdExHandshakeSequenceTests(unittest.TestCase):
    # Observed 2026-12-02 Windows EX PCB2 tail: eight different producer
    # counters/hashes, each carrying sequence 29 while native expected 30.
    # Native code increments its mismatch count on EACH delivered packet.
    RECORDED_TIMES = (2.663, 2.697, 2.731, 2.764, 2.798, 2.830, 2.864, 2.896)

    def test_real_windows_failure_cannot_reach_native_eight_mismatches(self):
        mismatches = 0
        accepted = []
        for _ in self.RECORDED_TIMES:
            allowed = cold_ex_sequence_budget(30, 29, mismatches, profile=EX, cold=True, mode=2)
            accepted.append(allowed)
            if allowed:
                mismatches += 1  # original EX handler's preceding-seq behavior
        self.assertEqual(accepted, [True] * 6 + [False] * 2)
        self.assertEqual(mismatches, 6)

    def test_exact_sequence_can_resume_without_forging_guest_counters(self):
        self.assertFalse(cold_ex_sequence_budget(30, 29, 6, profile=EX, cold=True, mode=2))
        self.assertTrue(cold_ex_sequence_budget(30, 30, 6, profile=EX, cold=True, mode=2))
        self.assertTrue(cold_ex_sequence_budget(0, 255, 5, profile=EX, cold=True, mode=2))
        self.assertFalse(cold_ex_sequence_budget(0, 255, 6, profile=EX, cold=True, mode=2))
        self.assertFalse(cold_ex_sequence_budget(30, 28, 0, profile=EX, cold=True, mode=2))

    def test_non_ex_and_non_cold_relay_unchanged(self):
        for p, cold, mode in ((JP, True, 2), (EX, False, 2), (EX, True, 3)):
            self.assertTrue(cold_ex_sequence_budget(30, 29, 7, profile=p, cold=cold, mode=mode))
        # Do not permit changing the exact phase89 eligibility contract.
        self.assertTrue(phase89_release_sequence_allowed(30, 29, 6))
        self.assertFalse(phase89_release_sequence_allowed(30, 29, 7))
