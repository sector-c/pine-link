"""No-emulator protocol opt-in policy: default research env vs owned manager."""
import unittest
from unittest.mock import patch
from arcade_profiles import EX, JP
from research.cobra_continuous_ex_jp_candidate import phase89_policy, run


class PolicyTests(unittest.TestCase):
    def test_opt_in_research_environment_preserves_previous_behavior(self):
        with patch.dict('os.environ', {'COBRA_EXPERIMENT_PHASE89_BARRIER': '1'}):
            self.assertTrue(phase89_policy(EX))
            self.assertFalse(phase89_policy(JP))
        with patch.dict('os.environ', {}, clear=True):
            self.assertFalse(phase89_policy(EX))

    def test_managed_explicit_false_overrides_inherited_environment(self):
        with patch.dict('os.environ', {'COBRA_EXPERIMENT_PHASE89_BARRIER': '1'}):
            self.assertFalse(phase89_policy(EX, False))
            self.assertTrue(phase89_policy(EX, True))
            self.assertFalse(phase89_policy(JP, False))

    def test_jp_rejects_ex_barrier_and_non_boolean(self):
        for profile, value in ((JP, True), (EX, 1), (EX, 'true')):
            with self.subTest(value=value, profile=profile), self.assertRaises(ValueError):
                phase89_policy(profile, value)

    def test_invalid_policy_fails_before_touching_clients(self):
        with self.assertRaises(ValueError):
            run((), 'unused', 1, profile=JP, phase89_barrier=True)

if __name__=='__main__': unittest.main()
