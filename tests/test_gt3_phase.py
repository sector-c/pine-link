import unittest
from hub.gt3_phase import PhaseTracker


def sample(count=2, generation=0, frames=0, control=0, ready=False, seq=0,
           linked=False, state=0, errors=0):
    peers = [dict(peer=i, pfim_requests=control, pfis_requests=frames,
                  pfis_completions_published=frames,
                  pfis_failure_replies=errors, pfis_future_replies=0,
                  pfis_cancelled_replies=0) for i in range(count)]
    status = dict(stage='active', traffic=dict(topology_generation=generation, peers=peers),
                  native_workers_ready=[ready]*count)
    watches = [dict(session_state=state, driver_pointer=1, sequence=seq,
                    node_count=count if linked else 0,
                    node_mask=(1 << count)-1 if linked else 0) for _ in peers]
    return status, watches


class PhaseTests(unittest.TestCase):
    def setUp(self):
        self.tracker = PhaseTracker()

    def check(self, expected, **kwargs):
        observation = self.tracker.observe(*sample(**kwargs))
        self.assertEqual(observation.phase, expected)
        self.assertTrue(observation.membership_locked)
        return observation

    def test_prelink_never_authorizes(self):
        self.check('pre-link-candidate')
        self.assertEqual(self.check('pre-link-candidate').stable_samples, 2)

    def test_control_is_not_lobby(self):
        self.check('control-only', control=1, ready=True, linked=True)
        self.check('control-only', control=2, ready=True, linked=True)

    def test_zero_state_can_have_frame_exchange(self):
        self.check('frame-history', frames=1, control=1, ready=True, linked=True, seq=1)
        self.check('frame-exchange', frames=2, control=1, ready=True, linked=True, seq=2)
        self.check('frame-history', frames=2, control=1, ready=True, linked=True, seq=0)

    def test_generation_change_does_not_clear_history(self):
        self.check('frame-history', frames=3, seq=3)
        result = self.check('frame-history', generation=1, count=3, control=1, ready=True, linked=True)
        self.assertTrue(result.frame_history)
        self.assertEqual(result.stable_samples, 1)

    def test_counter_regression_invalidates_continuity(self):
        self.check('frame-history', frames=3, seq=3)
        self.check('unknown', frames=1, seq=1)
        self.check('frame-history', frames=2, seq=2)

    def test_missing_and_malformed_evidence(self):
        self.check('frame-history', frames=3, seq=3)
        for status, watches in (({}, []), (None, []), (sample()[0], [])):
            result = self.tracker.observe(status, watches)
            self.assertEqual(result.phase, 'unknown')
            self.assertTrue(result.frame_history and result.membership_locked)

    def test_mismatch_errors_and_unready(self):
        status, watches = sample(control=1, ready=True, linked=True)
        watches[0]['node_mask'] = 1
        self.assertEqual(self.tracker.observe(status, watches).phase, 'unknown')
        self.check('unknown', control=2, linked=True)
        self.check('unknown', frames=1, errors=1, seq=1)

    def test_one_peer_advancing_not_unanimous_exchange(self):
        self.check('frame-history', frames=1, seq=1, ready=True, linked=True)
        status, watches = sample(frames=2, seq=2, ready=True, linked=True)
        status['traffic']['peers'][1]['pfis_requests'] = 1
        self.assertEqual(self.tracker.observe(status, watches).phase, 'frame-history')

    def test_control_history_prevents_false_fresh_candidate(self):
        self.check('control-only', control=1, ready=True, linked=True)
        self.check('unknown', generation=1)

    def test_topology_regression(self):
        self.check('pre-link-candidate', generation=2)
        self.check('unknown', generation=1)


if __name__ == '__main__':
    unittest.main()
