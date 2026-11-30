import unittest
from research.cobra_continuous_ex_jp_candidate import phase89_sequence_allowed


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
