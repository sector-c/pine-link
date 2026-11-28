import unittest
from unittest.mock import Mock
from hub.gt3_monitor import MenuMonitor
from hub.gt3_phase import PhaseTracker
from tests.test_gt3_menu import row
from tests.test_gt3_phase import sample
from research.gt3.hook_transaction import IDENTITY


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.now = 10.
        self.provider = Mock(return_value=row(info=(IDENTITY, 1)))
        self.monitor = MenuMonitor(PhaseTracker(), self.provider, clock=lambda: self.now)
        self.status = sample(control=1, ready=True, linked=True)[0]
        self.clients = ('a', 'b')

    def poll(self):
        return self.monitor.poll(self.clients, self.status)

    def test_interval_expiration_and_lock(self):
        x = self.poll()
        self.assertTrue(x.observation.menu.all_arcade and x.membership_locked)
        self.now += .1
        self.assertEqual(self.poll(), x)
        self.assertEqual(self.provider.call_count, 2)
        self.now += 1
        self.assertIsNone(self.monitor.snapshot(self.status).observation)
        self.assertTrue(self.poll().observation.menu.all_arcade)

    def test_failed_sample_replaces_previous(self):
        self.poll(); self.now += .3
        self.provider.side_effect = OSError('lost')
        self.assertIsNone(self.poll().observation)
        self.assertIn('sampling failed', self.monitor.snapshot(self.status).reason)
        self.provider.side_effect = None; self.now += .3
        self.assertTrue(self.poll().observation.menu.all_arcade)

    def test_generation_change_invalidates_even_before_interval(self):
        self.poll()
        self.status['traffic']['topology_generation'] += 1
        self.assertIsNone(self.monitor.snapshot(self.status).observation)
        self.provider.return_value = row('ar/connect')
        self.assertEqual(self.poll().observation.menu.phase, 'role-settings')

    def test_inconsistent_and_invalid_host(self):
        self.poll(); self.now += .3
        self.provider.return_value = row(consistent=False)
        self.assertIsNone(self.poll().observation)
        self.status['stage'] = 'faulted'
        self.assertIsNone(self.poll().observation)

    def test_slow_sample_not_current(self):
        def slow(_):
            self.now += .6
            return row()
        self.provider.side_effect = slow
        self.assertIsNone(self.poll().observation)
        self.assertIn('freshness budget', self.monitor.snapshot(self.status).reason)

    def test_running_arcade_samples_cannot_qualify_paused_boundary(self):
        self.provider.return_value = row(info=(IDENTITY, 0))
        self.poll()
        self.now += .3
        self.assertEqual(self.poll().stable_samples, 0)
        self.provider.return_value = row(info=(IDENTITY, 1))
        self.now += .3
        self.assertEqual(self.poll().stable_samples, 1)
        self.now += .3
        self.assertEqual(self.poll().stable_samples, 2)

    def test_stability_resets_when_samples_were_missing(self):
        self.poll()
        self.now += .3
        self.assertEqual(self.poll().stable_samples, 2)
        self.now += 1.5
        self.assertEqual(self.poll().stable_samples, 1)

    def test_paused_native_link_arming_is_not_arcade(self):
        self.provider.return_value = row(info=(IDENTITY, 1), decided=1)
        self.poll()
        self.assertEqual(self.monitor.snapshot(self.status).stable_samples, 0)
        self.now += .3
        snap = self.poll()
        self.assertEqual(snap.observation.menu.phase, 'transition')
        self.assertEqual(snap.stable_link_arming, 2)
        self.assertTrue(snap.membership_locked)

    def test_invalid_link_arming_clears_stability(self):
        self.provider.return_value = row(info=(IDENTITY, 1), decided=1)
        self.poll(); self.now += .3; self.poll()
        self.provider.return_value = row(info=(IDENTITY, 1), decided=1, exited=1)
        self.now += .3
        self.assertEqual(self.poll().stable_link_arming, 0)
        self.provider.return_value = row(info=(IDENTITY, 1), decided=1)
        self.now += .3
        self.assertEqual(self.poll().stable_link_arming, 1)
        self.provider.return_value = row(info=(IDENTITY, 1), decided=1, consistent=False)
        self.now += .3
        self.assertEqual(self.poll().stable_link_arming, 0)

    def test_post_frame_link_arming_not_stable(self):
        self.status = sample(frames=2, control=2, ready=True, linked=True, seq=2)[0]
        self.provider.return_value = row(info=(IDENTITY, 1), decided=1, seq=2)
        self.poll(); self.now += .3
        self.assertEqual(self.poll().stable_link_arming, 0)

    def test_frame_history_survives_menu_return(self):
        self.status = sample(frames=5, control=1, ready=True, linked=True, seq=5)[0]
        self.provider.return_value = row('', layout=0, seq=5)
        self.assertTrue(self.poll().observation.transport.frame_history)
        self.now += .3; self.provider.return_value = row(seq=5)
        x = self.poll()
        self.assertTrue(x.observation.menu.all_arcade and x.observation.transport.frame_history)
        self.assertTrue(x.membership_locked)

    def test_race_return_diagnostics_never_unlock(self):
        self.status = sample(frames=5, control=1, ready=True, linked=True, seq=5)[0]
        self.provider.return_value = row('', layout=0, seq=5)
        self.assertEqual(self.poll().race.state, 'frame-history-unresolved')
        self.now += .3
        self.provider.return_value = row('ar/select_course', seq=5)
        self.assertEqual(self.poll().race.state, 'menu-return-candidate')
        self.assertEqual(self.poll().race.return_samples, 1)
        self.now += .3
        result = self.poll()
        self.assertEqual(result.race.state, 'menu-return-unverified')
        self.assertFalse(result.race.completed)
        self.assertTrue(result.membership_locked)
        self.now += 1.5
        self.assertIsNone(self.monitor.snapshot(self.status).race)
        self.assertEqual(self.poll().race.return_samples, 1)
