"""Synthetic evidence through the real hub; never an emulator experiment."""
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from unittest.mock import Mock

from adapters.gt3.native_session import NativeLifecycleDriver
from hub.manager import HubManager
from platforms.linux import LinuxBackend
from platforms.process import ProcessIdentity
from protocol_registry import scan
from research.gt3.native_session_lifecycle import NativeSessionContinuity
from research.gt3.observe_stock import EXPECTED_IDENTITY
from tests.test_gt3_native_session_lifecycle import sample, EXPECTED
from tests.test_gt3_direct_hub_integration import Client, ROOT


@unittest.skipUnless(sys.platform.startswith('linux'), 'Linux Unix transport fixture')
class NativeLifecycleHubTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.paths, self.clients, self.identities = [], {}, {}
        for i in range(2):
            endpoint = str(Path(self.tmp.name) / f'pcsx2.sock.{i}')
            sock = socket.socket(socket.AF_UNIX)
            sock.bind(endpoint)
            self.addCleanup(sock.close)
            self.paths.append(endpoint)
            self.clients[endpoint] = Client(endpoint, 101 + i)
            self.identities[101 + i] = ProcessIdentity(101 + i, 1, 'boot')
        self.backend = LinuxBackend()
        self.backend.process_identity = self.identities.get
        self.now = 10.
        self.hub = HubManager(self.paths, client_factory=self.clients.__getitem__,
                              backend=self.backend, registry_provider=lambda: scan(ROOT / 'protocols'),
                              clock=lambda: self.now)
        self.addCleanup(self.hub.close)
        self.hub.tick()
        self.endpoint = self.paths[0]
        self.client = self.clients[self.endpoint]
        self.other = self.clients[self.paths[1]]
        self.token = self.hub.snapshot()[0].token
        self.inode = self.backend.socket_key(self.endpoint)[1]
        self.evidence = sample(process_pid=self.token.process.pid,
                               process_starttime=self.token.process.start_ticks,
                               socket_inode=self.inode)
        self.calls = 0
        self.driver = self.new_driver()

    def new_driver(self, **kwargs):
        options = dict(pid=self.token.process.pid, starttime=self.token.process.start_ticks,
                       inode=self.inode, generation=EXPECTED['generation'],
                       handler=EXPECTED['server_handler'], clock=lambda: self.now)
        guard = NativeSessionContinuity(**(options | kwargs))
        return NativeLifecycleDriver(guard, self.read)

    def read(self, words):
        self.calls += 1
        self.assertTrue(callable(words))
        return self.evidence

    def start(self):
        return self.hub.start_gt3_native_monitor(self.endpoint, self.driver,
                                                  expected_token=self.token)

    def tick(self, delta=0):
        self.now += delta
        self.hub.tick()

    def assert_released(self, sid):
        self.assertFalse(self.hub.lease_current(sid, self.token))
        self.assertTrue(self.driver.closed)
        self.assertTrue(self.driver.guard.failed)
        self.assertIsNone(self.driver.latest)
        self.assertIsNone(self.client.pinned)
        self.assertGreater(self.client.closes, 0)
        node = self.hub.snapshot()[0]
        self.assertEqual(node.session, 0)
        self.assertNotEqual(node.token, self.token)
        self.assertFalse(node.quarantined)
        self.assertFalse(self.hub.cleanup_failed)
        self.assertEqual(self.other.closes, 0)
        self.assertFalse(self.hub.snapshot()[1].process_owned)
        self.assertIn('session_ended', [e.kind for e in self.hub.drain_events()])

    def test_same_process_reset_discards_old_observation_and_lease(self):
        sid = self.start()
        self.tick()
        self.assertFalse(self.driver.latest.write_authorized)
        self.evidence = sample(**(vars(self.evidence) | {'proposed_hooks_match': False}))
        self.tick(.5)
        self.assert_released(sid)
        self.assertEqual(self.hub.snapshot()[0].token.process, self.token.process)
        with self.assertRaises(ValueError):
            self.hub.start_gt3_native_monitor(self.endpoint, self.driver,
                                                expected_token=self.hub.snapshot()[0].token)

    def test_deadline_discards_snapshot_and_releases_lease(self):
        sid = self.start()
        self.tick()
        self.now += 2
        self.assertIsNone(self.driver.latest)
        self.tick()
        self.assert_released(sid)
        self.assertEqual(self.calls, 1)

    def test_stalled_heartbeat_releases_even_with_fresh_samples(self):
        sid = self.start()
        self.tick()
        for _ in range(4):
            self.tick(1)
            self.assertIsNotNone(self.driver.latest)
        self.tick(1)
        self.assert_released(sid)

    def test_progress_keeps_lease_and_pause_ends_it(self):
        sid = self.start()
        self.tick()
        for i in range(1, 7):
            self.evidence = sample(**(vars(self.evidence) | {'heartbeat': 7+i}))
            self.tick(1)
            self.assertTrue(self.driver.latest.heartbeat_advanced)
        self.client.metadata = (EXPECTED_IDENTITY, 1)
        self.tick(.5)
        self.assert_released(sid)

    def test_disconnect_releases_without_sampling_again(self):
        sid = self.start()
        self.tick()
        self.client.connected = False
        self.tick(.5)
        self.assert_released(sid)
        self.assertEqual(self.calls, 1)

    def test_protocol_reset_discards_state(self):
        sid = self.start()
        self.tick()
        self.hub.request_protocol_reset()
        self.tick()
        self.assert_released(sid)

    def test_initial_slow_sample_is_rejected(self):
        sid = self.start()
        def slow(words):
            self.now += 2
            return self.evidence
        self.driver.sampler = slow
        self.tick()
        self.assert_released(sid)

    def test_wrong_process_and_generic_admission_rejected(self):
        wrong = self.new_driver(pid=999)
        with self.assertRaises(ValueError):
            self.hub.start_gt3_native_monitor(self.endpoint, wrong,
                                                expected_token=self.token)
        with self.assertRaises(ValueError):
            self.hub.start_session((self.endpoint,), self.driver,
                                   expected_tokens=(self.token,))
        self.assertIsNone(self.client.pinned)
        self.assertEqual(self.calls, 0)

    def test_no_promotion_to_gameplay_driver(self):
        sid = self.start()
        other = Mock()
        other.poll.return_value = True
        oid = self.hub.start_session((self.paths[1],), other)
        dest = Mock()
        with self.assertRaisesRegex(ValueError, 'single-node lease'):
            self.hub.transfer_sessions(((sid, self.driver), (oid, other)), dest)
        self.assertTrue(self.hub.lease_current(sid, self.token))
        self.assertIsNone(self.driver.latest)

    def test_provider_failure_releases(self):
        sid = self.start()
        self.tick()
        def fail(words):
            raise OSError('read failed')
        self.driver.sampler = fail
        self.tick(.5)
        self.assert_released(sid)


    def tracking_start(self, **kwargs):
        self.driver = NativeLifecycleDriver(self.driver.guard, self.read,
                                            track_callbacks=True, **kwargs)
        sid = self.start()
        self.tick()
        self.assertIsNone(self.driver.callback_scope)
        self.evidence = replace(self.evidence, heartbeat=8)
        self.tick(.1)
        self.assertIsNotNone(self.driver.callback_scope)
        return sid

    def track_one(self):
        return self.driver.expect_callback(self.driver.callback_scope, 1)

    def assert_retired(self, sid, abandoned=1):
        self.assert_released(sid)
        self.assertIsNone(self.driver.callback_scope)
        self.assertIsNone(self.driver.pending_callback)
        self.assertIsNone(self.driver.callback_receipt)
        self.assertEqual(self.driver.abandoned_callbacks, abandoned)

    def test_callback_requires_explicit_tracking_and_progress(self):
        self.start(); self.tick()
        self.assertIsNone(self.driver.callback_scope)
        with self.assertRaises(ValueError):
            self.driver.expect_callback(object(), 1)

    def test_callback_ack_is_not_delivery_and_requires_idle(self):
        sid = self.tracking_start()
        ticket = self.track_one()
        self.tick(.1)
        self.assertIsNone(self.driver.callback_receipt)
        self.assertIs(self.driver.pending_callback, ticket)
        self.evidence = replace(self.evidence, returned_id=1,
                                returned_generation=ticket.generation, event_state=1)
        self.tick(.1)
        self.assertIsNone(self.driver.callback_receipt)
        self.assertIs(self.driver.pending_callback, ticket)
        self.evidence = replace(self.evidence, event_state=0)
        self.tick(.1)
        self.assertIs(self.driver.callback_receipt, ticket)
        self.assertIsNone(self.driver.pending_callback)
        self.assertFalse(self.driver.latest.write_authorized)
        second = self.driver.expect_callback(ticket.scope, 2)
        self.assertIsNone(self.driver.callback_receipt)
        self.assertEqual(second.sequence, 2)
        self.hub.stop_session(sid)
        self.assertIsNone(self.driver.pending_callback)
        self.assertEqual(self.driver.abandoned_callbacks, 1)

    def test_callback_lost_on_same_process_guest_reset(self):
        sid = self.tracking_start(); self.track_one()
        self.evidence = replace(self.evidence, proposed_hooks_match=False)
        self.tick(.1)
        self.assert_retired(sid)

    def test_callback_lost_on_disconnect(self):
        sid = self.tracking_start(); self.track_one()
        self.client.connected = False
        self.tick(.1)
        self.assert_retired(sid)

    def test_callback_lost_on_protocol_reset(self):
        sid = self.tracking_start(); self.track_one()
        self.hub.request_protocol_reset(); self.tick()
        self.assert_retired(sid)

    def test_callback_timeout_while_worker_is_healthy(self):
        sid = self.tracking_start(max_pending=1)
        self.track_one()
        self.evidence = replace(self.evidence, heartbeat=9)
        self.tick(.5)
        self.assertIsNotNone(self.driver.pending_callback)
        self.evidence = replace(self.evidence, heartbeat=10)
        self.tick(.5)
        self.assert_retired(sid)

    def test_callback_fault_on_wrong_ack_generation(self):
        sid = self.tracking_start(); self.track_one()
        self.evidence = replace(self.evidence, returned_id=1, returned_generation=9)
        self.tick(.1)
        self.assert_retired(sid)

    def test_callback_fault_on_untracked_ack(self):
        sid = self.tracking_start()
        self.evidence = replace(self.evidence, returned_id=1,
                                returned_generation=self.driver.guard.generation)
        self.tick(.1)
        self.assert_retired(sid, abandoned=0)

    def test_callback_scope_and_guest_generation_cannot_be_reused(self):
        sid = self.tracking_start(); old = self.track_one()
        self.evidence = replace(self.evidence, proposed_hooks_match=False)
        self.tick(.1); self.assert_retired(sid)
        self.token = self.hub.snapshot()[0].token
        self.evidence = replace(self.evidence, proposed_hooks_match=True, heartbeat=7)
        self.driver = self.new_driver()
        self.driver = NativeLifecycleDriver(self.driver.guard, self.read,
                                            track_callbacks=True)
        with self.assertRaisesRegex(RuntimeError, 'generation already attempted'):
            self.start()
        new_generation = old.generation + 1
        self.evidence = replace(self.evidence, generation=new_generation)
        self.driver = self.new_driver(generation=new_generation)
        new_sid = self.tracking_start()
        self.assertIsNot(self.driver.callback_scope, old.scope)
        with self.assertRaises(ValueError):
            self.driver.expect_callback(old.scope, old.sequence)
        new = self.track_one()
        self.assertNotEqual(new.generation, old.generation)
        self.assertTrue(self.hub.lease_current(new_sid, self.token))
        self.evidence = replace(self.evidence, returned_id=1,
                                returned_generation=old.generation)
        self.tick(.1)
        self.assert_retired(new_sid)

    def test_callback_late_ack_after_timeout_is_never_accepted(self):
        sid = self.tracking_start(max_pending=1); old = self.track_one()
        self.now += 1.1
        self.assertIsNone(self.driver.callback_scope)
        self.evidence = replace(self.evidence, returned_id=1,
                                returned_generation=old.generation, heartbeat=9)
        self.tick()
        self.assert_retired(sid)

    def test_callback_receipt_revoked_on_session_close(self):
        sid = self.tracking_start(); ticket = self.track_one()
        self.evidence = replace(self.evidence, returned_id=1,
                                returned_generation=ticket.generation)
        self.tick(.1)
        self.assertIs(self.driver.callback_receipt, ticket)
        self.hub.stop_session(sid)
        self.assertIsNone(self.driver.callback_receipt)
        self.assertEqual(self.driver.abandoned_callbacks, 0)

    def test_callback_tracking_rejects_nonfresh_initial_ack(self):
        self.driver = NativeLifecycleDriver(self.driver.guard, self.read,
                                            track_callbacks=True)
        self.evidence = replace(self.evidence, returned_id=1,
                                returned_generation=self.driver.guard.generation)
        sid = self.start(); self.tick()
        self.assert_retired(sid, abandoned=0)


if __name__ == '__main__':
    unittest.main()
