import unittest
from unittest.mock import Mock

from hub.gt3_autostage import FreshStageGate
from hub.gt3_race import RaceLifecycle
from hub.gt3_phase import PhaseObservation, NativePhaseObservation
from hub.gt3_menu import MenuEvidence, IDENTITY


def row(**changes):
    return dict(dict(info=(IDENTITY, 1), consistent=True, name='ar/top',
                     exited=0, decided=0, layout=1, owner=1,
                     watches=(0, 1, 0, 0, 0)), **changes)


class GateTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.
        self.provider = Mock(return_value=row())
        self.gate = FreshStageGate(self.provider, clock=lambda: self.now)

    def test_distinct_samples(self):
        self.assertFalse(self.gate.ready(None))
        self.assertFalse(self.gate.ready(None))
        self.assertEqual(self.provider.call_count, 1)
        self.now = .2
        self.assertTrue(self.gate.ready(None))

    def test_invalid_and_stale_samples(self):
        self.assertFalse(self.gate.ready(None))
        self.now = .2
        self.provider.return_value = row(watches=(0, 1, 1, 0, 0))
        self.assertFalse(self.gate.ready(None))
        self.now = .4
        self.provider.return_value = row()
        self.assertFalse(self.gate.ready(None))
        self.now = 2.
        self.assertFalse(self.gate.ready(None))
        self.now = 30.
        with self.assertRaises(RuntimeError):
            self.gate.ready(None)

    def test_wrong_page_and_running(self):
        for changes in ({'name': 'ar/connect'}, {'info': (IDENTITY, 0)},
                        {'decided': 1}, {'consistent': False}):
            self.provider.return_value = row(**changes)
            self.assertFalse(self.gate.ready(None))
            self.now += .2
            self.assertFalse(self.gate.ready(None))
            self.now += .2


class RaceTests(unittest.TestCase):
    def observation(self, phase, menu, *, generation=1, history=True):
        peer = 'arcade' if menu == 'arcade-candidate' else menu
        return NativePhaseObservation(
            PhaseObservation(phase, '', generation, history, 1),
            MenuEvidence(menu, (peer, peer)))

    def test_return_is_not_completion_and_new_race_resets(self):
        r = RaceLifecycle()
        active = self.observation('frame-exchange', 'no-active-page')
        returned = self.observation('frame-history', 'course-selection')
        self.assertEqual(r.observe(active).state, 'frame-exchange')
        self.assertEqual(r.observe(returned).state, 'menu-return-candidate')
        result = r.observe(returned)
        self.assertEqual(result.state, 'menu-return-unverified')
        self.assertFalse(result.completed)
        self.assertTrue(result.membership_locked)
        self.assertEqual(r.observe(active).return_samples, 0)
        self.assertEqual(r.observe(returned).return_samples, 1)

    def test_unknown_and_generation_reset(self):
        r = RaceLifecycle()
        returned = self.observation('frame-history', 'arcade-candidate')
        r.observe(returned)
        r.observe(self.observation('unknown', 'arcade-candidate'))
        self.assertEqual(r.observe(returned).return_samples, 1)
        new = self.observation('frame-history', 'arcade-candidate', generation=2)
        self.assertEqual(r.observe(new).return_samples, 1)


if __name__ == '__main__':
    unittest.main()
