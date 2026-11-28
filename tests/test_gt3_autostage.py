"""PH-06.03 opt-in owned-player discovery and stage qualification."""
import unittest
from unittest.mock import patch

import tests.test_hub_gt3_staging as fixtures
from research.gt3.hook_transaction import IDENTITY


class AutoStageTests(unittest.TestCase):
    setUp = fixtures.StagingTests.setUp
    stage = fixtures.StagingTests.stage

    def tick(self, seconds=.3):
        self.now[0] += seconds
        self.hub.tick()
        return self.staging.service_auto_staging()

    def setup_watch(self, *names):
        self.now = [0.]
        self.staging.autostage.clock = lambda: self.now[0]
        self.staging.autostage.max_wait = 10.
        self.staging.autostage.interval = .25
        return self.staging.arm_auto_staging(names, operator_confirmed=True)

    def test_no_implicit_or_external_process_adoption(self):
        a, b, c = self.names
        self.now = [0.]
        self.staging.autostage.clock = lambda: self.now[0]
        self.staging.owned.pop(c)
        self.assertEqual(self.tick().state, 'idle')
        self.setup_watch(c)
        for _ in range(3): self.tick()
        self.assertNotIn(c, self.staging.stages)
        self.assertEqual(self.staging.auto_stage_status.pending, (c,))
        self.staging.authorize(c, self.procs[c], explicitly_disposable=True)
        for _ in range(3): self.tick()
        self.assertEqual(self.staging.auto_stage_status.state, 'staged')
        self.assertIn(c, self.staging.stages)

    def test_requires_confirmed_exact_configured_slots(self):
        with self.assertRaisesRegex(ValueError,'permission'):
            self.staging.arm_auto_staging(self.names)
        with self.assertRaisesRegex(ValueError,'distinct'):
            self.setup_watch(self.names[0], self.names[0])
        with self.assertRaisesRegex(ValueError,'distinct'):
            self.setup_watch('29999')
        self.setup_watch(self.names[0]);
        with self.assertRaisesRegex(RuntimeError,'already armed'):
            self.setup_watch(self.names[1])

    def test_repeated_pause_and_full_installer_preflight(self):
        a, _, _ = self.names
        self.clients[a].metadata = (IDENTITY, 0)
        self.hub.tick()
        self.setup_watch(a)
        for _ in range(3): self.tick()
        self.assertNotIn(a, self.staging.stages)
        self.clients[a].metadata = (IDENTITY, 1)
        self.tick()
        self.assertNotIn(a, self.staging.stages)
        self.tick()
        self.assertIn(a, self.staging.stages)
        self.assertEqual(self.staging.auto_stage_status.state, 'watching')
        self.tick()
        self.assertEqual(self.staging.auto_stage_status.state, 'staged')
        self.assertEqual(self.nodes[a].state, 'staged')

    def test_changed_generation_invalidates_without_install(self):
        a, _, _ = self.names
        self.setup_watch(a)
        self.tick()
        self.clients[a].epoch += 1
        self.tick()
        self.assertEqual(self.staging.auto_stage_status.state, 'failed')
        self.assertIn('generation', self.staging.autostage._failed[a])
        self.assertNotIn(a, self.staging.stages)
        self.tick()
        self.assertEqual(self.staging.auto_stage_status.state, 'failed')

    def test_installer_exception_not_retried(self):
        a, _, _ = self.names
        self.setup_watch(a)
        with patch.object(self.staging, 'stage', side_effect=RuntimeError('native failure')) as fn:
            self.tick(); self.tick(); self.tick()
            self.assertEqual(self.staging.auto_stage_status.state, 'failed')
            self.assertEqual(fn.call_count, 1)

    def test_cancel_does_not_dispose_completed_stages(self):
        a, _, _ = self.names
        self.setup_watch(a)
        self.tick(); self.tick(); self.tick()
        self.assertEqual(self.staging.auto_stage_status.state, 'staged')
        self.staging.cancel_auto_staging()
        self.assertIn(a, self.staging.stages)
        self.assertIsNone(self.procs[a].poll())

    def test_expiry_never_installs_late(self):
        a, _, _ = self.names
        self.setup_watch(a)
        self.tick(seconds=11.)
        self.assertEqual(self.staging.auto_stage_status.state, 'expired')
        self.tick()
        self.assertNotIn(a, self.staging.stages)

    def test_live_two_node_cohort_can_stage_approved_third(self):
        a,b,c = self.names
        self.stage(a,b)
        sid = self.staging.connect((a,b))
        self.hub.tick()
        self.setup_watch(c)
        self.tick();self.tick();self.tick()
        self.assertEqual(self.staging.auto_stage_status.state, 'staged')
        self.assertNotEqual(self.staging.stages[c][0], sid)
        self.assertEqual(self.staging.active[0], sid)
        self.assertTrue(self.hub.lease_current(sid, self.hub.snapshot()[0].token))

    def test_queued_staging_does_not_join_or_resize(self):
        a,b,c = self.names
        self.stage(a,b)
        sid = self.staging.connect((a,b)); self.hub.tick()
        self.setup_watch(c)
        self.tick();self.tick();self.tick()
        self.assertEqual(len(self.staging.active[1].nodes),2)
        self.assertEqual(self.staging.queued.status.state,'idle')


if __name__ == '__main__':
    unittest.main()
