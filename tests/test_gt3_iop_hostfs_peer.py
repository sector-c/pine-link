"""Independent compiled C IOP-side protocol against the actual Python HostBridge.

Tests a native host build of the same freestanding C compiled for PS2 MIPS-I.
NOT a loaded IRX; no claim of GT3 SIF/PFIM/PFIS compatibility.
"""
import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from adapters.gt3.hostfs_bridge import (
    HostBridge, Mailbox, ensure_mailboxes, TX_NAME, RX_NAME, BridgeRejected,
)

C_SOURCE = Path(__file__).resolve().parents[1]/'research/gt3/iop_hostfs_peer.c'
CFN=ctypes.CFUNCTYPE(ctypes.c_int,ctypes.c_void_p,ctypes.c_uint,ctypes.c_uint,
                     ctypes.POINTER(ctypes.c_uint8),ctypes.c_uint)

class CompiledGuest:
    def __init__(self, dll, media, boot=None):
        self.root=Path(media)
        ensure_mailboxes(self.root)
        self.dll=dll
        self.buf=ctypes.create_string_buffer(dll.gt3_peer_sizeof())
        self.rx_path=self.root/RX_NAME
        self.tx_path=self.root/TX_NAME
        self.r_fd=os.open(self.rx_path,os.O_RDONLY)
        self.w_fd=os.open(self.tx_path,os.O_RDWR)
        self.r_cb=CFN(self._read)
        self.w_cb=CFN(self._write)
        self.nonce=ctypes.create_string_buffer(boot or os.urandom(16),16)
        status=dll.gt3_peer_boot(self.buf,self.r_cb,self.w_cb,None,self.nonce)
        if status != 0: raise RuntimeError('IOP-side C boot rejected')
    def _read(self, ctx, file, offset, dest, count):
        if file not in (0,1): return -1
        data=os.pread(self.w_fd if file == 0 else self.r_fd,count,offset)
        if len(data):ctypes.memmove(dest,data,len(data))
        return len(data)
    def _write(self, ctx, file, offset, source, count):
        if file != 0:return -1
        return os.pwrite(self.w_fd,ctypes.string_at(source,count),offset)
    def tick(self):
        return self.dll.gt3_peer_tick(self.buf)
    def data(self, payload):
        data=ctypes.create_string_buffer(payload)
        return self.dll.gt3_peer_data(self.buf,data,len(payload))
    def close(self):
        os.close(self.r_fd);os.close(self.w_fd)

