"""Read-only GT3 race, results and same-cohort return observations."""
import unittest

from hub.gt3_race_lifecycle import RaceCycleTracker, LinkedResultEvidence
from hub.gt3_monitor import MenuSnapshot
from hub.gt3_phase import PhaseTracker, observe_native
from research.gt3.hook_transaction import IDENTITY
from tests.test_gt3_menu import row
from tests.test_gt3_phase import sample


class RaceLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.race = RaceCycleTracker()
        self.phase = PhaseTracker()
        self.time = 0.

    def inspect(self, names=('',''), *, frames=0, control=1, ready=True,
                linked=True, seq=None, generation=0, results=None, errors=0):
        host, _ = sample(count=len(names), generation=generation, frames=frames,
                         control=control, ready=ready, linked=linked,
                         seq=seq if seq is not None else frames, errors=errors)
        rows = [row(name, info=(IDENTITY,0), seq=seq if seq is not None else frames,
                    layout=0 if not name else 1) for name in names]
        observation = observe_native(self.phase, host, rows)
        self.time += .25
        return self.race.update(MenuSnapshot(observation, self.time, 'sampled'),host,
                                result_rows=results)

    def test_no_frame_event_is_not_a_race(self):
        obs = self.inspect(('ar/top','ar/top'))
        self.assertEqual(obs.state,'pre-frame')
        self.assertFalse(obs.same_cohort_return or obs.result_candidate)
        self.assertTrue(obs.membership_locked)

    def test_frame_history_not_proof_of_racing_or_finish(self):
        self.inspect(frames=1)
        obs = self.inspect(frames=2)
        self.assertEqual(obs.state, 'frame-exchange')
        self.assertFalse(obs.completed_verified)
        self.assertFalse(obs.same_cohort_return)

    def test_postrace_course_return_cannot_prove_completion(self):
        self.inspect(frames=1)
        self.inspect(frames=2)
        obs = self.inspect(('ar/wait_other','ar/select_course'), frames=2)
        self.assertEqual(obs.state,'post-frame-menu-return')
        self.assertFalse(obs.same_cohort_return)
        obs = self.inspect(('ar/wait_other','ar/select_course'), frames=2)
        self.assertTrue(obs.same_cohort_return)
        self.assertFalse(obs.result_candidate or obs.completed_verified)
        self.assertTrue(obs.membership_locked)

    def test_return_to_arcade_with_old_sequence_is_only_candidate(self):
        self.inspect(frames=3, seq=2042)
        self.inspect(('ar/top','ar/top'), frames=3, seq=2042)
        obs = self.inspect(('ar/top','ar/top'), frames=3, seq=2042)
        self.assertTrue(obs.same_cohort_return)
        self.assertEqual(obs.state,'post-frame-menu-return')
        self.assertFalse(obs.completed_verified)

    def test_unstable_role_page_or_continued_pfiss_clears_return(self):
        self.inspect(frames=2)
        self.inspect(('ar/top','ar/top'), frames=2)
        self.inspect(('ar/top','ar/top'), frames=2)
        self.assertTrue(self.race.status.same_cohort_return)
        self.inspect(('ar/connect','ar/top'), frames=2)
        self.assertFalse(self.race.status.same_cohort_return)
        self.inspect(('ar/top','ar/top'), frames=3)
        self.assertEqual(self.race.status.return_samples,1)

    def test_cached_menu_sample_cannot_create_reentry_or_hide_new_frames(self):
        self.inspect(frames=2)
        status, _ = sample(frames=2, ready=True, linked=True, control=1, seq=2)
        rows = [row('ar/top', info=(IDENTITY,0), seq=2)]*2
        obs = observe_native(self.phase, status, rows)
        snapshot = MenuSnapshot(obs, self.time+.25, 'sampled')
        first = self.race.update(snapshot,status)
        second = self.race.update(snapshot,status)
        self.assertFalse(first.same_cohort_return or second.same_cohort_return)
        self.assertEqual(second.return_samples,1)
        status2, _ = sample(frames=3, ready=True, linked=True, control=1, seq=3)
        newer = self.race.update(snapshot,status2)
        self.assertFalse(newer.same_cohort_return)
        self.assertEqual(newer.return_samples,0)

    def test_topology_change_must_not_clear_frame_history(self):
        self.inspect(frames=5)
        obs = self.inspect(('ar/top','ar/top','ar/top'), frames=0, generation=1)
        self.assertEqual(obs.state,'unknown')
        self.assertTrue(obs.frame_history)
        self.assertFalse(obs.same_cohort_return)

    def test_topology_change_after_frames_never_requalifies_old_cohort(self):
        self.inspect(frames=5)
        for _ in range(4):
            obs = self.inspect(('ar/top','ar/top','ar/top'), frames=0, generation=1)
            self.assertFalse(obs.same_cohort_return or obs.completed_verified)
            self.assertTrue(obs.frame_history and obs.membership_locked)

    def test_initial_topology_change_before_frames_can_observe_race(self):
        self.inspect(('ar/top','ar/top'), frames=0)
        self.inspect(frames=0, generation=1)
        self.inspect(frames=2, generation=1)
        self.inspect(('ar/top','ar/top'), frames=2, generation=1)
        obs = self.inspect(('ar/top','ar/top'), frames=2, generation=1)
        self.assertTrue(obs.same_cohort_return)
        self.assertFalse(obs.completed_verified)

    def test_frame_counter_regression_does_not_requalify_return(self):
        self.inspect(frames=5)
        for _ in range(4):
            obs = self.inspect(('ar/top','ar/top'), frames=2)
            self.assertFalse(obs.same_cohort_return)
            self.assertTrue(obs.frame_history)

    def test_invalid_sample_cannot_reuse_cached_menu(self):
        self.inspect(frames=2)
        self.inspect(('ar/top','ar/top'), frames=2)
        host, _ = sample(frames=2, ready=True, linked=True, control=1, seq=2)
        rows = [row('ar/top', info=(IDENTITY,0), seq=2)]*2
        obs = observe_native(self.phase, host, rows)
        cached = MenuSnapshot(obs, self.time, 'sampled')
        self.race.invalidate('sample expired')
        for _ in range(3):
            self.assertFalse(self.race.update(cached,host).same_cohort_return)
        self.assertFalse(self.inspect(('ar/top','ar/top'), frames=2).same_cohort_return)
        self.assertTrue(self.inspect(('ar/top','ar/top'), frames=2).same_cohort_return)

    def test_old_result_candidate_cleared_on_new_frame_cycle(self):
        self.inspect(frames=1)
        evidence = LinkedResultEvidence(IDENTITY,True,'ResultLinkBattle',0x1000,True,True,True)
        self.inspect(frames=2, results=(evidence,evidence))
        self.inspect(('ar/top','ar/top'), frames=2)
        self.assertTrue(self.inspect(('ar/top','ar/top'), frames=2).result_candidate)
        self.assertFalse(self.inspect(frames=3).result_candidate)
        self.inspect(('ar/top','ar/top'), frames=3)
        obs = self.inspect(('ar/top','ar/top'), frames=3)
        self.assertEqual(obs.state,'post-frame-menu-return')
        self.assertTrue(obs.same_cohort_return)
        self.assertFalse(obs.result_candidate or obs.completed_verified)

    def test_nonfinite_timestamp_rejected(self):
        self.inspect(frames=2)
        host, _ = sample(frames=2, ready=True, linked=True, control=1, seq=2)
        rows = [row('ar/top', info=(IDENTITY,0), seq=2)]*2
        obs = observe_native(self.phase,host,rows)
        for stamp in (float('nan'), float('inf'), -float('inf')):
            result = self.race.update(MenuSnapshot(obs,stamp,'sampled'),host)
            self.assertEqual(result.state,'unknown')
            self.assertFalse(result.same_cohort_return)

    def test_counter_reset_during_missing_menu_permanently_blocks_return(self):
        self.inspect(frames=5)
        host, _ = sample(frames=2, ready=True, linked=True, control=1, seq=2)
        self.race.update(MenuSnapshot(None, None, 'sampling failed'), host)
        for _ in range(4):
            self.assertFalse(self.inspect(('ar/top','ar/top'), frames=6).same_cohort_return)

    def test_unobserved_menu_cannot_hide_topology_change_and_restore(self):
        self.inspect(frames=5)
        host, _ = sample(frames=5, generation=1, ready=True, linked=True, control=1, seq=5)
        self.race.update(MenuSnapshot(None, None, 'sampling failed'), host)
        for _ in range(4):
            self.assertFalse(self.inspect(('ar/top','ar/top'), frames=5).same_cohort_return)

    def test_pending_completion_prevents_stable_return(self):
        self.inspect(frames=5)
        host, _ = sample(frames=5, ready=True, linked=True, control=1, seq=5)
        host['traffic']['peers'][1]['pfis_completions_published'] = 4
        # Start with the outstanding completion already present at first sight.
        race = RaceCycleTracker()
        rows = [row('ar/top', info=(IDENTITY,0), seq=5)]*2
        obs = observe_native(self.phase, host, rows)
        for stamp in (1., 2., 3.):
            self.assertFalse(race.update(MenuSnapshot(obs,stamp,'sampled'),host).same_cohort_return)
        host['traffic']['peers'][1]['pfis_completions_published'] = 5
        for stamp, expected in ((3.,False),(4.,False),(5.,True)):
            self.assertEqual(race.update(MenuSnapshot(obs,stamp,'sampled'),host).same_cohort_return,expected)
        self.assertFalse(race.status.completed_verified)

    def test_initial_missing_menu_latches_frame_history(self):
        host, _ = sample(frames=4, ready=True, linked=True, control=1, seq=4)
        obs = self.race.update(MenuSnapshot(None,None,'sampling failed'),host)
        self.assertTrue(obs.frame_history)
        self.assertFalse(obs.same_cohort_return)
        for _ in range(4):
            self.assertFalse(self.inspect(('ar/top','ar/top'), frames=0, generation=1).same_cohort_return)

    def test_corrupt_peers_or_frame_failure_clears_return(self):
        self.inspect(frames=2)
        self.inspect(('ar/top','ar/top'), frames=2)
        failed = self.inspect(('ar/top','ar/top'), frames=2, errors=1)
        self.assertEqual(failed.state,'unknown')
        self.assertFalse(failed.same_cohort_return)
        self.assertTrue(failed.frame_history)

    def test_result_probe_not_claimed_without_independent_evidence(self):
        self.inspect(frames=2)
        self.inspect(('ar/top','ar/top'), frames=2)
        result = self.inspect(('ar/top','ar/top'), frames=2)
        self.assertFalse(result.result_candidate)

    def test_synthetic_result_board_signals_are_diagnostic_only(self):
        self.inspect(frames=1)
        evidence = LinkedResultEvidence(IDENTITY,True,'ResultLinkBattle',0x1000,True,True,True)
        obs = self.inspect(frames=2,results=(evidence,evidence))
        self.assertTrue(obs.result_candidate)
        self.assertFalse(obs.completed_verified)
        self.assertEqual(obs.state,'result-end-candidate')
        self.inspect(('ar/top','ar/top'),frames=2)
        obs = self.inspect(('ar/top','ar/top'),frames=2)
        self.assertEqual(obs.state,'post-result-menu-candidate')
        self.assertTrue(obs.same_cohort_return)

    def test_missing_peer_or_bad_revision_not_result(self):
        self.inspect(frames=1)
        bad = LinkedResultEvidence(('bad','bad','1.0'),True,'ResultLinkBattle',1,True,True,True)
        obs = self.inspect(frames=2, results=(bad,bad))
        self.assertFalse(obs.result_candidate)
        good = LinkedResultEvidence(IDENTITY,True,'ResultLinkBattle',1,True,True,True)
        obs = self.inspect(frames=3, results=(good,))
        self.assertFalse(obs.result_candidate)

    def test_not_all_completed_board_signals(self):
        self.inspect(frames=1)
        incomplete = LinkedResultEvidence(IDENTITY,True,'ResultLinkBattle',1,True,False,False)
        obs = self.inspect(frames=2,results=(incomplete,incomplete))
        self.assertFalse(obs.result_candidate)


if __name__ == '__main__':
    unittest.main()
