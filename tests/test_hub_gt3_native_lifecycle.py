"""Synthetic evidence through the real hub; never an emulator experiment."""
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from hub.gt3_native_lifecycle import NativeLifecycleDriver
from hub.manager import HubManager
from platforms.linux import LinuxBackend
from platforms.process import ProcessIdentity
from protocol_registry import scan
from research.gt3.native_session_lifecycle import NativeSessionContinuity
from research.gt3.observe_stock import EXPECTED_IDENTITY
from tests.test_gt3_native_session_lifecycle import sample, EXPECTED
from tests.test_hub_gt3_direct import Client, ROOT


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
        return self.hub.start_native_gt3_monitor(self.endpoint, self.driver,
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
            self.hub.start_native_gt3_monitor(self.endpoint, self.driver,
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
            self.hub.start_native_gt3_monitor(self.endpoint, wrong,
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


if __name__ == '__main__':
    unittest.main()
