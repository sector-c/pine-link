import unittest
from research.gt3.control_echo_guard import (
    ControlEchoGuard, ControlStorm, PFIM_CONTROL)


class FakeClock:
    def __init__(self):
        self.now=0.0
    def __call__(self):
        return self.now


class ControlEchoTests(unittest.TestCase):
    def test_six_real_controls_per_peer_does_not_trip(self):
        t=FakeClock()
        g=ControlEchoGuard(clock=t)
        for rid in range(1,7):
            g.observe(0,rid,0,PFIM_CONTROL)
            g.observe(1,rid,0x40000000,b'')
            t.now+=.5
        self.assertFalse(g.faulted)

    def test_storm_is_rejected_not_silently_suppressed(self):
        t=FakeClock()
        g=ControlEchoGuard(clock=t,window_seconds=5,max_identical=24)
        for rid in range(1,25):
            g.observe(0,rid,0,PFIM_CONTROL)
            t.now+=.1
        with self.assertRaisesRegex(ControlStorm,'echo loop'):
            g.observe(0,25,0,PFIM_CONTROL)
        self.assertTrue(g.faulted)
        with self.assertRaisesRegex(ControlStorm,'terminal'):
            g.observe(0,26,0,PFIM_CONTROL)

    def test_separate_peer_counts_not_combined(self):
        t=FakeClock()
        g=ControlEchoGuard(clock=t,max_identical=4)
        for rid in range(1,5):
            g.observe(0,rid,0,PFIM_CONTROL)
            g.observe(1,rid,0,PFIM_CONTROL)
        self.assertFalse(g.faulted)
        with self.assertRaises(ControlStorm):
            g.observe(1,5,0,PFIM_CONTROL)

    def test_window_expiry_is_allowed(self):
        t=FakeClock()
        g=ControlEchoGuard(clock=t,window_seconds=5,max_identical=2)
        for rid in range(1,21):
            g.observe(0,rid,0,PFIM_CONTROL)
            t.now+=3.0
        self.assertFalse(g.faulted)

    def test_no_interference_with_other_original_control_shapes(self):
        t=FakeClock()
        g=ControlEchoGuard(clock=t,max_identical=1)
        g.observe(0,1,0,PFIM_CONTROL)
        g.observe(0,2,0x40000000,b'')
        g.observe(0,3,0,bytes.fromhex('0102000000000000'))
        self.assertFalse(g.faulted)
        with self.assertRaises(ControlStorm):
            g.observe(0,4,0,PFIM_CONTROL)

    def test_replay_or_clock_regression_faults(self):
        t=FakeClock()
        g=ControlEchoGuard(clock=t)
        g.observe(0,1,0,PFIM_CONTROL)
        with self.assertRaisesRegex(ControlStorm,'stale'):
            g.observe(0,1,0,PFIM_CONTROL)
        h=ControlEchoGuard(clock=t)
        h.observe(0,1,0,PFIM_CONTROL)
        t.now=-1
        with self.assertRaisesRegex(ControlStorm,'nonmonotonic'):
            h.observe(0,2,0,PFIM_CONTROL)

    def test_parameters_fail_before_observation(self):
        with self.assertRaises(ValueError):
            ControlEchoGuard(window_seconds=0)
        with self.assertRaises(ValueError):
            ControlEchoGuard(max_identical=0)
        g=ControlEchoGuard()
        with self.assertRaises(ControlStorm):
            g.observe(-1,1,0,PFIM_CONTROL)
        self.assertTrue(g.faulted)


if __name__ == '__main__':
    unittest.main()
