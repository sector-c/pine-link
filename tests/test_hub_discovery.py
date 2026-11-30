import contextlib
import io
import os
from pathlib import Path
import socket
import struct
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from hub import cli
from hub.config import read_settings
from hub.discovery import normalize_endpoint, resolve_endpoint
from hub.manager import HubManager
from pine_config import parse_args
from pine_sol import receive
from protocol_registry import scan

GT3 = (('pbpx-95503', '8aa991b0', '1.10'), 0)
TC3 = (('slus-20645', '7290669c', '1.00'), 0)
ROOT = Path(__file__).resolve().parents[1]


class Client:
    def __init__(self, endpoint):
        self.endpoint = endpoint
        self.info = None
        self.probes = 0
        self.closes = 0

    def probe(self):
        self.probes += 1
        return self.info

    def close(self):
        self.closes += 1


class SettingsTests(unittest.TestCase):
    def test_default_slots_and_explicit_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'hub.ini'
            self.assertEqual(read_settings(path).endpoints, tuple(str(i) for i in range(28011, 28019)))
            path.write_text('[PiNE.HUB]\nnode_1 = unix-dir:vm1/run\nnode_2 = vm2/pcsx2.sock\nnode_3 =\n'
                            'scan_interval = 2\nretry_initial = 3\nretry_max = 9\nprotocol_dir = games\n')
            s = read_settings(path)
            self.assertEqual(s.endpoints[:2], ('unix-dir:' + str(path.parent / 'vm1/run'), str(path.parent / 'vm2/pcsx2.sock')))
            self.assertEqual(len(s.endpoints), 7)
            self.assertEqual((s.interval, s.retry_initial, s.retry_max), (2, 3, 9))
            self.assertEqual(s.protocol_dir, path.parent / 'games')
            s = read_settings(path, endpoints=('29001',), interval=.1, retry_initial=.2)
            self.assertEqual(s.endpoints, ('29001',))
            self.assertEqual((s.interval, s.retry_initial), (.1, .2))

    def test_legacy_config_ignores_hub_slots(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'hub.ini'
            path.write_text('[PiNE.LINK]\npine_slot = 29011\nsecond_pine_slot = 29012\n'
                            '[PiNE.HUB]\nnode_1 = 28011\nnode_2 = 28012\n')
            args = parse_args([], default_config=path)
            self.assertEqual((args.a, args.b), ('29011', '29012'))
            args = parse_args(['28017', '28018'], default_config=path)
            self.assertEqual((args.a, args.b), ('28017', '28018'))

    def test_invalid_settings_and_no_ipc_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'hub.ini'
            for contents in ('[PiNE.HUB]\nnode_1 = 028012\n', '[PiNE.HUB]\nretry_initial = 0\n',
                             '[PiNE.HUB]\nretry_max = nan\n', '[PiNE.HUB]\nunknown = 1\n'):
                path.write_text(contents)
                with self.assertRaises(ValueError):
                    read_settings(path)
            path.write_text('[PiNE.HUB]\nnode_1 = 28011\n')
            with patch.object(cli, 'HubManager') as hub, contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(['--config', str(path), '--check-config']), 0)
                hub.assert_not_called()


