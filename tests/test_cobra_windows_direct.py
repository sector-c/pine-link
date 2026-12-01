"""Synthetic DA05 tests, plus a native Windows TCP/process-handle smoke test."""
import subprocess
import sys
import unittest
from contextlib import ExitStack
from unittest.mock import Mock, patch

from adapters.cobra.windows_direct import WindowsReadOnlyPeer, check_windows_pair
from pine_sol import Pine
from platforms.process import ProcessIdentity
from platforms.windows import WindowsBackend
from tests.test_cobra_direct import Clock, Startup


class Client:
    def __init__(self, endpoint, backend):
        self.endpoint = endpoint
        self.identity = ProcessIdentity(int(endpoint), 1, 'windows-filetime')
        self.epoch = 1
        self.pinned = False
        self.closed = False
        self.calls = []
        self.owned = False

    def info(self): return ('nm00021', '00000000', ''), 0
    def connection_process_snapshot(self): return self.epoch, self.identity, self.owned
    def pin_connection(self, epoch): self.pinned = True
    def connection_is_pinned(self, epoch): return self.pinned and epoch == self.epoch
    def read(self, address): return 0
    def block(self, address, size): return bytes(size)
    def call(self, command): self.calls.append(command); return bytes(4)
    def close(self): self.closed = True


class WindowsDirectTests(unittest.TestCase):
    def setUp(self):
        self.backend = WindowsBackend()
        self.clients = []
        self.watches = []
        self.clock = Clock()
        self.backend.watch_process = self.watch

    def watch(self, pid, *, expected):
        watch = Mock()
        watch.current.return_value = expected
        self.watches.append(watch)
        return watch

    def factory(self, endpoint, backend):
        client = Client(endpoint, backend)
        self.clients.append(client)
        return client

    def check(self, endpoints=('28011','28012'), startup=Startup, factory=None):
        return check_windows_pair(endpoints, 2, backend=self.backend,
                                  client_factory=factory or self.factory, startup_factory=startup,
                                  clock=self.clock, sleep=self.clock.sleep)

    def assert_closed(self):
        self.assertTrue(all(c.closed for c in self.clients))
        for watch in self.watches:
            watch.close.assert_called_once_with()

    def test_check_and_timing_close_both_watches_and_clients(self):
        result = self.check()
        self.assertTrue(result['check_only'])
        self.assertEqual(result['revision'], 'cobra.ex')
        self.assertEqual([r['endpoint'] for r in result['peer_check_timing']], ['28011','28012'])
        self.assertTrue(all(r['checks'] > 0 for r in result['peer_check_timing']))
        self.assertEqual([c.calls for c in self.clients], [[bytes([2,0,0,0,0])]]*2)
        self.assert_closed()

    def test_reject_duplicate_alias_remote_and_out_of_range(self):
        for pair in [('28011','028011'), ('localhost:28011','28012'), ('0','28012'), ('65536','28012')]:
            with self.subTest(pair=pair), self.assertRaises(ValueError): self.check(pair)
        self.assertFalse(self.clients or self.watches)

    def test_same_process_generation_rejected_before_pin(self):
        def factory(name, backend):
            client = self.factory(name, backend)
            client.identity = ProcessIdentity(42, 1, 'windows-filetime')
            return client
        with self.assertRaisesRegex(ValueError, 'distinct Windows'): self.check(factory=factory)
        self.assertFalse(self.watches)
        self.assert_closed()

    def test_pre_pin_missing_evidence_retries(self):
        def factory(name, backend):
            client = self.factory(name, backend)
            if self.clock.now < .2:
                client.identity = None
            return client
        self.assertTrue(self.check(factory=factory)['check_only'])
        self.assertGreaterEqual(self.clock.now, .2)
        self.assertEqual(len(self.watches), 2)
        self.assertTrue(all(not c.pinned for c in self.clients[:-2]))
        self.assert_closed()

    def test_missing_evidence_times_out_without_pins(self):
        def factory(name, backend):
            client = self.factory(name, backend)
            client.identity = None
            return client
        with self.assertRaisesRegex(RuntimeError, 'acquisition timeout'): self.check(factory=factory)
        self.assertFalse(self.watches)
        self.assert_closed()

    def test_second_watch_failure_releases_first_and_connections(self):
        def watch(pid, *, expected):
            return None if pid == 28012 else self.watch(pid, expected=expected)
        self.backend.watch_process = watch
        with self.assertRaisesRegex(RuntimeError, 'watch unavailable'): self.check()
        self.assertEqual(len(self.watches), 1)
        self.assert_closed()

    def test_post_pin_epoch_or_generation_change_never_retries(self):
        for field in ('epoch','identity','owned'):
            with self.subTest(field=field):
                outer = self
                class Broken(Startup):
                    def initialize(self, *args, health, **kwargs):
                        setattr(outer.clients[-1], field, {'epoch': 2, 'identity': None, 'owned': True}[field])
                        health()
                before = len(self.clients)
                with self.assertRaisesRegex(RuntimeError, 'generation changed'): self.check(startup=Broken)
                self.assertEqual(len(self.clients)-before, 2)
        self.assert_closed()

    def test_dead_retained_handle_rejects_before_read(self):
        peer = WindowsReadOnlyPeer(self.factory('28011',self.backend),self.backend)
        self.addCleanup(peer.close_watch)
        peer.pin(); peer.watch.current.return_value = None
        with self.assertRaisesRegex(RuntimeError, 'generation changed'): peer.call(bytes([2,0,0,0,0]))
        self.assertFalse(peer.client.calls)

    def test_raw_write_and_startup_callback_are_rejected(self):
        peer = WindowsReadOnlyPeer(self.factory('28011',self.backend),self.backend)
        self.addCleanup(peer.close_watch)
        peer.pin()
        with self.assertRaisesRegex(RuntimeError,'only read'): peer.call(bytes([6])+bytes(8))
        self.assertFalse(peer.client.calls)
        class Bad(Startup):
            def initialize(self, *args, before_write, **kwargs): before_write()
        with self.assertRaisesRegex(RuntimeError,'cannot initialize'): self.check(startup=Bad)
        self.assertTrue(all(c.closed for c in self.clients[1:]))

    def test_non_observation_backend_rejected(self):
        self.backend.observation_only = False
        with self.assertRaisesRegex(ValueError, 'read-only Windows backend'): self.check()
        self.assertFalse(self.clients or self.watches)

    def test_owned_peer_rejected(self):
        def factory(name, backend):
            client = self.factory(name, backend); client.owned = True; return client
        with self.assertRaisesRegex(RuntimeError, 'non-owning'): self.check(factory=factory)
        self.assertFalse(self.watches)
        self.assert_closed()

    def test_acquisition_and_readiness_share_deadline(self):
        outer = self
        class Slow(Startup):
            def initialize(self, *args, health, **kwargs):
                outer.clock.sleep(2); health()
        with self.assertRaisesRegex(RuntimeError,'readiness timeout'): self.check(startup=Slow)
        self.assert_closed()

    def test_keyboard_interrupt_releases_all_resources(self):
        class Cancel(Startup):
            def initialize(self, *args, **kwargs): raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt): self.check(startup=Cancel)
        self.assert_closed()


