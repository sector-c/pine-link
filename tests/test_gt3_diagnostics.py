import unittest
from dataclasses import replace
from unittest.mock import Mock

from hub.gt3_diagnostics import ResultMonitor, sample_peer_results
from hub.gt3_monitor import MenuMonitor
from hub.gt3_phase import PhaseTracker, PhaseObservation, NativePhaseObservation
from hub.gt3_menu import MenuEvidence, IDENTITY
from research.gt3.result_observe import ResultCandidate, SpectatorObservation
from tests.test_gt3_menu import row
from tests.test_gt3_phase import sample


class LinkEntryTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.
        self.provider = Mock(return_value=row(info=(IDENTITY, 0), decided=1))
        self.monitor = MenuMonitor(PhaseTracker(), self.provider, clock=lambda: self.now)
        self.status = sample(control=2, ready=True, linked=True)[0]
        for p in self.status['traffic']['peers']:
            p['pfim_completions_published'] = 2

    def advance(self, n):
        for _ in range(n):
            snap = self.monitor.poll(('a','b'), self.status)
            self.now += .3
        return snap

    def test_quiet_retry_advisory_and_progress(self):
        self.assertIsNone(self.advance(10).link_advisory)
        self.assertIn('verify Arcade screen', self.advance(2).link_advisory)
        self.assertTrue(self.monitor.snapshot(self.status).membership_locked)
        self.provider.return_value = row('ar/connect', info=(IDENTITY,0))
        self.assertIsNone(self.advance(1).link_advisory)

    def test_gaps_pending_traffic_paused_and_history_clear_advisory(self):
        self.advance(12)
        self.now += 2.
        self.assertIsNone(self.advance(1).link_advisory)
        self.status['traffic']['peers'][0]['pfim_requests'] += 1
        self.assertIsNone(self.advance(12).link_advisory)
        self.status['traffic']['peers'][0]['pfim_completions_published'] += 1
        self.provider.return_value = row(info=(IDENTITY,1),decided=1)
        self.assertIsNone(self.advance(12).link_advisory)
        self.provider.return_value = row(info=(IDENTITY,0),decided=1,seq=1)
        self.status['traffic']['peers'][0]['pfis_requests'] = 1
        self.assertIsNone(self.advance(12).link_advisory)


class ResultProgressTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.
        self.base = ResultCandidate(0x600000,0x700000,False,False,False,False,
                                    False,20.,20.,0.,7.24)
        self.provider = Mock(return_value=self.base)
        self.monitor = ResultMonitor(self.provider, lambda: self.now)

    def poll(self, phase='frame-exchange', menu='no-active-page', generation=2, seq=10):
        obs = NativePhaseObservation(PhaseObservation(phase,'',generation,True,1),
                                     MenuEvidence(menu,(menu,menu)))
        x = self.monitor.poll(('a','b'),obs,(row(seq=seq),row(seq=seq)))
        self.now += .6
        return x

    def test_first_goal_board_and_end_are_candidates_only(self):
        self.assertIsNone(self.poll('frame-history'))
        self.assertEqual(self.poll().state,'race-object-candidate')
        self.provider.return_value = replace(self.base,first_goal=True)
        self.assertEqual(self.poll().state,'first-goal-candidate')
        self.provider.return_value = replace(self.base,first_goal=True,result_started=True,
                                             board_running=True)
        self.assertEqual(self.poll().state,'board-running-candidate')
        self.provider.return_value = replace(self.provider.return_value,board_animation_done=True)
        self.assertEqual(self.poll('frame-history').state,'board-ready-candidate')
        self.provider.return_value = replace(self.provider.return_value,end_timer=-.1,wait_timer=-.1)
        x = self.poll('frame-history')
        self.assertEqual(x.state,'end-timer-candidate')
        self.assertFalse(x.completed)
        self.assertTrue(x.membership_locked)
        self.assertIsNone(self.poll('frame-history','course-selection'))
        self.assertIsNone(self.poll('frame-history'))

    def test_quiet_continuation_rejects_pointer_generation_and_sequence_change(self):
        self.poll()
        self.provider.return_value = replace(self.base,race=0x800000)
        self.assertIsNone(self.poll('frame-history'))
        self.poll()
        self.assertIsNone(self.poll('frame-history',generation=3))
        self.poll(seq=20)
        self.assertIsNone(self.poll('frame-history',seq=19))
        self.poll()
        self.now += 2
        self.assertIsNone(self.monitor.snapshot())
        self.assertIsNone(self.poll('frame-history'))

    def test_provider_failure_and_mixed_peer_states(self):
        self.provider.side_effect = (self.base, replace(self.base,first_goal=True))
        self.assertEqual(self.poll().state,'mixed-candidates')
        self.provider.side_effect = OSError('lost')
        self.assertIsNone(self.poll('frame-history'))
        self.assertIsNone(self.monitor.snapshot())

    def test_peer_rejection_retains_valid_driver_without_authorizing(self):
        self.provider.side_effect = (ValueError('invalid result timer board_time: raw=0xdeadbeef'), self.base)
        rows = sample_peer_results(('a','b'), self.provider)
        self.assertEqual(rows[0].peer, 0)
        self.assertIn('board_time', rows[0].rejection)
        self.assertEqual(rows[1].candidate, self.base)
        self.provider.side_effect = (self.base, ValueError('unqualified non-driver result view: 1'))
        self.assertIsNone(self.poll())
        self.assertEqual(self.monitor.rejection_snapshot(), ((1, 'unqualified non-driver result view: 1'),))
        self.assertIsNone(self.monitor.snapshot())
        self.now += 2
        self.assertEqual(self.monitor.rejection_snapshot(), ())
        self.assertIsNone(self.poll('frame-history'))

    def test_mixed_driver_spectator_progress_and_continuity(self):
        spectator = SpectatorObservation(0x600000, 0x700000, 0, 1)
        self.provider.side_effect = (self.base, spectator)
        x = self.poll()
        self.assertEqual(x.state, 'race-object-candidate')
        self.assertEqual(x.peers, ('race-object-candidate', 'spectator-no-result'))
        self.assertEqual(self.monitor.rejection_snapshot(), ())
        self.provider.side_effect = (replace(self.base, first_goal=True), spectator)
        x = self.poll('frame-history')
        self.assertEqual(x.state, 'first-goal-candidate')
        self.assertFalse(x.completed)
        self.assertTrue(x.membership_locked)
        self.provider.side_effect = (self.base, self.base)
        self.assertIsNone(self.poll('frame-history'))
        self.provider.side_effect = (spectator, spectator)
        self.assertIsNone(self.poll())

    def test_monitor_integrates_optional_result_provider(self):
        provider = Mock(return_value=row('',layout=0,seq=10))
        m = MenuMonitor(PhaseTracker(),provider,clock=lambda:self.now,
                        result_provider=self.provider)
        status = sample(control=2,frames=10,ready=True,linked=True,seq=10)[0]
        self.assertIsNone(m.poll(('a','b'),status).result_progress)
        self.now += .3
        for p in status['traffic']['peers']:
            p['pfis_requests'] += 1
        self.assertEqual(m.poll(('a','b'),status).result_progress.state,'race-object-candidate')
        self.now += .3
        provider.return_value = row('ar/select_course',seq=10)
        self.assertIsNone(m.poll(('a','b'),status).result_progress)
