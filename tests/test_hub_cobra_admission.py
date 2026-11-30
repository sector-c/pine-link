"""Cobra admission through the real PH-04B hub; no emulator required."""
import socket
import subprocess
import sys
import time
import struct
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock

from arcade_profiles import EX, JP, ee_address
from hub.cobra_admission import CobraAdmission
from hub.manager import HubManager
from hub.node import ProcessIdentity
from pine_sol import Pine
from tests.test_cobra_managed import Proc

META = ('nm00021', '00000000', '')
GT3 = ('pbpx-95503', '8aa991b0', '1.10')


class Client:
    def __init__(self, endpoint, process, profile, role):
        self.endpoint, self.process = endpoint, process
        self.profile, self.role = profile, role
        self.epoch, self.connected, self.pinned = 1, False, None
        self.commands = []
        self.status = 0
        self.fail_close = False

    def info(self):
        if self.process.poll() is not None:
            return None
        if self.pinned is not None and not self.connected:
            raise RuntimeError('pinned connection lost')
        self.connected = True
        return (META if self.profile is not None else GT3, self.status)

    def read(self, address):
        if self.profile is None:
            raise AssertionError('retail fingerprint read')
        if address == ee_address(self.profile.selector):
            return self.role
        return {ee_address(a): w for a, w in self.profile.signatures}.get(address, 0)

    def call(self, command):
        self.commands.append(command)
        if command == bytes((12, 13, 14, 15)):
            identity, status = self.info()
            fields = [s.encode() + b'\0' for s in identity]
            return b''.join(struct.pack('<I', len(s)) + s for s in fields) + struct.pack('<I', status)
        if len(command) == 5 and command[0] == 2:
            return struct.pack('<I', self.read(struct.unpack_from('<I', command, 1)[0]))
        raise AssertionError('unexpected PINE write or command')

    def connection_snapshot(self):
        return (self.epoch, self.process.pid) if self.connected else None

    def connection_is_pinned(self, epoch):
        return self.connected and self.epoch == self.pinned == epoch

    def pin_connection(self, epoch):
        assert self.connected and epoch == self.epoch and self.pinned is None
        self.pinned = epoch

    def unpin_connection(self, epoch):
        assert self.pinned == epoch
        self.pinned = None

    def close(self):
        self.connected = False
        if self.fail_close:
            raise OSError('unconfirmed client close')


@unittest.skipUnless(sys.platform.startswith('linux') and hasattr(socket, 'AF_UNIX'),
                     'Linux Unix discovery backend required')
class CobraAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.procs = [Proc(i) for i in (101, 102, 103)]
        self.ids = {p.pid: ProcessIdentity(p.pid, 1, 'boot') for p in self.procs}
        self.clients = {}
        self.paths = []
        for i, p in enumerate(self.procs):
            address = str(self.root / ('pcsx2.sock.' + str(i)))
            listener = socket.socket(socket.AF_UNIX)
            listener.bind(address)
            self.addCleanup(listener.close)
            self.paths.append(address)
            self.clients[address] = Client(address, p, EX if i < 2 else None, 1-i)
        self.a, self.b, self.other = self.clients.values()
        self.hub = HubManager(self.paths, client_factory=self.clients.__getitem__,
                              probe=Client.info, identity_provider=self.identity,
                              registry_provider=lambda: None, protocol_grace=0)
        self.addCleanup(self.hub.close)
        self.entered = threading.Event()
        self.release = threading.Event()
        self.addCleanup(self.release.set)
        self.profiles = []
        self.startups = []
        self.fail_relay = False
        self.admission = CobraAdmission(self.hub, identity_provider=self.identity,
                                        startup=self.startup, relay=self.relay)

    def identity(self, pid):
        return self.ids.get(pid) if any(p.pid == pid and p.poll() is None for p in self.procs) else None

    def startup(self, clients, profile):
        self.profiles.append(profile)
        startup = Mock()
        startup.map.profile = profile
        def initialize(timeout, health, before_write):
            health()
            self.assertEqual(startup.order, (1,0))
            startup.clients = tuple(clients[i] for i in startup.order)
            before_write()
            return {'revision': profile.id, 'cabinet_endpoints': [p.endpoint for p in startup.clients]}
        startup.initialize.side_effect = initialize
        self.startups.append(startup)
        return startup

    def relay(self, clients, *args, **kwargs):
        self.assertEqual(tuple(p.endpoint for p in clients), (self.paths[1], self.paths[0]))
        self.assertTrue(all(p.armed for p in clients))
        self.assertEqual((self.a.pinned, self.b.pinned), (1,1))
        self.entered.set()
        if self.fail_relay:
            raise RuntimeError('relay fault')
        while not self.release.wait(.01):
            clients[0].pair.check()

    def authorize(self):
        for path, p in zip(self.paths[:2], self.procs[:2]):
            self.admission.authorize(path, p, explicitly_disposable=True)

    def arm(self):
        self.admission.arm(self.paths[:2], evidence=self.root/'evidence', seconds=1, startup_timeout=1)

    def start(self):
        self.authorize()
        self.hub.tick()
        self.arm()
        sid = self.admission.advance()
        self.assertIsNotNone(sid)
        self.hub.tick()
        self.assertTrue(self.entered.wait(2))
        return sid

    def finish(self):
        self.release.set()
        self.admission.driver.worker.join(2)
        self.assertFalse(self.admission.driver.worker.is_alive())
        self.hub.tick()
        self.admission.advance()

    def test_discovery_and_generic_lease_remain_read_only(self):
        self.hub.tick()
        self.assertEqual(self.hub.protocol_snapshot().selected.id, EX.id)
        self.assertIsNone(self.admission.advance())
        with self.assertRaisesRegex(ValueError, 'observation-only'):
            self.hub.start_session(self.paths[:2], Mock())
        with self.assertRaisesRegex(ValueError, 'disposable'):
            self.admission.authorize(self.paths[0], self.procs[0])
        with self.assertRaisesRegex(ValueError, 'authorized'):
            self.arm()
        self.assertEqual(self.startups, [])
        self.assertTrue(all(not s.session for s in self.hub.snapshot()))

    def test_ex_and_jp_fingerprint_bound_roles_and_normal_disposal(self):
        self.a.profile = self.b.profile = JP
        sid = self.start()
        self.assertEqual(self.profiles, [JP])
        self.assertEqual([s.session for s in self.hub.snapshot()][:2], [sid,sid])
        self.finish()
        self.assertEqual(self.admission.driver.state, 'finished')
        self.assertFalse(self.admission.driver.failure)
        self.assertEqual(self.admission.driver.exit_codes, [0,0])
        self.assertFalse(self.hub.closed)
        self.assertIsNone(self.other.process.poll())
        self.assertTrue(all(not s.session for s in self.hub.snapshot()))
        self.assertTrue(all(p.pinned is None for p in (self.a,self.b)))

    def test_mixed_revision_and_unverified_process_never_lease(self):
        self.b.profile = JP
        self.authorize(); self.hub.tick(); self.arm()
        self.assertIsNone(self.admission.advance())
        self.assertIsNone(self.admission.driver)
        self.admission.cancel()
        self.b.profile = EX
        self.hub.tick()
        self.arm()
        self.ids[self.procs[1].pid] = ProcessIdentity(self.procs[1].pid, 2, 'boot')
        self.hub.tick()
        self.assertIsNone(self.admission.advance())
        self.assertIsNone(self.admission.armed)
        self.assertIn('invalidated', self.admission.detail)

    def test_duplicate_roles_refuse_pinned_preflight(self):
        self.a.role = self.b.role = 0
        self.authorize(); self.hub.tick(); self.arm()
        with self.assertRaisesRegex(RuntimeError, 'not complementary'):
            self.admission.advance()
        self.assertIsNone(self.admission.armed)
        self.assertTrue(all(p.pinned is None for p in (self.a,self.b)))
        self.assertTrue(all(not s.session for s in self.hub.snapshot()))
        self.assertEqual(self.startups, [])
        self.assertTrue(all(p.poll() is None for p in self.procs))

    def test_selection_reset_invalidates_armed_pair(self):
        self.authorize(); self.hub.tick(); self.arm()
        self.hub.request_protocol_reset(); self.hub.tick()
        self.assertIsNone(self.admission.advance())
        self.assertIsNone(self.admission.armed)
        self.assertEqual(self.startups, [])

    def test_reset_disposes_active_pair_and_keeps_hub_open(self):
        self.start()
        self.hub.request_protocol_reset(); self.hub.tick()
        self.assertIsNone(self.admission.advance())
        self.assertFalse(self.hub.closed)
        self.assertEqual(self.admission.driver.exit_codes, [0,0])
        self.assertEqual(self.admission.driver.state, 'stopped')
        self.assertIsNone(self.other.process.poll())
        self.assertFalse(self.hub.cleanup_failed)

    def test_transport_generation_loss_and_worker_fault_are_not_success(self):
        self.start()
        self.a.connected = False
        self.hub.tick()
        self.assertIn('generation lost', self.admission.driver.failure)
        self.assertEqual(self.admission.driver.exit_codes, [0,0])
        self.assertFalse(self.hub.closed)
        self.assertIsNone(self.other.process.poll())

    def test_worker_fault_disposes_pair(self):
        self.fail_relay = True
        self.start()
        self.finish()
        self.assertIn('relay fault', self.admission.driver.failure)
        self.assertEqual(self.admission.driver.exit_codes, [0,0])
        self.assertFalse(self.hub.cleanup_failed)

    def test_cleanup_failure_quarantines_pair_and_blocks_switch(self):
        self.start()
        self.a.fail_close = True
        self.hub.request_protocol_reset(); self.hub.tick()
        self.assertTrue(self.hub.cleanup_failed)
        self.assertTrue(self.hub.protocol_snapshot().blocked)
        self.assertTrue(all(s.quarantined for s in self.hub.snapshot()[:2]))
        self.assertEqual(self.admission.driver.exit_codes, [0,0])
        self.assertTrue(self.admission.driver.failure)
        self.assertIsNone(self.other.process.poll())
        self.a.fail_close = False


