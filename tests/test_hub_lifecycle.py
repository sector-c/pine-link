import os
from pathlib import Path
import socket
import struct
import tempfile
import threading
import unittest
from unittest.mock import Mock

from hub.config import read_settings
from hub.manager import HubManager
from tests.hub_synthetic_backend import SyntheticHubBackend
from hub.node import ProcessIdentity, process_identity
from pine_sol import Pine, receive
from protocol_registry import scan

GT3 = (('pbpx-95503', '8aa991b0', '1.10'), 0)
ROOT = Path(__file__).resolve().parents[1]


class Client:
    def __init__(self, endpoint):
        self.endpoint = endpoint
        self.info = GT3
        self.epoch = 1
        self.pid = int(endpoint)
        self.pinned = None

    def probe(self):
        return self.info

    def connection_snapshot(self):
        return (self.epoch, self.pid) if self.info is not None else None

    def pin_connection(self, epoch):
        assert epoch == self.epoch and self.pinned is None
        self.pinned = epoch

    def unpin_connection(self, epoch):
        assert self.pinned == epoch
        self.pinned = None

    def close(self):
        pass


class LifecycleTests(unittest.TestCase):
    def make_hub(self):
        clients = {}
        identities = {28011: ProcessIdentity(28011, 1, 'boot'),
                      28012: ProcessIdentity(28012, 1, 'boot')}
        def factory(ep):
            clients[ep] = Client(ep)
            return clients[ep]
        hub = HubManager(('28011', '28012'), client_factory=factory, backend=SyntheticHubBackend(), probe=Client.probe,
                         slot_ids=(1, 8), identity_provider=identities.get,
                         registry_provider=lambda: scan(ROOT / 'protocols'))
        self.addCleanup(hub.close)
        return hub, clients, identities

    def test_slot_ids_preserve_disabled_positions(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'hub.ini'
            p.write_text('[PiNE.HUB]\nnode_2 =\nnode_4 =\n')
            s = read_settings(p)
            self.assertEqual(s.slot_ids, (1, 3, 5, 6, 7, 8))
            self.assertEqual(read_settings(p, endpoints=('1', '2')).slot_ids, (1, 2))
        with self.assertRaises(ValueError):
            HubManager(('1', '2'), slot_ids=(1, 1))

    def test_pause_game_change_and_observable_reset(self):
        hub, clients, _ = self.make_hub()
        hub.tick(); initial = hub.snapshot()[0]
        self.assertEqual((initial.slot, initial.lifecycle, initial.vm_state), (1, 'pending-admission', 'running'))
        c = clients['28011']; c.info = (GT3[0], 1)
        hub.tick(); paused = hub.snapshot()[0]
        self.assertEqual(paused.token, initial.token)
        self.assertEqual(paused.vm_state, 'paused')
        c.info = (GT3[0], 2); hub.tick()
        self.assertEqual(hub.snapshot()[0].lifecycle, 'waiting-vm')
        c.info = GT3; hub.tick()
        self.assertGreater(hub.snapshot()[0].generation, paused.generation)
        c.info = (('unknown', '00000000', '1.00'), 0); hub.tick()
        self.assertEqual(hub.snapshot()[0].lifecycle, 'unsupported')
        self.assertEqual(hub.snapshot()[1].slot, 8)

    def test_same_revision_new_process_and_duplicate_process(self):
        hub, clients, identities = self.make_hub()
        hub.tick(); old = hub.snapshot()[0].token
        identities[28011] = ProcessIdentity(28011, 2, 'boot')
        hub.tick(); self.assertNotEqual(hub.snapshot()[0].token, old)
        clients['28012'].pid = 28011
        hub.tick(); self.assertEqual(hub.snapshot()[1].discovery_issue, 'duplicate local process')
        self.assertEqual(hub.snapshot()[1].lifecycle, 'faulted')
        clients['28012'].pid = 28012; hub.tick()
        self.assertEqual(hub.snapshot()[1].lifecycle, 'pending-admission')

    def test_stale_token_rejected_and_process_exit_stops_lease(self):
        hub, clients, identities = self.make_hub()
        hub.tick(); old = hub.snapshot()[0].token
        clients['28011'].epoch += 1; hub.tick()
        token = hub.snapshot()[0].token
        self.assertNotEqual(old, token)
        with self.assertRaisesRegex(ValueError, 'stale node generation'):
            hub.start_session(('28011',), Mock(), expected_tokens=(old,))
        driver = Mock(); driver.poll.return_value = True
        sid = hub.start_session(('28011',), driver, expected_tokens=(token,))
        self.assertTrue(hub.lease_current(sid, token))
        self.assertEqual(hub.snapshot()[0].lifecycle, 'active')
        identities.pop(28011); clients['28011'].info = None
        hub.tick()
        driver.poll.assert_not_called(); driver.close.assert_called_once()
        self.assertFalse(hub.lease_current(sid, token))
        self.assertFalse(hub.closed)
        self.assertEqual(hub.snapshot()[1].lifecycle, 'pending-admission')


class TransportTests(unittest.TestCase):
    def test_pin_prevents_reconnection_after_close(self):
        listener = socket.socket()
        listener.bind(('127.0.0.1', 0)); listener.listen(2); listener.settimeout(3)
        p = Pine(str(listener.getsockname()[1]))
        errors = []
        def serve():
            try:
                for _ in range(2):
                    conn, _ = listener.accept()
                    with conn:
                        conn.settimeout(3)
                        self.assertEqual(receive(conn, 8), struct.pack('<I', 8) + bytes((12, 13, 14, 15)))
                        fields = [s.encode() + b'\0' for s in GT3[0]]
                        reply = b'\0' + b''.join(struct.pack('<I', len(s)) + s for s in fields) + struct.pack('<I', 0)
                        conn.sendall(struct.pack('<I', len(reply) + 4) + reply)
            except Exception as exc:
                errors.append(exc)
        t = threading.Thread(target=serve, daemon=True); t.start()
        try:
            self.assertEqual(p.info(), GT3)
            epoch, pid = p.connection_snapshot()
            self.assertIsNone(pid)
            p.pin_connection(epoch); p.close()
            with self.assertRaisesRegex(RuntimeError, 'reconnect forbidden'):
                p.info()
            p.unpin_connection(epoch)
            self.assertEqual(p.info(), GT3)
            self.assertGreater(p.connection_snapshot()[0], epoch)
        finally:
            p.close(); listener.close(); t.join(4)
        self.assertFalse(t.is_alive()); self.assertFalse(errors)

    @unittest.skipUnless(hasattr(socket, 'SO_PEERCRED') and Path('/proc/self/stat').exists(), 'Linux peer credentials required')
    def test_real_unix_peer_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            address = str(Path(tmp) / 'pcsx2.sock')
            listener = socket.socket(socket.AF_UNIX); listener.bind(address); listener.listen(1)
            p = Pine(address)
            try:
                with p._lock:
                    p._connect()
                conn, _ = listener.accept()
                with conn:
                    epoch, pid = p.connection_snapshot()
                    self.assertEqual(pid, os.getpid())
                    self.assertEqual(epoch, 1)
                    self.assertEqual(process_identity(pid), process_identity(os.getpid()))
                    self.assertIsNotNone(process_identity(pid))
            finally:
                p.close(); listener.close()
