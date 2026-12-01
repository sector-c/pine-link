"""GT3 direct observer integration with the real common hub and synthetic peers."""
import socket
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from adapters.gt3.observer import DirectGt3Observer
from hub.manager import HubManager
from hub.node import ProcessIdentity
from platforms.linux import LinuxBackend
from protocol_registry import scan
from research.gt3.observe_stock import EXPECTED_IDENTITY, SIGNATURES, WATCHES

ROOT = Path(__file__).resolve().parents[1]


class Client:
    def __init__(self, endpoint, pid):
        self.endpoint, self.pid = endpoint, pid
        self.metadata = (EXPECTED_IDENTITY, 0)
        self.memory = dict(SIGNATURES)
        self.memory.update(zip((a for _, a in WATCHES), (0, 1, 0, 0, 0)))
        self.epoch, self.pinned = 1, None
        self.connected = True
        self.reads = self.closes = 0
        self.on_words = lambda: None

    def info(self):
        if self.metadata is not None and not self.connected:
            if self.pinned is not None:
                raise RuntimeError('reconnect forbidden while pinned')
            self.epoch += 1
            self.connected = True
        return self.metadata

    def connection_snapshot(self):
        return (self.epoch, self.pid) if self.connected else None

    def pin_connection(self, epoch):
        if not self.connected or self.pinned is not None or epoch != self.epoch:
            raise RuntimeError('pin rejected')
        self.pinned = epoch

    def connection_is_pinned(self, epoch):
        return self.connected and self.pinned == epoch == self.epoch

    def unpin_connection(self, epoch):
        if self.pinned != epoch:
            raise RuntimeError('wrong pin')
        self.pinned = None

    def words(self, addresses):
        assert self.connection_is_pinned(self.epoch)
        self.reads += 1
        self.on_words()
        return tuple(self.memory[a] for a in addresses)

    def close(self):
        self.closes += 1
        self.connected = False


@unittest.skipUnless(sys.platform.startswith('linux'), 'Linux Unix transport fixture')
class DirectGt3HubTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.paths, self.clients, self.identities = [], {}, {}
        for i in range(8):
            name = str(Path(self.tmp.name) / f'pcsx2.sock.{i}')
            sock = socket.socket(socket.AF_UNIX)
            sock.bind(name)
            self.addCleanup(sock.close)
            pid = 101 + i
            self.paths.append(name)
            self.clients[name] = Client(name, pid)
            self.identities[pid] = ProcessIdentity(pid, 1, 'boot')
        self.backend = LinuxBackend()
        self.backend.process_identity = self.identities.get
        self.hub = HubManager(self.paths, client_factory=self.clients.__getitem__,
                              backend=self.backend, registry_provider=lambda: scan(ROOT / 'protocols'),
                              slot_ids=(8, 2, 7, 1, 6, 3, 5, 4))
        self.addCleanup(self.hub.close)
        self.observer = DirectGt3Observer(self.hub)

    def advance(self):
        self.hub.tick()
        return self.observer.advance()

    def test_all_eight_slots_without_ownership_or_session(self):
        rows = self.advance()
        self.assertEqual([r.slot for r in rows], list(range(1, 9)))
        self.assertTrue(all(r.state == 'prelink-candidate' and not r.installation_allowed for r in rows))
        self.assertTrue(all(not n.session and not n.process_owned for n in self.hub.snapshot()))
        self.assertTrue(all(c.pinned is None and c.closes == 0 for c in self.clients.values()))
        self.assertEqual(self.advance(), ())
        self.assertEqual(len(self.observer.snapshot()), 8)

    def test_running_and_paused_observations_never_authorize_installation(self):
        self.advance()
        self.clients[self.paths[0]].metadata = (EXPECTED_IDENTITY, 1)
        row, = self.advance()
        self.assertEqual((row.slot, row.detail), (8, 'paused'))
        self.assertFalse(row.installation_allowed)

    def test_departure_and_fresh_arrival(self):
        self.advance()
        client = self.clients[self.paths[0]]
        client.metadata = None
        row, = self.advance()
        self.assertEqual((row.slot, row.state), (8, 'not-observed'))
        self.assertEqual(len(self.observer.snapshot()), 7)
        client.metadata = (EXPECTED_IDENTITY, 0)
        row, = self.advance()
        self.assertEqual((row.slot, row.state), (8, 'prelink-candidate'))

    def test_other_game_not_sampled(self):
        client = self.clients[self.paths[0]]
        client.metadata = (('slus-20645', '7290669c', '1.00'), 0)
        rows = self.advance()
        self.assertEqual(len(rows), 7)
        self.assertEqual(client.reads, 0)

    def test_revision_mismatch_not_sampled(self):
        client = self.clients[self.paths[0]]
        client.metadata = (('pbpx-95503', '00000000', '1.10'), 0)
        self.assertEqual(len(self.advance()), 7)
        self.assertEqual(client.reads, 0)

    def test_bad_original_anchor_rejected_without_closing_borrowed_client(self):
        client = self.clients[self.paths[0]]
        client.memory[SIGNATURES[0][0]] = 0
        rows = self.advance()
        row = next(r for r in rows if r.slot == 8)
        self.assertEqual(row.state, 'rejected')
        self.assertIsNone(client.pinned)
        self.assertEqual(client.closes, 0)

    def test_stale_token_rejected_before_reads(self):
        self.hub.tick()
        token = self.hub.snapshot()[0].token
        client = self.clients[self.paths[0]]
        client.epoch += 1
        with self.assertRaisesRegex(ValueError, 'stale'):
            self.hub.observe_gt3_direct(self.paths[0], expected_token=token)
        self.assertEqual(client.reads, 0)
        self.assertIsNone(client.pinned)

    def test_process_replacement_during_observation(self):
        client = self.clients[self.paths[0]]
        client.on_words = lambda: self.identities.update({
            client.pid: ProcessIdentity(client.pid, 2, 'boot')})
        rows = self.advance()
        self.assertEqual(next(r for r in rows if r.slot == 8).state, 'rejected')
        self.assertIsNone(client.pinned)

    def test_transport_error_releases_pin(self):
        client = self.clients[self.paths[0]]
        def fault():
            client.connected = False
            raise struct.error('bad read reply')
        client.on_words = fault
        rows = self.advance()
        self.assertEqual(next(r for r in rows if r.slot == 8).state, 'rejected')
        self.assertIsNone(client.pinned)

    def test_existing_session_not_observed(self):
        self.hub.tick()
        client = self.clients[self.paths[0]]
        driver = Mock()
        driver.poll.return_value = True
        driver.close.return_value = None
        sid = self.hub.start_session((self.paths[0],), driver)
        rows = self.observer.advance()
        self.assertEqual(next(r for r in rows if r.slot == 8).state, 'unavailable')
        self.assertEqual(client.reads, 0)
        self.assertTrue(self.hub.stop_session(sid))

    def test_reset_clears_observations(self):
        self.advance()
        self.hub.request_protocol_reset()
        rows = self.advance()
        self.assertEqual(len(rows), 8)
        self.assertTrue(all(r.state == 'not-observed' for r in rows))
        self.assertEqual(self.observer.snapshot(), ())


if __name__ == '__main__':
    unittest.main()