@unittest.skipUnless(shutil.which('clang') or shutil.which('gcc'), 'C host compiler needed')
class NativeIopProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp=tempfile.TemporaryDirectory()
        cc=shutil.which('clang') or shutil.which('gcc')
        so=Path(cls._tmp.name)/'gt3-iop-peer.so'
        subprocess.run([cc,'-shared','-fPIC','-std=c11','-O2','-Wall','-Wextra',
                        '-Werror',str(C_SOURCE),'-o',str(so)],check=True)
        cls.dll=ctypes.CDLL(str(so))
        cls.dll.gt3_peer_sizeof.restype=ctypes.c_uint
        cls.dll.gt3_wire_slot_bytes.restype=ctypes.c_uint
        cls.dll.gt3_peer_boot.argtypes=[ctypes.c_void_p,CFN,CFN,ctypes.c_void_p,ctypes.c_void_p]
        cls.dll.gt3_peer_boot.restype=ctypes.c_int
        cls.dll.gt3_peer_tick.argtypes=[ctypes.c_void_p]
        cls.dll.gt3_peer_tick.restype=ctypes.c_int
        cls.dll.gt3_peer_data.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_uint]
        cls.dll.gt3_peer_data.restype=ctypes.c_int
    @classmethod
    def tearDownClass(cls): cls._tmp.cleanup()
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.assertEqual(self.dll.gt3_wire_slot_bytes(),1104)
        self.guests=[]
        self.addCleanup(lambda:[g.close() for g in self.guests])
    def guest(self,root=None):
        g=CompiledGuest(self.dll,self.root if root is None else root)
        self.guests.append(g)
        return g
    def handshake(self,host,guest):
        self.assertEqual(host.poll(),'awaiting-ack')
        self.assertEqual(guest.tick(),0)
        self.assertEqual(host.poll(),'connected')
        self.assertEqual(guest.tick(),0)
        self.assertEqual(host.poll(),'connected')
    def test_host_first_guest_second(self):
        host=HostBridge(self.root)
        self.assertEqual(host.poll(),'awaiting-adapter')
        guest=self.guest()
        self.handshake(host,guest)
        host.send(b'pfis-data')
        self.assertEqual(guest.tick(),0)
        host.poll()
        self.assertEqual(guest.data(b'guest-controls'),0)
        host.poll()
        self.assertEqual(host.receive(),(b'guest-controls',))
    def test_guest_first_host_second(self):
        guest=self.guest()
        host=HostBridge(self.root)
        self.handshake(host,guest)
        self.assertNotEqual(host.guest_id,bytes(16))
    def test_host_restart_without_guest_reboot(self):
        guest=self.guest()
        host=HostBridge(self.root)
        self.handshake(host,guest)
        first=host.guest_id
        restarted=HostBridge(self.root)
        self.handshake(restarted,guest)
        self.assertEqual(first,restarted.guest_id)
        self.assertNotEqual(host.host_id,restarted.host_id)
    def test_guest_reset_refreshes_nonce_and_host_handshake(self):
        guest=self.guest()
        host=HostBridge(self.root)
        self.handshake(host,guest)
        previous=host.guest_id
        guest2=self.guest()
        self.assertEqual(host.poll(),'awaiting-ack')
        guest2.tick()
        self.assertEqual(host.poll(),'connected')
        self.assertNotEqual(previous,host.guest_id)
    def test_guest_writes_bounded_data_and_rejects_before_connection(self):
        guest=self.guest()
        self.assertEqual(guest.data(b'no'),-1)
        host=HostBridge(self.root)
        self.handshake(host,guest)
        self.assertEqual(guest.data(b'x'*1025),-1)
        self.assertEqual(guest.data(b'x'*1024),0)
        host.poll()
        self.assertEqual(host.receive(),(b'x'*1024,))
    def test_stale_ready_never_connects_without_new_challenge(self):
        self.guest()
        host=HostBridge(self.root)
        self.assertEqual(host.poll(),'awaiting-ack')
        self.assertNotEqual(host.poll(),'connected')
    def test_bad_guest_nonce_refused_before_file_writes(self):
        out=ctypes.create_string_buffer(self.dll.gt3_peer_sizeof())
        zeros=ctypes.create_string_buffer(16)
        r=CFN(lambda *a:-1);w=CFN(lambda *a:-1)
        self.assertEqual(self.dll.gt3_peer_boot(out,r,w,None,zeros),-1)
    def test_unreadable_tx_history_refuses_guest_boot_without_replay(self):
        out=ctypes.create_string_buffer(self.dll.gt3_peer_sizeof())
        nonce=ctypes.create_string_buffer(os.urandom(16),16)
        writes=[0]
        read=CFN(lambda *a:-1)
        def write(*args):
            writes[0]+=1
            return args[-1]
        writer=CFN(write)
        self.assertEqual(self.dll.gt3_peer_boot(out,read,writer,None,nonce),-1)
        self.assertEqual(writes[0],0)

    def test_nonempty_unrecoverable_guest_history_is_rejected(self):
        ensure_mailboxes(self.root)
        with (self.root/TX_NAME).open('r+b') as f:
            f.seek(0)
            f.write(b'corrupt prior guest state')
        with self.assertRaises(RuntimeError):self.guest()

    def test_disconnected_host_mailbox_cannot_be_silently_accepted(self):
        guest=self.guest()
        os.truncate(self.root/RX_NAME,0)
        self.assertEqual(guest.tick(),-1)

    def test_both_peer_mailboxes_are_independent(self):
        paths=[self.root/'a',self.root/'b']
        for p in paths:p.mkdir()
        hosts=[HostBridge(p) for p in paths]
        guests=[self.guest(p) for p in paths]
        for h,g in zip(hosts,guests):self.handshake(h,g)
        guests[0].data(b'only-A1');hosts[0].poll()
        self.assertEqual(hosts[0].receive(),(b'only-A1',))
        self.assertEqual(hosts[1].receive(),())

if __name__ == '__main__':unittest.main()
