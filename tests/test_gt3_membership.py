"""PH-06 explicit, read-only membership admission policy in a mocked hub."""
import unittest
from unittest.mock import Mock, patch

from hub.gt3_membership import MembershipPolicy
import tests.test_hub_gt3_staging as staging_tests
from tests.test_gt3_menu import row
from tests.test_gt3_phase import sample
from research.gt3.hook_transaction import IDENTITY


class MembershipTests(unittest.TestCase):
    stage = staging_tests.StagingTests.stage
    def setUp(self):
        staging_tests.StagingTests.setUp(self)
        self.now = [0.]
        self.staging.menu_provider = Mock(return_value=row(info=(IDENTITY, 1)))
        self.staging.menu_clock = lambda: self.now[0]
        self.a, self.b, self.c = self.names
        self.stage(self.a, self.b)
        self.sid = self.staging.connect((self.a, self.b))
        self.hub.tick()
        self.driver = self.staging.active[1]
        self.driver.cohort.poll.return_value = sample(control=2, ready=True, linked=True)[0]
        self.probe = Mock(return_value=object())
        self.staging.membership_policy = MembershipPolicy(self.staging, native_preflight=self.probe)
        self.hub.tick()

    def tick(self, status=None, page=None):
        if status is not None:
            self.driver.cohort.poll.return_value = status
        if page is not None:
            self.staging.menu_provider.return_value = page
        self.now[0] += .3
        self.hub.tick()

    def decision(self, target=None, confirmed=True):
        return self.staging.check_membership(target or (self.a,self.b,self.c),
                                             operator_confirmed=confirmed)

    def ready(self):
        self.staging.stage(self.c)
        self.hub.tick()
        self.tick()

    def test_authorized_control_only_three_node_candidate(self):
        self.ready()
        d = self.decision()
        self.assertTrue(d.eligible, d.reason)
        self.assertEqual(d.session, self.sid)
        self.assertEqual(d.desired, self.names)
        self.assertEqual(len(d.tokens), 3)
        self.assertTrue(d.membership_locked)
        self.probe.assert_called_once_with(self.driver.cohort)
        self.assertEqual(tuple(s.session for s in self.hub.snapshot())[:2], (self.sid,self.sid))
        self.assertEqual(self.staging.stages[self.c][1].state, 'staged')
        self.assertFalse(any(p.poll() is not None for p in self.procs.values()))

    def test_operator_and_arcade_stability_required(self):
        self.ready()
        self.assertIn('operator', self.decision(confirmed=False).reason)
        self.tick(page=row('ar/connect',info=(IDENTITY,1)))
        self.assertIn('Arcade', self.decision().reason)
        self.tick(page=row(info=(IDENTITY,1)))
        self.assertIn('repeated', self.decision().reason)
        self.tick()
        self.assertTrue(self.decision().eligible)

    def test_expiration_and_failure_clear_authorization(self):
        self.ready()
        self.assertTrue(self.decision().eligible)
        self.now[0] += 2
        self.assertIn('fresh', self.decision().reason)
        self.tick(page=row(info=(IDENTITY,1),consistent=False))
        self.assertFalse(self.decision().eligible)
        self.tick(page=row(info=(IDENTITY,1)))
        self.assertFalse(self.decision().eligible)
        self.tick()
        self.assertTrue(self.decision().eligible)

    def test_native_link_arming_requires_pause_repeat_and_real_drain(self):
        self.ready()
        self.tick(page=row(info=(IDENTITY, 1), decided=1))
        self.assertFalse(self.decision().eligible)
        self.tick()
        self.assertTrue(self.decision().eligible)
        self.probe.side_effect = RuntimeError('PFIM unretired')
        self.assertIn('drain', self.decision().reason)

    def test_ambiguous_transition_does_not_authorize(self):
        self.ready()
        self.tick(page=row(info=(IDENTITY, 1), decided=1, exited=1))
        self.tick()
        self.assertFalse(self.decision().eligible)

    def test_postrace_arcade_still_denied(self):
        self.ready()
        race = sample(frames=5,control=2,ready=True,linked=True,seq=5)[0]
        self.tick(status=race, page=row(info=(IDENTITY,1), seq=5))
        self.tick()
        self.assertIn('post-PFIS', self.decision().reason)
        self.assertFalse(self.decision().eligible)

    def test_postframe_audit_reports_drain_but_never_authorizes(self):
        from research.gt3.resident_transition import Boundary, NodeObservation
        self.ready()
        race = sample(frames=5,control=2,ready=True,linked=True,seq=5)[0]
        self.tick(status=race, page=row(info=(IDENTITY,1), seq=5))
        self.tick()
        n = NodeObservation((0,1,5,2,3), (0,)*7, (0,)*7, (0,)*4, (0,)*7)
        generation = self.staging.menu_snapshot(self.sid).observation.transport.generation
        boundary = Boundary((n,n),generation,True,True,False,('native-used adapter reattachment unqualified',))
        with patch('research.gt3.resident_transition.observe_boundary', return_value=boundary) as read:
            result = self.staging.post_frame_audit(self.sid)
            self.assertTrue(result.host_idle and result.guest_drained and result.membership_locked)
            self.assertEqual(result.native_sequences,(5,5))
            self.assertEqual(result.lane_states,((0,0,0),(0,0,0)))
            read.assert_called_once_with(self.driver.cohort)
            self.assertFalse(self.decision().eligible)
            self.probe.assert_not_called()
            with self.assertRaises(ValueError): self.staging.post_frame_audit(self.sid+1)
            self.now[0] += 2
            with self.assertRaises(ValueError): self.staging.post_frame_audit(self.sid)

    def test_postframe_audit_rejects_generation_change_and_reset(self):
        from research.gt3.resident_transition import Boundary, NodeObservation
        self.ready()
        race = sample(frames=5,control=2,ready=True,linked=True,seq=5)[0]
        self.tick(status=race, page=row(info=(IDENTITY,1), seq=5))
        self.tick()
        n = NodeObservation((0,1,5,2,3), (0,)*7, (0,)*7, (0,)*4, (0,)*7)
        generation = self.staging.menu_snapshot(self.sid).observation.transport.generation
        with patch('research.gt3.resident_transition.observe_boundary', return_value=Boundary((n,n),generation+1,True,True,False,())):
            with self.assertRaisesRegex(ValueError,'generation'):
                self.staging.post_frame_audit(self.sid)
        self.hub.request_protocol_reset()
        with self.assertRaisesRegex(ValueError,'reset'):
            self.staging.post_frame_audit(self.sid)

    def test_unconfirmed_native_drain_denied(self):
        self.ready()
        self.probe.side_effect = RuntimeError('native PFIM not retired')
        self.assertIn('drain', self.decision().reason)
        self.probe.side_effect = None
        self.probe.return_value = None
        self.assertIn('drain', self.decision().reason)
        self.probe.return_value = object()
        self.assertTrue(self.decision().eligible)

    def test_uncertain_acknowledgement_denied(self):
        self.ready()
        self.driver.cohort._lobby_transition = Mock(acknowledged=False)
        self.assertIn('acknowledgement', self.decision().reason)
        self.driver.cohort._lobby_transition.acknowledged=True
        self.assertTrue(self.decision().eligible)

    def test_stale_transport_and_reset_denied(self):
        self.ready()
        self.clients[self.c].epoch += 1
        self.assertIn('lease', self.decision().reason)
        self.clients[self.c].epoch -= 1
        self.hub.request_protocol_reset()
        self.assertIn('reset', self.decision().reason)

    def test_wrong_pause_and_role_denied(self):
        self.ready()
        self.clients[self.a].metadata=(IDENTITY,0)
        self.assertIn('pause', self.decision().reason)
        self.clients[self.a].metadata=(IDENTITY,1)
        self.assertTrue(self.decision().eligible)

    def test_missing_staged_target_and_invalid_group(self):
        self.tick()
        self.assertIn('staged', self.decision().reason)
        self.ready()
        self.assertIn('changed', self.decision((self.a,self.b)).reason)
        self.assertIn('distinct', self.decision((self.a,self.a)).reason)

    def test_post_frame_preview_never_grants_membership_or_consumes_staged_lease(self):
        self.ready()
        race = sample(frames=5,control=2,generation=3,ready=True,linked=True,seq=5)[0]
        self.tick(status=race, page=row(info=(IDENTITY,1), seq=5))
        self.tick()
        self.assertFalse(self.decision().eligible)
        original_sessions = dict(self.hub._sessions)
        original_stages = dict(self.staging.stages)
        result = Mock(source_generation=3, membership_locked=True)
        with patch.object(self.staging,'post_frame_audit',return_value=Mock(host_idle=True,generation=3)), \
                patch('research.gt3.post_frame_transition.prepare_post_frame_plan',return_value=result) as prepare:
            self.assertIs(self.staging.post_frame_preview(self.names),result)
            prepare.assert_called_once_with(self.driver.cohort,[*self.driver.nodes,self.staging.stages[self.c][1].node])
            self.assertEqual(self.hub._sessions,original_sessions)
            self.assertEqual(self.staging.stages,original_stages)
            self.assertFalse(self.decision().eligible)
            prepare.reset_mock()
            self.clients[self.c].epoch += 1
            with self.assertRaisesRegex(ValueError,'lease'):
                self.staging.post_frame_preview(self.names)
            prepare.assert_not_called()

    def simulate_native_resize(self):
        def rebind(cohort, target, *, operator_confirmed):
            self.assertTrue(operator_confirmed)
            old = tuple(self.driver.nodes)
            for node in old:
                if node not in target:
                    node.dispose()
            for node in target:
                node.state = 'bound'
            cohort.nodes = tuple(target)
            gen = len(target)
            state = sample(count=gen, generation=gen, control=2, ready=True, linked=True)[0]
            cohort.host.status.return_value = state
            cohort.poll.return_value = state
            cohort.state = 'resident'
            return Mock(acknowledged=True)
        self.staging.native_rebind = Mock(side_effect=rebind)

    def test_authorized_live_lease_resize_two_three_two(self):
        self.ready()
        self.simulate_native_resize()
        original_tokens = tuple(s.token for s in self.hub.snapshot()[:2])
        stage_sid = self.staging.stages[self.c][0]
        transition = self.staging.resize((self.a,self.b,self.c), operator_confirmed=True)
        self.assertTrue(transition.acknowledged)
        self.assertNotIn(stage_sid, self.hub._sessions)
        self.assertNotIn(self.c, self.staging.stages)
        self.assertEqual([s.session for s in self.hub.snapshot()], [self.sid]*3)
        self.assertEqual(tuple(s.token for s in self.hub.snapshot()[:2]), original_tokens)
        self.assertTrue(all(self.procs[n].poll() is None for n in self.names))
        # A changed topology invalidates all old menu observations.
        self.assertIsNone(self.staging.menu_snapshot(self.sid).observation)
        self.staging.menu_provider.return_value = row(info=(IDENTITY,1),
                                                       watches=(0,1,0,3,7))
        self.tick(); self.tick()
        self.assertTrue(self.decision((self.a,self.b)).eligible)
        self.staging.resize((self.a,self.b), operator_confirmed=True)
        self.assertEqual([s.session for s in self.hub.snapshot()], [self.sid,self.sid,0])
        self.assertIsNotNone(self.procs[self.c].poll())
        self.assertIsNone(self.procs[self.a].poll())
        self.assertIsNone(self.procs[self.b].poll())
        self.hub.tick()
        self.assertFalse(self.hub.closed or self.hub.cleanup_failed)
        self.assertEqual(len(self.driver.nodes),2)
        self.assertEqual(self.staging.native_rebind.call_count,2)

    def test_resize_failure_disposes_all_owned_processes(self):
        self.ready()
        self.staging.native_rebind = Mock(side_effect=RuntimeError('unconfirmed native swap'))
        with self.assertRaisesRegex(RuntimeError,'unconfirmed native swap'):
            self.staging.resize((self.a,self.b,self.c), operator_confirmed=True)
        self.assertTrue(all(p.poll() is not None for p in self.procs.values()))
        self.assertFalse(self.hub.closed)

    def test_lease_commit_failure_disposes_after_native_swap(self):
        self.ready(); self.simulate_native_resize()
        from unittest.mock import patch
        with patch.object(self.hub,'commit_cohort_resize',side_effect=RuntimeError('lease commit failed')):
            with self.assertRaisesRegex(RuntimeError,'lease commit failed'):
                self.staging.resize((self.a,self.b,self.c), operator_confirmed=True)
        self.assertTrue(all(p.poll() is not None for p in self.procs.values()))
        self.assertFalse(self.hub.closed)

    def test_cleanup_uncertainty_denied(self):
        self.ready()
        self.hub._session_cleanup_uncertain=True
        self.assertIn('uncertainty', self.decision().reason)


if __name__ == '__main__':
    unittest.main()
