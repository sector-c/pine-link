"""WIN-03 regression: generation continuity, cleanup failure and cohort isolation."""
import ctypes as c
from ctypes import wintypes as w
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from hub.manager import HubManager
from pine_sol import Pine
from platforms.windows_native import process_identity
from platforms.windows_process import open_process_watch
from tests.test_win03_process_watch import FakeKernel
from tests.test_win03_hub_ownership import Client, FakeBackend, identity


class HandleFailureTests(unittest.TestCase):
    def setUp(self):
        self.kernel = FakeKernel()
        self.kernel.spawn(45, 900)
        self.api = (SimpleNamespace(byref=c.byref, get_last_error=lambda: 6,
                                    WinError=lambda code: OSError(code, 'CloseHandle failed')),
                    w, self.kernel)

    def test_close_failure_keeps_handle_for_retry(self):
        watch = open_process_watch(45, api=self.api)
        handle = watch._handle
        self.kernel.fail_close = True
        with self.assertRaises(OSError):
            watch.close()
        self.assertFalse(watch.closed)
        self.assertEqual(watch._handle, handle)
        self.assertEqual(watch.current(), identity(45, 900))
        self.kernel.fail_close = False
        watch.close()
        watch.close()
        self.assertEqual(self.kernel.closed, [handle])

    def test_one_shot_identity_never_reports_success_on_close_failure(self):
        self.kernel.fail_close = True
        with patch('platforms.windows_native.sys.platform', 'win32'), \
                patch('platforms.windows_native._api', return_value=self.api):
            with self.assertRaises(OSError):
                process_identity(45)

    def test_exit_during_lookup_cannot_be_reported_as_running(self):
        watch = open_process_watch(45, api=self.api)
        def lookup(pid):
            result = self.kernel.lookup(pid)
            self.kernel.exit(pid)
            return result
        try:
            self.assertEqual(watch.status(lookup=lookup), 'exited')
        finally:
            watch.close()


class FullEvidenceBackend(FakeBackend):
    full_process_evidence = True
    observation_only = True

    def process_identity(self, pid):
        raise AssertionError('must not reduce full generation evidence to PID')


class FullEvidenceClient(Client):
    def __init__(self, address, backend):
        super().__init__(address)
        self.backend = backend
        self.evidence = backend.ids[self.pid], True

    def connection_process_snapshot(self):
        return self.epoch, *self.evidence

    def connection_snapshot(self):
        raise AssertionError('legacy PID-only snapshot must not be used')


class FullEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.backend = FullEvidenceBackend()
        self.clients = {}
        def factory(address):
            self.clients[address] = FullEvidenceClient(address, self.backend)
            return self.clients[address]
        self.hub = HubManager(('28011', '28012'), backend=self.backend,
                              client_factory=factory, probe=Client.probe)
        self.addCleanup(self.hub.close)

    def test_full_evidence_preserves_external_generation_without_pid_reopen(self):
        external = identity(333, 101)
        self.clients['28012'].evidence = external, False
        self.hub.tick()
        first, second = self.hub.snapshot()
        self.assertTrue(first.process_owned)
        self.assertEqual(second.process, external)
        self.assertEqual(second.identity_confidence, 'process-observed')
        self.clients['28012'].evidence = identity(333, 102), False
        self.hub.tick()
        self.assertNotEqual(self.hub.snapshot()[1].token, second.token)
        self.assertEqual(self.hub.snapshot()[0].token, first.token)

    def test_foreign_endpoint_cannot_inherit_another_nodes_ownership(self):
        first, second = self.backend.ids.values()
        self.clients['28011'].evidence = second, False
        self.clients['28012'].evidence = first, False
        self.hub.tick()
        self.assertTrue(all(not node.process_owned for node in self.hub.snapshot()))

    def test_observation_only_backend_rejects_session_before_driver_use(self):
        self.hub.tick()
        driver = Mock()
        with self.assertRaisesRegex(RuntimeError, 'observation-only'):
            self.hub.start_session(('28011',), driver)
        driver.poll.assert_not_called()
        driver.close.assert_not_called()
        self.assertFalse(self.clients['28011'].pinned)

    def test_process_exit_does_not_invalidate_independent_survivor(self):
        self.hub.tick()
        first, survivor = self.hub.snapshot()
        self.backend.owned.remove(28011)
        self.clients['28011'].evidence = None, False
        self.hub.tick()
        self.assertFalse(self.hub.snapshot()[0].process_owned)
        self.assertNotEqual(self.hub.snapshot()[0].token, first.token)
        self.assertEqual(self.hub.snapshot()[1].token, survivor.token)

    def test_pine_full_snapshot_preserves_identity_and_classification(self):
        backend = Mock()
        backend.full_process_evidence = True
        backend.peer_process_evidence.return_value = identity(77, 42), False
        client = Pine('28011', backend=backend)
        self.assertIsNone(client.connection_process_snapshot())
        try:
            client._connect()
            self.assertEqual(client.connection_process_snapshot(), (1, identity(77, 42), False))
            backend.peer_pid.assert_not_called()
            backend.peer_process_evidence.assert_called_once_with(backend.connect.return_value)
        finally:
            client.close()

    def test_independent_active_leases_contain_single_generation_loss(self):
        # This exercises generic hub lifecycle only, not Windows writable admission.
        self.backend.observation_only = False
        self.hub.tick()
        nodes = self.hub.snapshot()
        a, b = Mock(), Mock()
        a.poll.return_value = b.poll.return_value = True
        sid_a = self.hub.start_session(('28011',), a, expected_tokens=(nodes[0].token,))
        sid_b = self.hub.start_session(('28012',), b, expected_tokens=(nodes[1].token,))
        self.backend.owned.remove(28011)
        self.clients['28011'].evidence = None, False
        self.hub.tick()
        self.assertFalse(self.hub.lease_current(sid_a, nodes[0].token))
        self.assertTrue(self.hub.lease_current(sid_b, nodes[1].token))
        a.poll.assert_not_called()
        a.close.assert_called_once()
        b.poll.assert_called_once()
        b.close.assert_not_called()