# Read-only synthetic PINE service, one real process/socket per cabinet.
# The child fails if anything other than metadata/read32 reaches the socket.
_STUB = """
import socket, struct, sys
from arcade_profiles import EX, JP, ee_address
from pine_sol import receive
path, revision, role = sys.argv[1:]
profile = {'cobra.ex': EX, 'cobra.jp': JP}[revision]
memory = {ee_address(a): w for a, w in profile.signatures}
memory[ee_address(profile.selector)] = int(role)
with socket.socket(socket.AF_UNIX) as listener:
    listener.bind(path)
    listener.listen(1)
    conn, _ = listener.accept()
    with conn:
        while True:
            try:
                size = struct.unpack('<I', receive(conn, 4))[0]
            except EOFError:
                break
            raw = receive(conn, size - 4)
            if raw == bytes((12, 13, 14, 15)):
                fields = [b'nm00021\\0', b'00000000\\0', b'\\0']
                payload = b''.join(struct.pack('<I', len(s)) + s for s in fields) + struct.pack('<I', 0)
            elif len(raw) == 5 and raw[0] == 2:
                payload = struct.pack('<I', memory.get(struct.unpack_from('<I', raw, 1)[0], 0))
            else:
                raise AssertionError('unexpected command')
            conn.sendall(struct.pack('<I', len(payload) + 5) + b'\\0' + payload)
"""


@unittest.skipUnless(sys.platform.startswith('linux') and hasattr(socket, 'SO_PEERCRED')
                     and Path('/proc/self/stat').exists(), 'Linux process credentials required')
class RealCobraTransportTests(unittest.TestCase):
    def test_owned_processes_pinned_and_disposed_for_both_revisions(self):
        for profile in (EX, JP):
            with self.subTest(revision=profile.id), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                paths = [str(base / ('pcsx2.sock.' + str(i))) for i in range(2)]
                processes, clients = [], {}
                hub = None
                finished = threading.Event()
                def startup_factory(wrapped, profile):
                    startup = Mock()
                    startup.map.profile = profile
                    def initialize(timeout, health, before_write):
                        health()
                        self.assertEqual(startup.order, (1, 0))
                        startup.clients = tuple(wrapped[i] for i in startup.order)
                        self.assertEqual([p.read(ee_address(profile.selector))
                                          for p in startup.clients], [0, 1])
                        before_write()
                        return {'revision': profile.id,
                                'cabinet_endpoints': [p.endpoint for p in startup.clients]}
                    startup.initialize.side_effect = initialize
                    return startup
                def relay(wrapped, *args, **kwargs):
                    for p in wrapped:
                        self.assertTrue(p.armed)
                        self.assertTrue(p.client.connection_is_pinned(p.token.connection_epoch))
                        self.assertEqual(p.info(), (META, 0))
                    finished.set()
                try:
                    for i, path in enumerate(paths):
                        processes.append(subprocess.Popen(
                            [sys.executable, '-S', '-c', _STUB, path, profile.id, str(1-i)],
                            cwd=Path(__file__).resolve().parents[1],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
                    deadline = time.monotonic() + 5
                    while not all(Path(p).is_socket() for p in paths):
                        if any(p.poll() is not None for p in processes) or time.monotonic() >= deadline:
                            self.fail('synthetic cabinet socket startup failed')
                        time.sleep(.01)
                    def factory(path):
                        clients[path] = Pine(path)
                        return clients[path]
                    hub = HubManager(paths, client_factory=factory,
                                     registry_provider=lambda: None, protocol_grace=0)
                    while True:
                        hub.tick()
                        nodes = hub.snapshot()
                        if all(n.process is not None for n in nodes):
                            break
                        if time.monotonic() >= deadline:
                            self.fail('synthetic cabinet discovery failed')
                        time.sleep(.01)
                    self.assertEqual([n.process.pid for n in nodes], [p.pid for p in processes])
                    self.assertEqual(hub.protocol_snapshot().selected.id, profile.id)
                    admission = CobraAdmission(hub, startup=startup_factory, relay=relay)
                    for path, process in zip(paths, processes):
                        admission.authorize(path, process, explicitly_disposable=True)
                    admission.arm(paths, evidence=base/'evidence', seconds=1, startup_timeout=1)
                    sid = admission.advance()
                    self.assertIsNotNone(sid)
                    hub.tick()
                    self.assertTrue(finished.wait(2))
                    admission.driver.worker.join(2)
                    self.assertFalse(admission.driver.worker.is_alive())
                    hub.tick(); admission.advance()
                    self.assertFalse(admission.driver.failure)
                    self.assertEqual(admission.driver.state, 'finished')
                    self.assertTrue(all(p.poll() is not None for p in processes))
                    self.assertTrue(all(c.connection_snapshot() is None for c in clients.values()))
                    self.assertFalse(hub.cleanup_failed)
                    self.assertFalse(hub.closed)
                finally:
                    if hub is not None:
                        hub.close()
                    for p in processes:
                        if p.poll() is None:
                            p.kill()
                        p.wait(timeout=5)
