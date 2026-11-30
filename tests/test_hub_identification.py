"""PH-04B: exercise the original arcade detector through the shared hub."""
import socket
import struct
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import arcade_profiles as arcade
from hub.arbitration import ProtocolChoice
from hub.manager import HubManager
from tests.hub_synthetic_backend import SyntheticHubBackend
from pine_sol import receive
from protocol_registry import scan

ROOT = Path(__file__).resolve().parents[1]
META = ('nm00021', '00000000', '')
GT3 = (('pbpx-95503', '8aa991b0', '1.10'), 0)
EX, JP = arcade.EX, arcade.JP


class Client:
    def __init__(self, endpoint):
        self.endpoint = endpoint
        self.metadata = None
        self.memory = {}
        self.reads = []
        self.closes = 0

    def load(self, profile):
        self.metadata = (META, 0)
        self.memory = {arcade.ee_address(a): w for a, w in profile.signatures}

    def info(self):
        return self.metadata

    def read(self, address):
        self.reads.append(address)
        return self.memory.get(address, 0)

    def write_words(self, _):
        raise AssertionError('discovery must not write')

    def close(self):
        self.closes += 1


class IdentificationTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.registry = scan(ROOT / 'protocols')
        self.clients = {}
        def factory(name):
            self.clients[name] = Client(name)
            return self.clients[name]
        self.hub = HubManager(('28011', '28012', '28013'), client_factory=factory, backend=SyntheticHubBackend(),
                              clock=lambda: self.now, registry_provider=lambda: self.registry)
        self.addCleanup(self.hub.close)
        self.a, self.b, self.c = self.clients.values()

    def selected(self):
        return self.hub.protocol_snapshot().selected

    def test_same_metadata_distinct_revisions_and_no_retail_reads(self):
        self.a.load(EX); self.b.load(JP); self.c.metadata = GT3
        with patch.object(arcade, 'identify', wraps=arcade.identify) as identify:
            self.hub.tick()
            self.assertEqual(identify.call_count, 2)
        a, b, c = self.hub.snapshot()
        self.assertEqual(a.info, b.info)
        self.assertNotEqual(a.observed_identity, b.observed_identity)
        self.assertEqual(self.selected(), ProtocolChoice.from_arcade(EX))
        self.assertEqual([n.protocol_relation for n in (a,b,c)],
                         ['selected', 'different-game', 'different-game'])
        self.assertEqual((a.match, b.match), ('observation-only', 'observation-only'))
        self.assertTrue(self.selected().observation_only)
        self.assertEqual(self.selected().nodes, 2)
        self.assertEqual(self.c.reads, [])
        self.assertEqual(set(self.a.reads) - {arcade.ee_address(x) for p in (EX, JP) for x,_ in p.signatures}, set())

    def test_reset_suppresses_ex_not_jp(self):
        self.a.load(EX); self.b.load(JP); self.hub.tick()
        self.assertTrue(self.hub.reset_protocol())
        self.assertEqual(self.hub.protocol_snapshot().suppressed_identity, ProtocolChoice.from_arcade(EX).identity)
        self.hub.tick()
        self.assertEqual(self.selected().id, JP.id)
        self.assertFalse(self.hub.closed)
        self.hub.request_protocol_reset(); self.hub.tick()
        self.assertEqual(self.selected().id, EX.id)

    def test_release_grace_not_held_by_other_cobra_revision(self):
        self.a.load(EX); self.b.load(JP); self.hub.tick()
        self.a.metadata = None; self.hub.tick()
        self.now = 4; self.hub.tick(); self.assertEqual(self.selected().id, EX.id)
        self.a.load(EX); self.hub.tick()
        self.assertIsNone(self.hub.protocol_snapshot().empty_since)
        self.a.metadata = None; self.hub.tick()
        self.now = 9; self.hub.tick(); self.assertEqual(self.selected().id, JP.id)

    def test_revision_change_and_fingerprint_loss_invalidate_generation(self):
        self.a.load(EX); self.hub.tick(); ex = self.hub.snapshot()[0]
        self.a.load(JP); self.hub.tick(); jp = self.hub.snapshot()[0]
        self.assertEqual(ex.info, jp.info)
        self.assertGreater(jp.generation, ex.generation)
        self.assertNotEqual(jp.token, ex.token)
        self.a.memory.clear(); self.hub.tick(); unknown = self.hub.snapshot()[0]
        self.assertIsNone(unknown.observed_identity)
        self.assertEqual(unknown.lifecycle, 'waiting-fingerprint')
        self.assertGreater(unknown.generation, jp.generation)
        self.a.load(JP); self.hub.tick(); self.assertGreater(self.hub.snapshot()[0].generation, unknown.generation)
        self.now = 5; self.hub.tick(); self.assertEqual(self.selected().id, JP.id)

    def test_unknown_and_ambiguous_reserved_namespace_no_retail_fallback(self):
        self.a.load(EX); self.a.memory.clear()
        # Even a supplied metadata-only registry entry cannot bypass arcade detection.
        self.registry = SimpleNamespace(entries={META: self.registry.entries[GT3[0]]}, issues=())
        self.hub.tick(); self.assertIsNone(self.selected())
        self.assertEqual(self.hub.snapshot()[0].match, 'fingerprint-pending')
        self.a.load(EX)
        with patch.object(arcade, 'PROFILES', (EX, EX)):
            self.hub.tick(); self.assertIsNone(self.selected())
        self.a.metadata = (('nm00099','0',''), 0); self.a.reads.clear()
        self.hub.tick(); self.assertIsNone(self.selected()); self.assertEqual(self.a.reads, [])
        self.a.load(EX); self.hub.tick(); self.assertEqual(self.selected().id, EX.id)

    def test_metadata_race_and_transitional_vm_fail_closed(self):
        self.a.load(EX)
        with patch.object(self.a, 'info', side_effect=[(META, 0), (META, 0), (META, 1)]):
            self.hub.tick()
        self.assertIsNone(self.selected())
        self.assertIn('changed', self.hub.snapshot()[0].identification_issue)
        self.a.metadata = (META, 2); self.a.reads.clear(); self.hub.tick()
        self.assertIsNone(self.selected()); self.assertEqual(self.a.reads, [])
        self.a.metadata = (META, 1); self.hub.tick(); self.assertEqual(self.selected().id, EX.id)

    def test_retail_lock_exclusion_and_cleanup_gate_preserved(self):
        self.a.metadata = GT3; self.hub.tick()
        self.b.load(EX); self.hub.tick(); self.assertEqual(self.selected().identity, GT3[0])
        with self.assertRaisesRegex(ValueError, 'does not match'):
            self.hub.start_session(('28011','28012'), Mock())
        driver = Mock(); driver.close.side_effect = RuntimeError('unconfirmed')
        self.hub.start_session(('28011',), driver)
        self.assertFalse(self.hub.reset_protocol()); self.hub.tick()
        self.assertTrue(self.hub.protocol_snapshot().blocked)
        self.assertEqual(self.selected().identity, GT3[0])

    def test_arcade_leases_require_later_explicit_admission(self):
        self.a.load(EX); self.b.load(JP); self.c.load(EX); self.hub.tick()
        driver = Mock()
        with self.assertRaisesRegex(ValueError, 'does not match'):
            self.hub.start_session(('28011','28012'), driver)
        with self.assertRaisesRegex(ValueError, 'observation-only'):
            self.hub.start_session(('28011','28013'), driver)
        driver.poll.assert_not_called(); driver.close.assert_not_called()
        self.assertTrue(all(not n.session for n in self.hub.snapshot()))

    def test_builtin_arcade_identification_independent_of_retail_registry(self):
        self.registry = None
        self.a.load(JP); self.hub.tick()
        self.assertEqual(self.selected().id, JP.id)
        self.assertEqual(self.hub.snapshot()[0].engine, JP.observer_engine)


