"""Host-only recovery through the real hub/collector, synthetic RAM transport."""
from dataclasses import replace
import shutil
import sys
import unittest

from hub.gt3_native_recovery import NativeRecovery, ResidentOffer
from research.gt3.build_guest import Arena
from research.gt3.mailbox_host import MAGIC
from research.gt3.native_lifecycle_evidence import NativeEvidenceCollector
from research.gt3.native_retirement_candidate import build_retiring_commit
from research.gt3.native_session_lifecycle import NativeSessionContinuity, GT3
from research.gt3.observe_stock import SIGNATURES
import tests.test_hub_gt3_native_lifecycle as fixture


@unittest.skipUnless(sys.platform.startswith('linux') and shutil.which('clang') and
                     shutil.which('ld.lld'), 'Linux and MIPS build tools required')
class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.NativeLifecycleHubTests('test_same_process_reset_discards_old_observation_and_lease')
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.r = self.f.hub.enable_native_gt3_recovery((self.f.endpoint,))
        self.addCleanup(self.r.close)
        self.generation = 0x8c21f539
        self.base, self.boot = 0x933580, 0x4b2c80

    def node(self):
        return self.f.hub.snapshot()[0]

    def tick(self, delta=0):
        self.f.tick(delta)
        return self.f.hub.native_recovery_state[0]

    def install_fixture(self, generation):
        """Populate fake RAM only; no guest installation in this test."""
        node = self.node()
        arena = Arena(self.base, 0x8000)
        _, _, _, symbols, _ = build_retiring_commit(arena, generation, self.boot, hold_after=-1)
        handler = symbols['native_ignore']
        guard = NativeSessionContinuity(pid=node.process.pid, starttime=node.process.start_ticks,
                inode=self.f.inode, generation=generation, handler=handler)
        c = NativeEvidenceCollector(guard, arena, self.boot)
        self.f.client.memory.update(c._static)
        self.f.client.memory.update(zip(c._runtime,
            (handler, MAGIC, 1, 7, 0, 1, 21, generation, 1, 0, 0, 0, 0)))
        return ResidentOffer(node.endpoint, node.token, generation, handler, self.base, self.boot)

    def activate(self):
        self.r.offer(self.install_fixture(self.generation))
        self.assertEqual(self.tick().state, 'qualifying')
        self.assertEqual(self.tick(.1).state, 'qualifying')
        self.f.client.memory[self.base+0x1000+0xb08] += 1
        self.assertEqual(self.tick(.1).state, 'active-observation')
        return self.r.driver(self.f.endpoint)

    def reset_guest(self):
        self.f.client.memory.update(dict(SIGNATURES))
        self.f.client.memory[self.base] ^= 1
        return self.tick(.1)

    def test_reset_cooldown_and_fresh_admission(self):
        old = self.activate(); old_token = self.node().token
        ticket = old.expect_callback(old.callback_scope, 1)
        old_sid = self.node().session
        self.assertEqual(self.reset_guest().state, 'cooldown')
        self.assertTrue(old.closed)
        self.assertEqual(old.abandoned_callbacks, 1)
        self.assertIsNone(old.pending_callback)
        self.assertEqual(self.node().process, old_token.process)
        self.assertNotEqual(self.node().token, old_token)
        new = self.install_fixture(self.generation+1)
        self.r.offer(new)
        self.assertEqual(self.tick(1.9).state, 'cooldown')
        self.assertEqual(self.node().session, 0)
        row = self.tick(.2)
        self.assertEqual(row.state, 'qualifying')
        self.assertNotEqual(row.session, old_sid)
        self.tick(.1)
        self.f.client.memory[self.base+0x1000+0xb08] += 1
        self.assertEqual(self.tick(.1).state, 'active-observation')
        driver = self.r.driver(self.f.endpoint)
        self.assertIsNot(driver, old)
        self.assertIsNot(driver.callback_scope, ticket.scope)
        with self.assertRaises(ValueError):
            driver.expect_callback(ticket.scope, ticket.sequence)
        fresh = driver.expect_callback(driver.callback_scope, 1)
        self.assertNotEqual(fresh.generation, ticket.generation)
        self.assertFalse(driver.latest.write_authorized)
        self.assertEqual(self.f.other.closes, 0)

    def test_without_offer_no_admission_even_if_old_resident_returns(self):
        self.activate(); self.reset_guest()
        old = self.install_fixture(self.generation)
        self.assertEqual(self.tick(2.1).state, 'awaiting-fresh-resident')
        with self.assertRaisesRegex(ValueError, 'unused guest generation'):
            self.r.offer(old)
        self.assertEqual(self.node().session, 0)

    def test_offer_bound_to_fresh_token(self):
        self.activate(); self.reset_guest()
        record = self.install_fixture(self.generation+1)
        self.r.offer(record)
        self.f.client.connected = False
        self.assertEqual(self.tick(.1).state, 'cooldown')
        self.assertEqual(self.tick(2.1).state, 'awaiting-fresh-resident')
        self.assertEqual(self.node().session, 0)
        with self.assertRaisesRegex(ValueError, 'fresh available'):
            self.r.offer(record)
        with self.assertRaisesRegex(ValueError, 'unused guest generation'):
            self.r.offer(replace(record, token=self.node().token))

    def test_bad_offer_not_retried_or_reported_active(self):
        record = self.install_fixture(self.generation)
        self.r.offer(record)
        self.f.client.memory[self.base] ^= 1
        self.assertEqual(self.tick().state, 'qualifying')
        self.assertEqual(self.tick(.1).state, 'cooldown')
        self.assertEqual(self.tick(2.1).state, 'awaiting-fresh-resident')
        self.assertEqual(self.node().session, 0)
        self.assertIsNone(self.r.driver(self.f.endpoint))

    def test_pause_or_offline_requires_fresh_discovery(self):
        self.activate()
        self.f.client.metadata = (GT3, 1)
        self.assertEqual(self.tick(.1).state, 'cooldown')
        self.assertEqual(self.tick(2.1).state, 'rediscovering')
        self.f.client.metadata = (GT3, 0)
        self.assertEqual(self.tick(.1).state, 'awaiting-fresh-resident')
        self.f.client.metadata = None
        self.assertEqual(self.tick(.1).state, 'rediscovering')
        self.assertEqual(tuple(n.endpoint for n in self.f.hub.snapshot()), tuple(self.f.paths))

    def test_hub_generation_history_survives_recovery_recreation(self):
        self.activate(); self.r.close(); self.f.tick(.1)
        # Independent coordinator must still obey the original hub tombstones.
        self.r = NativeRecovery(self.f.hub, (self.f.endpoint,), clock=lambda:self.f.now)
        self.addCleanup(self.r.close)
        self.r.offer(self.install_fixture(self.generation))
        self.f.tick()
        row = self.r.advance()[0]
        self.assertEqual(row.state, 'cooldown')
        self.assertIn('generation already used', row.detail)
        self.assertEqual(self.node().session, 0)

    def test_explicit_close_releases_only_recovery_lease(self):
        driver = self.activate()
        self.r.close(); self.r.close()
        self.assertTrue(driver.closed)
        self.assertFalse(self.f.hub.closed)
        self.assertEqual(self.node().session, 0)
        self.assertEqual(self.f.other.closes, 0)
        self.assertEqual(self.r.advance(), ())

    def test_protocol_reset_retires_and_does_not_reopen(self):
        old = self.activate()
        self.f.hub.request_protocol_reset()
        self.assertEqual(self.tick().state, 'cooldown')
        self.assertTrue(old.closed)
        self.assertEqual(self.tick(2.1).state, 'rediscovering')
        self.assertEqual(self.node().session, 0)

    def test_wrong_endpoint_rejected(self):
        record = self.install_fixture(self.generation)
        with self.assertRaisesRegex(ValueError, 'not configured'):
            self.r.offer(replace(record, endpoint=self.f.paths[1]))

    def test_clock_regression_closes_recovery_only(self):
        old = self.activate()
        self.f.now -= 1
        with self.assertRaisesRegex(RuntimeError, 'clock'):
            self.r.advance()
        self.assertTrue(old.closed)
        self.assertFalse(self.f.hub.closed)
