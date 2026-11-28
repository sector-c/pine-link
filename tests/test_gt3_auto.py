"""PH-06 one-shot queued membership: no action without a freshly valid gate."""
import unittest
from unittest.mock import Mock

from hub.gt3_auto import QueuedMembership
from research.gt3.hook_transaction import IDENTITY
from tests import test_gt3_membership as scenarios
from tests.test_gt3_menu import row
from tests.test_gt3_phase import sample


class QueuedTests(unittest.TestCase):
    setUp = scenarios.MembershipTests.setUp
    stage = scenarios.MembershipTests.stage
    tick = scenarios.MembershipTests.tick
    ready = scenarios.MembershipTests.ready
    simulate_native_resize = scenarios.MembershipTests.simulate_native_resize

    def prepare(self):
        self.ready()
        self.staging.queued.clock = lambda: self.now[0]
        self.staging.queued.max_wait = 6.
        self.staging.queued.ack_timeout = 2.

    def arm(self, target=None):
        return self.staging.queue_resize(target or self.names, operator_confirmed=True)

    def install_native_mock(self, *, acknowledged=False):
        self.simulate_native_resize()
        old = self.staging.native_rebind.side_effect
        def native(cohort, nodes, *, operator_confirmed):
            transition = old(cohort, nodes, operator_confirmed=operator_confirmed)
            transition.acknowledged = acknowledged
            cohort._lobby_transition = transition
            def dispose_current():
                for node in cohort.nodes:
                    node.process.terminate(); node.state = 'disposed'
                cohort.state = 'closed'
            cohort.dispose.side_effect = dispose_current
            return transition
        self.staging.native_rebind.side_effect = native

    def test_unarmed_is_inert_and_requires_explicit_confirmation(self):
        self.prepare()
        self.install_native_mock()
        self.assertEqual(self.staging.service_queue().state, 'idle')
        self.staging.native_rebind.assert_not_called()
        with self.assertRaisesRegex(ValueError, 'confirmation'):
            self.staging.queue_resize(self.names)
        self.assertEqual(self.staging.queue_status.state, 'idle')

    def test_queue_waits_for_fresh_native_gate_then_commits_once(self):
        self.prepare(); self.install_native_mock()
        self.staging.menu_provider.return_value = row('ar/connect', info=(IDENTITY,1))
        self.tick()
        self.assertEqual(self.arm().state, 'queued')
        self.assertEqual(self.staging.service_queue().state, 'waiting')
        self.staging.native_rebind.assert_not_called()
        self.tick(page=row(info=(IDENTITY,1)))
        self.assertEqual(self.staging.service_queue().state, 'waiting')
        self.tick()
        self.assertEqual(self.staging.service_queue().state, 'awaiting_ack')
        self.assertEqual(len(self.driver.nodes), 3)
        self.assertEqual(self.staging.native_rebind.call_count, 1)
        self.assertEqual(self.staging.service_queue().state, 'awaiting_ack')
        self.assertEqual(self.staging.native_rebind.call_count, 1)
        self.driver.cohort._lobby_transition.acknowledged = True
        self.assertEqual(self.staging.service_queue().state, 'acknowledged')
        self.assertEqual(self.staging.service_queue().state, 'acknowledged')
        self.assertEqual(self.staging.native_rebind.call_count, 1)

    def test_exposes_no_join_without_stage(self):
        self.staging.queued.clock = lambda: self.now[0]
        with self.assertRaises(ValueError):
            self.arm()  # third node has not been staged
        self.staging.end_cohort()
        with self.assertRaisesRegex(RuntimeError, 'active healthy'):
            self.arm()
        self.assertEqual(self.staging.service_queue().state, 'idle')

    def test_no_retry_after_native_failure(self):
        self.prepare()
        self.staging.native_rebind = Mock(side_effect=RuntimeError('native boundary changed'))
        self.arm()
        self.assertEqual(self.staging.service_queue().state, 'failed')
        self.assertEqual(self.staging.native_rebind.call_count,1)
        self.assertEqual(self.staging.service_queue().state, 'failed')
        self.assertTrue(all(p.poll() is not None for p in self.procs.values()))

    def test_negative_drain_waits_without_native_write(self):
        self.prepare(); self.install_native_mock()
        self.arm()
        self.probe.side_effect = RuntimeError('PFIM still pending')
        status=self.staging.service_queue()
        self.assertEqual(status.state,'waiting')
        self.assertIn('drain',status.reason)
        self.staging.native_rebind.assert_not_called()
        self.probe.side_effect=None
        self.now[0]+=.3
        self.assertEqual(self.staging.service_queue().state, 'awaiting_ack')

    def test_lease_generation_change_invalidates_without_commit(self):
        self.prepare(); self.install_native_mock(); self.arm()
        self.clients[self.c].epoch += 1
        self.assertEqual(self.staging.service_queue().state, 'invalidated')
        self.staging.native_rebind.assert_not_called()
        self.clients[self.c].epoch -= 1
        self.assertEqual(self.staging.service_queue().state, 'invalidated')

    def test_timeout_expires_without_native_write(self):
        self.prepare(); self.install_native_mock(); self.arm()
        self.now[0] += 7.
        self.assertEqual(self.staging.service_queue().state,'expired')
        self.staging.native_rebind.assert_not_called()

    def test_cancel_stops_pending_queue(self):
        self.prepare(); self.install_native_mock(); self.arm()
        self.assertEqual(self.staging.cancel_queue().state,'cancelled')
        self.assertEqual(self.staging.service_queue().state,'cancelled')
        self.staging.native_rebind.assert_not_called()

    def test_post_pfis_cannot_commit_even_when_arcade_returns(self):
        self.prepare(); self.install_native_mock(); self.arm()
        self.tick(status=sample(frames=5,control=2,ready=True,linked=True,seq=5)[0],
                  page=row(info=(IDENTITY,1),seq=5))
        self.tick()
        self.assertEqual(self.staging.service_queue().state, 'invalidated')
        self.staging.native_rebind.assert_not_called()

    def test_staged_node_exit_invalidates(self):
        self.prepare(); self.install_native_mock(); self.arm()
        self.staging.stop(self.c)
        self.assertEqual(self.staging.service_queue().state, 'invalidated')
        self.staging.native_rebind.assert_not_called()

    def test_native_ack_timeout_disposes_owned_cohort(self):
        self.prepare(); self.install_native_mock(acknowledged=False); self.arm()
        self.assertEqual(self.staging.service_queue().state,'awaiting_ack')
        self.now[0]+=3.
        status=self.staging.service_queue()
        self.assertEqual(status.state,'failed')
        self.assertIn('timeout',status.reason)
        self.assertTrue(all(p.poll() is not None for p in self.procs.values()))

    def test_wrong_ack_identity_fails_closed(self):
        self.prepare(); self.install_native_mock(acknowledged=False); self.arm()
        self.assertEqual(self.staging.service_queue().state, 'awaiting_ack')
        self.driver.cohort._lobby_transition = Mock(acknowledged=True)
        self.assertEqual(self.staging.service_queue().state,'failed')

    def test_manual_resize_supersedes_queued_intent(self):
        self.prepare(); self.install_native_mock(); self.arm()
        self.staging.resize(self.names, operator_confirmed=True)
        self.assertEqual(self.staging.service_queue().state, 'invalidated')
        self.assertEqual(self.staging.native_rebind.call_count,1)

    def test_rearmed_request_must_confirm_again(self):
        self.prepare(); self.arm()
        with self.assertRaisesRegex(RuntimeError,'already queued'):
            self.arm()
        self.staging.cancel_queue()
        with self.assertRaisesRegex(ValueError,'confirmation'):
            self.staging.queue_resize(self.names)
        self.assertEqual(self.arm().state,'queued')

    def test_ack_in_progress_cannot_be_cancelled_or_rearmed(self):
        self.prepare(); self.install_native_mock(); self.arm()
        self.assertEqual(self.staging.service_queue().state,'awaiting_ack')
        with self.assertRaisesRegex(RuntimeError,'cannot cancel'):
            self.staging.cancel_queue()
        with self.assertRaisesRegex(RuntimeError,'already queued'):
            self.arm()

    def test_queued_two_three_two_preserves_same_session_and_survivors(self):
        self.prepare(); self.install_native_mock()
        originals = tuple(n.token for n in self.hub.snapshot()[:2])
        sid = self.sid
        self.arm()
        self.assertEqual(self.staging.service_queue().state, 'awaiting_ack')
        self.driver.cohort._lobby_transition.acknowledged = True
        self.assertEqual(self.staging.service_queue().state, 'acknowledged')
        self.assertEqual(self.staging.active[0], sid)
        self.assertEqual(tuple(n.token for n in self.hub.snapshot()[:2]), originals)
        self.staging.menu_provider.return_value = row(info=(IDENTITY,1), watches=(0,1,0,3,7))
        self.tick(); self.tick()
        self.assertEqual(self.arm((self.a, self.b)).state, 'queued')
        self.assertEqual(self.staging.service_queue().state, 'awaiting_ack')
        self.driver.cohort._lobby_transition.acknowledged = True
        self.assertEqual(self.staging.service_queue().state, 'acknowledged')
        self.assertEqual(self.staging.active[0], sid)
        self.assertEqual(tuple(n.token for n in self.hub.snapshot()[:2]), originals)
        self.assertIsNotNone(self.procs[self.c].poll())
        self.assertEqual(self.staging.native_rebind.call_count, 2)

    def test_post_pfis_invalidates_even_without_stable_menu(self):
        self.prepare(); self.install_native_mock(); self.arm()
        self.tick(status=sample(frames=5, control=2, ready=True, linked=True, seq=5)[0],
                  page=row('ar/select_car', info=(IDENTITY,1), seq=5))
        self.assertEqual(self.staging.service_queue().state, 'invalidated')
        self.staging.native_rebind.assert_not_called()

    def test_ack_lease_loss_disposes_native_cohort(self):
        self.prepare(); self.install_native_mock(); self.arm()
        self.assertEqual(self.staging.service_queue().state, 'awaiting_ack')
        self.clients[self.a].epoch += 1
        self.assertEqual(self.staging.service_queue().state, 'failed')
        self.assertTrue(all(p.poll() is not None for p in self.procs.values()))

    def test_configuration_guards(self):
        with self.assertRaises(ValueError): QueuedMembership(self.staging, interval=0)
        with self.assertRaises(ValueError): QueuedMembership(self.staging, max_wait=float('inf'))
        with self.assertRaises(ValueError): QueuedMembership(self.staging, interval=10., max_wait=1.)

if __name__=='__main__':
    unittest.main()