class TransportTest(unittest.TestCase):
    def test_real_local_pine_fingerprints_and_reset_read_only(self):
        listeners, workers, errors, ports, commands = [], [], [], [], []
        def serve(listener, profile):
            memory = {arcade.ee_address(a): w for a,w in profile.signatures}
            try:
                conn, _ = listener.accept()
                with conn:
                    conn.settimeout(3)
                    while True:
                        try:
                            n = struct.unpack('<I', receive(conn, 4))[0]
                        except EOFError:
                            break
                        raw = receive(conn, n-4)
                        commands.append(raw[0])
                        if raw == bytes((12,13,14,15)):
                            fields = [s.encode()+b'\0' for s in META]
                            payload = b''.join(struct.pack('<I',len(s))+s for s in fields)+struct.pack('<I',0)
                        elif len(raw) == 5 and raw[0] == 2:
                            payload = struct.pack('<I', memory.get(struct.unpack_from('<I',raw,1)[0],0))
                        else:
                            raise AssertionError('unexpected PINE command')
                        conn.sendall(struct.pack('<I',len(payload)+5)+b'\0'+payload)
            except Exception as exc:
                errors.append(exc)
        for profile in (EX, JP):
            listener = socket.socket(); listeners.append(listener)
            listener.bind(('127.0.0.1',0)); listener.listen(1); listener.settimeout(3)
            ports.append(str(listener.getsockname()[1]))
            worker = threading.Thread(target=serve,args=(listener,profile),daemon=True)
            worker.start(); workers.append(worker)
        hub = HubManager(ports, registry_provider=lambda: scan(ROOT/'protocols'))
        try:
            hub.tick(); self.assertEqual(hub.protocol_snapshot().selected.id, EX.id)
            hub.request_protocol_reset(); hub.tick()
            self.assertEqual(hub.protocol_snapshot().selected.id, JP.id)
            self.assertTrue(all(n.connection_epoch == 1 for n in hub.snapshot()))
            self.assertFalse(hub.closed)
        finally:
            hub.close()
            for listener in listeners: listener.close()
            for worker in workers: worker.join(4)
        self.assertFalse(errors); self.assertTrue(all(not w.is_alive() for w in workers))
        self.assertEqual(set(commands), {2,12})
