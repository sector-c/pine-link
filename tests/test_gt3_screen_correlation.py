"""Regression cases reduced from recorded GT3 screen-correlated telemetry.

See docs/persistent-hub-ph06.md for provenance and alignment limitations.
No screen labels are fed into the production tracker or used to authorize joins.
"""
import unittest

from hub.gt3_phase import PhaseTracker

# (topology generation, PFIM requests, PFIS requests, native sequences)
# All selected checkpoints have initialized drivers, session_state zero,
# ready workers, a matching count/mask, and no PFIS error replies.
ARCADE_2 = (2, (2, 2), (0, 0), (0, 0))  # PH05 lines 66-69
ARCADE_3 = (4, (2, 2, 2), (0, 0, 0), (0, 0, 0))  # PH05 lines 167-174
SETTINGS_BEFORE = (5, (3341, 3338), (0, 0), (0, 0))  # PH05 lines 308-309
SETTINGS = (5, (3407, 3404), (0, 0), (0, 0))  # PH05 lines 310-311
DRIVING_BEFORE = (2, (1229, 671), (932, 931), (932, 931))  # Race lines 220-221
DRIVING = (2, (1229, 671), (978, 977), (978, 977))  # Race lines 222-223
GRID_BEFORE = (3, (3082, 3021), (1843, 1844), (99, 100))  # Race lines 420-421
GRID = (3, (3082, 3021), (1874, 1873), (131, 130))  # Race lines 422-423


def observation(row):
    generation, control, frames, seq = row
    count = len(control)
    peers = [dict(peer=i, pfim_requests=c, pfis_requests=f,
                  pfis_failure_replies=0, pfis_future_replies=0,
                  pfis_cancelled_replies=0)
             for i, (c, f) in enumerate(zip(control, frames))]
    status = dict(stage='active', native_workers_ready=[True]*count,
                  traffic=dict(topology_generation=generation, peers=peers))
    # The nonzero driver pointer is normalized to 1; its address is irrelevant.
    watches = [dict(session_state=0, driver_pointer=1, sequence=n,
                    node_count=count, node_mask=(1 << count)-1) for n in seq]
    return status, watches


class ScreenCorrelationTests(unittest.TestCase):
    def test_arcade_and_role_settings_share_native_watches(self):
        self.assertEqual(observation(ARCADE_2)[1], observation(SETTINGS)[1])
        tracker = PhaseTracker()
        for row in (ARCADE_2, ARCADE_3, SETTINGS_BEFORE, SETTINGS):
            result = tracker.observe(*observation(row))
            self.assertEqual(result.phase, 'control-only')
            self.assertTrue(result.membership_locked)

    def test_frame_exchange_does_not_distinguish_grid_from_driving(self):
        tracker = PhaseTracker()
        for before, current in ((DRIVING_BEFORE, DRIVING), (GRID_BEFORE, GRID)):
            tracker.observe(*observation(before))
            result = tracker.observe(*observation(current))
            self.assertEqual(result.phase, 'frame-exchange')
            self.assertTrue(result.membership_locked)

    def test_native_sequence_reset_does_not_restore_fresh_status(self):
        tracker = PhaseTracker()
        tracker.observe(*observation(DRIVING))
        # The same live retry subsequently resets its native sequence for
        # the second grid. Frame history must survive this generation change.
        result = tracker.observe(*observation(GRID_BEFORE))
        self.assertTrue(result.frame_history)
        self.assertTrue(result.membership_locked)
        self.assertEqual(result.phase, 'frame-history')


if __name__ == '__main__':
    unittest.main()