class DiscoveryTests(unittest.TestCase):
    def test_eight_distinct_endpoints_with_same_game_are_not_duplicates(self):
        def factory(ep):
            client = Client(ep)
            client.info = GT3
            return client
        hub = HubManager(tuple(str(i) for i in range(28011, 28019)),
                         client_factory=factory, probe=Client.probe,
                         registry_provider=lambda: scan(ROOT / 'protocols'))
        self.addCleanup(hub.close)
        hub.tick()
        self.assertEqual(len(hub.snapshot()), 8)
        self.assertTrue(all(n.match == 'managed-only' and n.generation == 1
                            and not n.discovery_issue for n in hub.snapshot()))

    def test_backoff_is_per_slot_capped_and_resets(self):
        now = [0.0]
        clients = {}
        def factory(ep):
            clients[ep] = Client(ep)
            return clients[ep]
        hub = HubManager(('28011', '28012'), client_factory=factory, probe=Client.probe,
                         clock=lambda: now[0], retry_initial=1, retry_max=4)
        self.addCleanup(hub.close)
        clients['28012'].info = GT3
        for t in (0, .5, 1, 2, 3, 4, 7, 8, 11):
            now[0] = t
            hub.tick()
        self.assertEqual(clients['28011'].probes, 5)
        self.assertEqual(clients['28012'].probes, 9)
        self.assertEqual(hub.snapshot()[0].retry_at, 15)
        clients['28011'].info = GT3
        now[0] = 15
        hub.tick()
        self.assertEqual(hub.snapshot()[0].retry_at, 0)
        clients['28011'].info = None
        now[0] = 16
        hub.tick()
        self.assertEqual(hub.snapshot()[0].retry_at, 17)

    def test_registry_match_exact_revision_and_refresh_without_reconnect(self):
        registry = [scan(ROOT / 'protocols')]
        self.assertIn(GT3[0], registry[0].entries)
        self.assertIn(TC3[0], registry[0].entries)
        client = Client('28011')
        hub = HubManager(('28011',), client_factory=lambda _: client, probe=Client.probe,
                         registry_provider=lambda: registry[0])
        self.addCleanup(hub.close)
        client.info = GT3
        hub.tick()
        self.assertEqual(hub.snapshot()[0].match, 'managed-only')
        self.assertEqual(hub.snapshot()[0].protocol_id, 'polyphony.gt3.usa.1.10')
        client.info = (('pbpx-95503', '00000000', '1.10'), 0)
        hub.tick()
        self.assertEqual(hub.snapshot()[0].match, 'unmatched')
        client.info = TC3
        hub.tick()
        self.assertEqual(hub.snapshot()[0].match, 'recognized')
        generation = hub.snapshot()[0].generation
        registry[0] = SimpleNamespace(entries={}, issues=('conflicting profile',))
        hub.tick()
        self.assertEqual(hub.snapshot()[0].match, 'unmatched')
        self.assertEqual(hub.snapshot()[0].generation, generation)
        self.assertIn('registry_issues', [e.kind for e in hub.drain_events()])

    @unittest.skipUnless(os.name == 'posix' and hasattr(socket, 'AF_UNIX'), 'POSIX Unix sockets required')
    def test_directory_ambiguity_and_alias_no_duplicate_connection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / 'pcsx2.sock'
            second = root / 'pcsx2.sock.28012'
            a, b = socket.socket(socket.AF_UNIX), socket.socket(socket.AF_UNIX)
            try:
                a.bind(str(first))
                b.bind(str(second))
                slot = normalize_endpoint('unix-dir:' + tmp)
                with self.assertRaisesRegex(ValueError, 'ambiguous'):
                    resolve_endpoint(slot)
                b.close(); second.unlink()
                (root / 'pcsx2.sock.fake').touch()
                (root / 'pcsx2.sock.alias').symlink_to(first)
                self.assertEqual(resolve_endpoint(slot).address, str(first))
                calls = []
                def probe(client):
                    calls.append(client.endpoint)
                    return GT3
                hub = HubManager((slot, str(first)), client_factory=Client, probe=probe)
                try:
                    hub.tick()
                    self.assertEqual(calls, [str(first)])
                    self.assertEqual(hub.snapshot()[1].discovery_issue, 'duplicate local endpoint')
                    driver = Mock(); driver.poll.return_value = True
                    hub.start_session((slot,), driver)
                    hub.tick()
                    self.assertEqual(calls, [str(first)])
                finally:
                    hub.close()
            finally:
                a.close(); b.close()

    @unittest.skipUnless(os.name == 'posix' and hasattr(socket, 'AF_UNIX'), 'POSIX Unix sockets required')
    def test_real_unix_arrival_departure_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hub = HubManager(('unix-dir:' + tmp,), registry_provider=lambda: scan(ROOT / 'protocols'))
            try:
                hub.tick()
                self.assertEqual(hub.snapshot()[0].state, 'offline')
                for generation, suffix in enumerate(('', '.28015'), 1):
                    path = root / ('pcsx2.sock' + suffix)
                    listener = socket.socket(socket.AF_UNIX)
                    listener.bind(str(path)); listener.listen(1); listener.settimeout(3)
                    errors = []
                    def server():
                        try:
                            conn, _ = listener.accept()
                            with conn:
                                conn.settimeout(3)
                                if receive(conn, 8) != struct.pack('<I', 8) + bytes((12, 13, 14, 15)):
                                    raise AssertionError('not a metadata-only probe')
                                fields = [s.encode() + b'\0' for s in GT3[0]]
                                reply = b'\0' + b''.join(struct.pack('<I', len(s)) + s for s in fields) + struct.pack('<I', 0)
                                conn.sendall(struct.pack('<I', len(reply) + 4) + reply)
                        except Exception as exc:
                            errors.append(exc)
                    worker = threading.Thread(target=server, daemon=True); worker.start()
                    try:
                        hub.tick()
                        state = hub.snapshot()[0]
                        self.assertEqual((state.info, state.generation, state.address, state.match),
                                         (GT3, generation, str(path), 'managed-only'))
                        worker.join(4)
                        self.assertFalse(worker.is_alive())
                        self.assertFalse(errors)
                    finally:
                        listener.close(); path.unlink()
                    hub.tick()
                    self.assertEqual(hub.snapshot()[0].state, 'offline')
                    self.assertFalse(hub.closed)
            finally:
                hub.close()