# Native CI fixture: two harmless TCP servers, not game emulators. Only the
# metadata and read-only protocol operations used by the synthetic Startup.
SERVER = r'''
import socket, struct, sys
s=socket.socket(); s.bind(('127.0.0.1',0)); s.listen()
print(s.getsockname()[1],flush=True)
c,_=s.accept(); c.settimeout(15)
def recv(n):
    b=bytearray()
    while len(b)<n:
        x=c.recv(n-len(b))
        if not x: raise EOFError
        b.extend(x)
    return bytes(b)
try:
    while True:
        n,=struct.unpack('<I',recv(4)); cmd=recv(n-4)
        if cmd==b'\x0c\x0d\x0e\x0f':
            payload=b''.join(struct.pack('<I',len(x)+1)+x+b'\0' for x in (b'nm00021',b'00000000',b''))+bytes(4)
        elif cmd and len(cmd)%5==0 and all(cmd[i]==2 for i in range(0,len(cmd),5)):
            payload=bytes(4*(len(cmd)//5))
        else: raise AssertionError('unexpected operation')
        c.sendall(struct.pack('<I',len(payload)+5)+b'\0'+payload)
except EOFError: pass
finally: c.close(); s.close()
print('closed',flush=True)
sys.stdin.readline()
'''


class SocketFixtureTests(unittest.TestCase):
    def run_pair(self, *, native):
        with ExitStack() as stack:
            children=[]; ports=[]
            for _ in range(2):
                child=subprocess.Popen([sys.executable,'-u','-c',SERVER],stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE,text=True)
                def cleanup(p=child):
                    if p.poll() is None: p.terminate()
                    p.wait(timeout=5); p.stdin.close(); p.stdout.close()
                stack.callback(cleanup)
                children.append(child); ports.append(child.stdout.readline().strip())
            class NativeStartup(Startup):
                def initialize(self,*args,**kwargs):
                    self_ids=tuple(p.identity.pid for p in self.peers)
                    if self_ids != tuple(p.pid for p in children): raise AssertionError('wrong native peers')
                    return super().initialize(*args,**kwargs)
            backend = WindowsBackend()
            if not native:
                # Actual TCP/PINE frames, but NOT real Windows process evidence.
                by_port = {int(port): ProcessIdentity(child.pid, 1, 'synthetic')
                           for child, port in zip(children, ports)}
                backend.peer_process_evidence = lambda sock: (by_port[sock.getpeername()[1]], False)
                def watch(pid, *, expected):
                    result = Mock(); result.current.return_value = expected
                    return result
                backend.watch_process = watch
            result=check_windows_pair(ports,15,backend=backend,client_factory=Pine,startup_factory=NativeStartup)
            self.assertTrue(result['check_only'])
            for child in children:
                self.assertIsNone(child.poll())
                self.assertEqual(child.stdout.readline().strip(),'closed')
                child.stdin.write('\n'); child.stdin.flush()
                self.assertEqual(child.wait(timeout=5),0)


    def test_real_tcp_with_synthetic_generation_evidence(self):
        self.run_pair(native=False)

    @unittest.skipUnless(sys.platform == 'win32', 'requires native Windows')
    def test_native_loopback_peer_and_process_watch(self):
        self.run_pair(native=True)


if __name__ == '__main__': unittest.main()
