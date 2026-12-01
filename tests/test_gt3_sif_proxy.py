"""SIF transaction core against the already compiled C HostFS peer and RpcBus.

These tests do NOT run inside a loadable IOP IRX or real GT3 SIF thread.
"""
import ctypes
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from adapters.gt3.hostfs_rpc import HostFsRpcSession
from engines.ee_rpc_relay import PFIM, PFIS, STATUS, MESSAGE, FRAME, REPLY, selector
from tests.test_gt3_ioman_bridge import Guest, RealCFileBridgeTests

ROOT = Path(__file__).resolve().parents[1]
CB1 = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p)
CB2 = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint)
EVENT = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint)

class Ops(ctypes.Structure):
    _fields_ = [('connected', CB1), ('send', CB2), ('poll', CB1),
                ('receive', CB2), ('event', EVENT), ('bridge', ctypes.c_void_p),
                ('event_ctx', ctypes.c_void_p)]

class Peer:
    def __init__(self, dll, guest):
        self.dll, self.guest = dll, guest
        self.state = ctypes.create_string_buffer(dll.gt3_proxy_sizeof())
        self.events = []
        self.callbacks = (
            CB1(lambda _ctx: int(guest.connected)),
            CB2(lambda _ctx, ptr, size: guest.data(ctypes.string_at(ptr,size))),
            CB1(lambda _ctx: guest.tick()),
            CB2(self._receive),
            EVENT(self._event),
        )
        self.ops = Ops(*self.callbacks, ctypes.c_void_p(1), None)
        if dll.gt3_proxy_init(self.state, ctypes.byref(self.ops)) != 0:
            raise RuntimeError('C proxy failed initialization')

    def _receive(self, _ctx, ptr, size):
        n, data = self.guest.receive(size)
        if n > 0:
            ctypes.memmove(ptr, data, n)
        return n

    def _event(self, _ctx, selector_id, ptr, size):
        self.events.append((selector_id, ctypes.string_at(ptr, size)))
        return 0

    def enqueue(self, service, selector_id, data):
        source = ctypes.create_string_buffer(data) if data else None
        return self.dll.gt3_proxy_enqueue(self.state, service, selector_id, source, len(data))

    def complete(self, rid):
        buf = ctypes.create_string_buffer(REPLY)
        n = self.dll.gt3_proxy_complete(self.state, rid, buf, REPLY)
        return n, buf.raw[:n-1] if n > 1 else b''

    def step(self):
        return self.dll.gt3_proxy_step(self.state)

@unittest.skipUnless(shutil.which('clang'), 'clang required')
class OriginalSifProxyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_build = tempfile.TemporaryDirectory()
        out = Path(cls.temp_build.name)/'sif.so'
        subprocess.run([
            'clang','-std=c11','-shared','-fPIC','-O2','-Wall','-Wextra','-Werror',
            str(ROOT/'research/gt3/iop_gt3_rpc_wire.c'),
            str(ROOT/'research/gt3/iop_gt3_sif_proxy.c'),'-o',str(out)
        ], check=True)
        cls.dll = ctypes.CDLL(str(out))
        cls.dll.gt3_proxy_sizeof.restype = ctypes.c_uint
        cls.dll.gt3_proxy_init.argtypes = [ctypes.c_void_p, ctypes.POINTER(Ops)]
        cls.dll.gt3_proxy_enqueue.argtypes = [
            ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
        cls.dll.gt3_proxy_step.argtypes = [ctypes.c_void_p]
        cls.dll.gt3_proxy_complete.argtypes = [
            ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
        cls.dll.gt3_proxy_set_poll_limit.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        RealCFileBridgeTests.setUpClass()

    @classmethod
    def tearDownClass(cls):
        RealCFileBridgeTests.tearDownClass()
        cls.temp_build.cleanup()

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.paths = [Path(self.td.name)/'a', Path(self.td.name)/'b']
        for p in self.paths:
            p.mkdir()
        self.host = HostFsRpcSession(self.paths, (b'PINE0001', b'PINE0002'))
        self.addCleanup(self.host.close)
        self.guests = [Guest(RealCFileBridgeTests.dll, path) for path in self.paths]
        self.addCleanup(lambda: [guest.close() for guest in self.guests])
        self.peers = [Peer(self.dll, guest) for guest in self.guests]

    def tick(self, count=45):
        for _ in range(count):
            self.assertTrue(self.host.tick(), self.host.fault)
            for peer in self.peers:
                self.assertGreaterEqual(peer.step(), 0)

    def connected(self):
        # The C guest exists first; Python host accepts its ready record later.
        self.assertTrue(all(not g.connected for g in self.guests))
        self.tick()
        self.assertTrue(all(g.connected for g in self.guests))
        for p in self.peers:
            self.assertTrue(any(sel == STATUS and len(data) == 76 for sel, data in p.events))

    def test_late_host_and_real_pfwe_status(self):
        self.connected()

    def test_no_early_original_rpc_success(self):
        self.assertEqual(self.peers[0].enqueue(PFIM, 0, b'abcdefgh'), -1)

    def test_pfim_with_real_peer_message_delivery(self):
        self.connected()
        rid = self.peers[0].enqueue(PFIM, 0, b'abcdefgh')
        self.assertGreater(rid, 0)
        self.assertEqual(self.peers[0].complete(rid)[0], 0)
        self.tick()
        self.assertEqual(self.peers[0].complete(rid)[0], 1)
        self.assertTrue(any(sel == MESSAGE and data[4:] == b'abcdefgh'
                            for sel, data in self.peers[1].events))

    def test_pfis_full_reply_not_fabricated(self):
        self.connected()
        for p in self.peers:
            self.assertGreater(p.enqueue(PFIM, 0xc8000000, b''), 0)
        self.tick()
        for p in self.peers:
            self.assertEqual(p.complete(1)[0], 1)
        for i,p in enumerate(self.peers):
            self.assertEqual(p.enqueue(PFIS, selector(0,1), bytes([0x50+i])*FRAME), 2)
        self.tick()
        for p in self.peers:
            self.assertEqual(len(p.complete(2)[1]), REPLY)
        for i,p in enumerate(self.peers):
            self.assertEqual(p.enqueue(PFIS, selector(1,2), bytes([0x60+i])*FRAME), 3)
        self.tick(70)
        for p in self.peers:
            self.assertEqual(len(p.complete(3)[1]), REPLY)

    def test_timeout_is_terminal_not_silent_success(self):
        self.connected()
        p = self.peers[0]
        self.assertEqual(self.dll.gt3_proxy_set_poll_limit(p.state, 3), 0)
        rid = p.enqueue(PFIM, 0, b'abcdefgh')
        self.assertGreater(rid, 0)
        for _ in range(4):
            code = p.step()
        self.assertEqual(code, -1)
        self.assertEqual(p.complete(rid)[0], -1)
        self.assertEqual(p.enqueue(PFIM, 0, b'abcdefgh'), -1)

if __name__=='__main__':
    unittest.main()
