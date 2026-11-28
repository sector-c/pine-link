"""WIN-03: owned versus external process observations and hub lease invalidation."""
import unittest
from pathlib import Path
from unittest.mock import Mock

from hub.manager import HubManager
from platforms.process import ProcessIdentity
from platforms.transport import Target
from platforms.windows_cohort import QualificationCohort, CohortWindowsBackend


def identity(pid, ticks):
    return ProcessIdentity(pid, ticks, 'windows-filetime')


class PeerClassificationTests(unittest.TestCase):
    def setUp(self):
        self.cohort = QualificationCohort('unused', ())
        self.cohort.state = 'running'
        self.first = identity(101, 11)
        self.second = identity(102, 12)
        self.jobs = {28011: Mock(), 28012: Mock()}
        self.cohort._jobs = self.jobs
        self.jobs[28011].root_identity.return_value = self.first
        self.jobs[28012].root_identity.return_value = self.second
        self.observed = self.first
        self.cohort._observe = lambda connection: self.observed
        self.connection = Mock()
        self.connection.getpeername.return_value = ('127.0.0.1', 28011)
        self.connection.getsockname.return_value = ('127.0.0.1', 50100)
        self.backend = CohortWindowsBackend(self.cohort)

    def test_bound_cohort_proves_only_its_own_process(self):
        self.assertEqual(self.cohort.classify_peer(self.connection), (self.first, 'owned'))
        self.assertEqual(self.backend.peer_pid(self.connection), 101)
        self.assertTrue(self.backend.owns_process(self.first))
        self.assertTrue(self.backend.owns_process(self.second))
        self.assertFalse(self.backend.capabilities.peer_identity)

    def test_external_endpoint_is_observed_but_never_owned(self):
        external = identity(666, 42)
        self.observed = external
        self.assertEqual(self.cohort.classify_peer(self.connection), (external, 'external'))
        self.assertIsNone(self.backend.peer_pid(self.connection))
        self.assertFalse(self.backend.owns_process(external))

    def test_exit_replacement_and_untrusted_addresses_fail_closed(self):
        self.jobs[28011].root_identity.return_value = None
        self.assertEqual(self.cohort.classify_peer(self.connection), (self.first, 'external'))
        self.assertIsNone(self.backend.peer_pid(self.connection))
        self.jobs[28011].root_identity.return_value = self.first
        self.connection.getpeername.return_value = ('192.0.2.1', 28011)
        self.assertEqual(self.cohort.classify_peer(self.connection), (None, 'unverified'))
        self.cohort.state = 'closed'
        self.assertFalse(self.backend.owns_process(self.first))


class Client:
    def __init__(self, address):
        self.pid = int(address)
        self.epoch = 1
        self.pinned = False

    def probe(self):
        return (('pbpx-95503', '8aa991b0', '1.10'), 0)

    def connection_snapshot(self):
        return self.epoch, self.pid

    def pin_connection(self, epoch):
        assert epoch == self.epoch and not self.pinned
        self.pinned = True

    def unpin_connection(self, epoch):
        assert self.pinned
        self.pinned = False

    def close(self):
        pass


class FakeBackend:
    def __init__(self):
        self.ids = {28011: identity(28011, 100), 28012: identity(28012, 200)}
        self.owned = set(self.ids)

    def process_identity(self, pid):
        return self.ids.get(pid)

    def owns_process(self, process):
        return process in (self.ids.get(pid) for pid in self.owned)

    def resolve_endpoint(self, address):
        return Target(address, ('tcp', int(address)))


class HubOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.backend = FakeBackend()
        self.clients = {}
        def factory(address):
            self.clients[address] = Client(address)
            return self.clients[address]
        self.hub = HubManager(('28011', '28012'), backend=self.backend,
                              client_factory=factory, probe=Client.probe)
        self.addCleanup(self.hub.close)

    def test_simultaneous_owned_nodes_and_external_downgrade(self):
        self.hub.tick()
        nodes = self.hub.snapshot()
        self.assertTrue(all(n.process_owned for n in nodes))
        self.assertEqual([n.identity_confidence for n in nodes],
                         ['process-owned', 'process-owned'])
        stale = nodes[1].token
        self.backend.owned.remove(28012)
        self.hub.tick()
        new = self.hub.snapshot()[1]
        self.assertFalse(new.process_owned)
        self.assertEqual(new.identity_confidence, 'process-observed')
        self.assertNotEqual(new.token, stale)
        self.assertGreater(new.generation, nodes[1].generation)
        self.assertTrue(self.hub.snapshot()[0].process_owned)

    def test_pid_reuse_invalidates_token_even_with_same_game(self):
        self.hub.tick()
        old = self.hub.snapshot()[0].token
        self.backend.ids[28011] = identity(28011, 101)
        self.hub.tick()
        current = self.hub.snapshot()[0].token
        self.assertNotEqual(current, old)
        self.assertEqual(current.process.start_ticks, 101)

    def test_owned_lease_stops_before_poll_on_exit_or_ownership_loss(self):
        self.hub.tick()
        old = self.hub.snapshot()[0].token
        driver = Mock()
        driver.poll.return_value = True
        sid = self.hub.start_session(('28011',), driver, expected_tokens=(old,))
        self.assertTrue(self.hub.lease_current(sid, old))
        self.backend.owned.remove(28011)
        self.assertFalse(self.hub.lease_current(sid, old))
        self.hub.tick()
        driver.poll.assert_not_called()
        driver.close.assert_called_once()
        self.assertFalse(self.hub.snapshot()[0].process_owned)


if __name__ == '__main__':
    unittest.main()
