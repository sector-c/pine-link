"""Compiled IOP ioman file adapter + C peer vs real Python HostBridge.

Does not execute SIF RPC in PCSX2. The IOP cross-build is audited separately.
"""
import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from adapters.gt3.hostfs_bridge import HostBridge, ensure_mailboxes, TX_NAME, RX_NAME, Mailbox, K_DATA, K_PONG

BASE = Path(__file__).resolve().parents[1]
IO = BASE/'research/gt3/iop_hostfs_ioman.c'
CORE = BASE/'research/gt3/iop_hostfs_peer.c'

OPEN=ctypes.CFUNCTYPE(ctypes.c_int,ctypes.c_char_p,ctypes.c_int)
CLOSE=ctypes.CFUNCTYPE(ctypes.c_int,ctypes.c_int)
READ=ctypes.CFUNCTYPE(ctypes.c_int,ctypes.c_int,ctypes.c_void_p,ctypes.c_uint)
WRITE=ctypes.CFUNCTYPE(ctypes.c_int,ctypes.c_int,ctypes.c_void_p,ctypes.c_uint)
SEEK=ctypes.CFUNCTYPE(ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int)
class Ops(ctypes.Structure):
    _fields_=[('open',OPEN),('close',CLOSE),('read',READ),('write',WRITE),('seek',SEEK)]

class Guest:
    def __init__(self,dll,root,*,nonce=None,limit_io=None,deny_rx=False):
        self.dll,self.root=dll,Path(root)
        ensure_mailboxes(self.root)
        self.buffer=ctypes.create_string_buffer(dll.gt3_ioman_bridge_sizeof())
        self.fds={};self.next_fd=10;self.writes=0
        self.limit_io=limit_io;self.deny_rx=deny_rx
        self.cbs=(OPEN(self._open),CLOSE(self._close),READ(self._read),
                  WRITE(self._write),SEEK(self._seek))
        self.ops=Ops(*self.cbs)
        self.nonce=ctypes.create_string_buffer(nonce if nonce is not None else os.urandom(16),16)
        self.boot_result=dll.gt3_ioman_boot(self.buffer,ctypes.byref(self.ops),self.nonce)
    def _open(self,path,mode):
        if path not in (b'host:PINEGT3.TX',b'host:PINEGT3.RX'):return -1
        if self.deny_rx and path==b'host:PINEGT3.RX':return -1
        if mode not in (1,3):return -1
        if path.endswith(b'.RX') and mode!=1:return -1
        if path.endswith(b'.TX') and mode!=3:return -1
        name=TX_NAME if path.endswith(b'.TX') else RX_NAME
        fd=os.open(self.root/name,os.O_RDWR if mode==3 else os.O_RDONLY)
        number=self.next_fd;self.next_fd+=1;self.fds[number]=fd
        return number
    def _close(self,n):
        fd=self.fds.pop(n,None)
        if fd is None:return -1
        os.close(fd);return 0
    def _read(self,n,ptr,size):
        fd=self.fds.get(n)
        if fd is None:return -1
        try:value=os.read(fd,min(size,self.limit_io or size))
        except OSError:return -1
        if value:ctypes.memmove(ptr,value,len(value))
        return len(value)
    def _write(self,n,ptr,size):
        fd=self.fds.get(n)
        if fd is None:return -1
        try:
            data=ctypes.string_at(ptr,min(size,self.limit_io or size))
            written=os.write(fd,data)
        except OSError:return -1
        self.writes+=1
        return written
    def _seek(self,n,offset,whence):
        fd=self.fds.get(n)
        if fd is None:return -1
        try:return os.lseek(fd,offset,whence)
        except OSError:return -1
    def tick(self):return self.dll.gt3_ioman_poll(self.buffer)
    def data(self,data):
        buf=ctypes.create_string_buffer(data)
        return self.dll.gt3_ioman_send(self.buffer,buf,len(data))
    def receive(self,size=1024):
        buf=ctypes.create_string_buffer(size)
        n=self.dll.gt3_ioman_receive(self.buffer,buf,size)
        return n,buf.raw[:n] if n>0 else b''
    @property
    def connected(self):return bool(self.dll.gt3_ioman_connected(self.buffer))
    def close(self):
        if self.dll.gt3_ioman_connected(self.buffer) or self.boot_result==0:
            self.dll.gt3_ioman_close(self.buffer)
        for fd in tuple(self.fds):self._close(fd)

@unittest.skipUnless(shutil.which('clang'), 'clang required')
class RealCFileBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp=tempfile.TemporaryDirectory()
        so=Path(cls._tmp.name)/'libguest.so'
        subprocess.run(['clang','-shared','-fPIC','-std=c11','-O2',
                        '-Wall','-Wextra','-Werror',str(CORE),str(IO),'-o',str(so)],check=True)
        cls.dll=ctypes.CDLL(str(so))
        cls.dll.gt3_ioman_bridge_sizeof.restype=ctypes.c_uint
        cls.dll.gt3_ioman_boot.argtypes=[ctypes.c_void_p,ctypes.POINTER(Ops),ctypes.c_void_p]
        cls.dll.gt3_ioman_boot.restype=ctypes.c_int
        cls.dll.gt3_ioman_poll.argtypes=[ctypes.c_void_p]
        cls.dll.gt3_ioman_poll.restype=ctypes.c_int
        cls.dll.gt3_ioman_send.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_uint]
        cls.dll.gt3_ioman_send.restype=ctypes.c_int
        cls.dll.gt3_ioman_receive.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_uint]
        cls.dll.gt3_ioman_receive.restype=ctypes.c_int
        cls.dll.gt3_ioman_connected.argtypes=[ctypes.c_void_p]
        cls.dll.gt3_ioman_connected.restype=ctypes.c_uint
        cls.dll.gt3_ioman_close.argtypes=[ctypes.c_void_p]
        cls.dll.gt3_ioman_close.restype=ctypes.c_int
    @classmethod
    def tearDownClass(cls):cls._tmp.cleanup()
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.guests=[]
        self.addCleanup(lambda:[g.close() for g in self.guests])
    def guest(self,root=None,**kw):
        g=Guest(self.dll,self.root if root is None else root,**kw)
        self.guests.append(g)
        return g
    def handshake(self,host,guest):
        self.assertEqual(host.poll(),'awaiting-ack')
        self.assertEqual(guest.tick(),0)
        self.assertEqual(host.poll(),'connected')
        self.assertEqual(guest.tick(),0)
        self.assertEqual(host.poll(),'connected')
    def test_host_first_guest_late(self):
        host=HostBridge(self.root)
        self.assertEqual(host.poll(),'awaiting-adapter')
        guest=self.guest()
        self.handshake(host,guest)
        self.assertEqual(guest.data(b'original-rpc-ctrl'),0)
        self.assertEqual(host.poll(),'connected')
        self.assertEqual(host.receive(),(b'original-rpc-ctrl',))
    def test_stale_host_ping_cannot_overwrite_unreceived_guest_rpc(self):
        host=HostBridge(self.root);guest=self.guest()
        self.handshake(host,guest)
        # A delayed host heartbeat is written immediately before the original
        # guest PFIM request. Its ACK predates the DATA. The old C guest
        # replied PONG on tick and erased the request from the newest TX slot.
        host.ping()
        payload=b'original-PFIM-request'
        self.assertEqual(guest.data(payload),0)
        before=Mailbox(self.root).read(TX_NAME)
        self.assertEqual(before.kind,K_DATA)
        self.assertEqual(guest.tick(),0)
        after=Mailbox(self.root).read(TX_NAME)
        self.assertEqual((after.kind,after.seq),(K_PONG,before.seq+1))
        self.assertEqual(guest.data(b'unsafe-overwrite'),-1)
        self.assertEqual(host.poll(),'connected')
        self.assertEqual(host.receive(),(payload,))
        # Once the host positively ACKs that TX sequence, normal PONG and
        # subsequent RPC requests become legal again.
        host.ping()
        self.assertEqual(guest.tick(),0)
        self.assertEqual(Mailbox(self.root).read(TX_NAME).kind,K_PONG)
        self.assertEqual(guest.data(b'next-request'),0)
        self.assertEqual(host.poll(),'connected')
        self.assertEqual(host.receive(),(b'next-request',))

    def test_simultaneous_host_callback_and_original_guest_request(self):
        host=HostBridge(self.root);guest=self.guest()
        self.handshake(host,guest)
        # Original race-transition collision: host publishes PFWE EVENT with
        # an ACK predating the guest's new original PFIM DATA request.
        host.send(b'PFWE-original-message')
        self.assertEqual(guest.data(b'PFIM-race-control'),0)
        self.assertEqual(guest.tick(),0)
        self.assertEqual(guest.receive(),(21,b'PFWE-original-message'))
        self.assertEqual(host.poll(),'connected')
        self.assertEqual(host.receive(),(b'PFIM-race-control',))
        # The callback's PONG and guest's DATA are BOTH acknowledged from
        # distinct slots, rather than discarding one or poisoning IOP.
        self.assertEqual(guest.data(b'next'),-1)  # still awaiting host ACK
        host.send(b'PFIM-reply')
        self.assertEqual(guest.tick(),0)
        self.assertEqual(guest.receive(),(10,b'PFIM-reply'))
        self.assertEqual(guest.data(b'next'),0)

    def test_guest_first_host_late(self):
        guest=self.guest()
        host=HostBridge(self.root)
        self.handshake(host,guest)
    def test_host_restart_same_live_guest(self):
        guest=self.guest();host=HostBridge(self.root)
        self.handshake(host,guest)
        newer=HostBridge(self.root)
        self.handshake(newer,guest)
        self.assertNotEqual(newer.host_id,host.host_id)
    def test_guest_reboot_new_nonce(self):
        guest=self.guest();host=HostBridge(self.root)
        self.handshake(host,guest)
        old=host.guest_id
        guest.close()
        next_guest=self.guest()
        self.assertEqual(host.poll(),'awaiting-ack')
        next_guest.tick()
        self.assertEqual(host.poll(),'connected')
        self.assertNotEqual(old,host.guest_id)
    def test_short_io_forces_exact_full_frames(self):
        host=HostBridge(self.root);guest=self.guest(limit_io=37)
        self.handshake(host,guest)
        self.assertGreater(guest.writes,30)
        payload=b'driver-frame'*80
        self.assertEqual(guest.data(payload),0)
        self.assertEqual(host.poll(),'connected')
        self.assertEqual(host.receive(),(payload,))
    def test_missing_guest_file_or_inaccessible_rx_rejects(self):
        guest=self.guest(deny_rx=True)
        self.assertEqual(guest.boot_result,-1)
        self.assertEqual(guest.fds,{})
        self.assertEqual(guest.writes,0)
    def test_corrupt_tx_history_rejects_without_writing(self):
        ensure_mailboxes(self.root)
        with (self.root/TX_NAME).open('r+b') as f:f.write(b'corrupt')
        guest=self.guest()
        self.assertEqual(guest.boot_result,-1)
        self.assertEqual(guest.writes,0)
    def test_rx_write_is_not_exposed_through_guest_api(self):
        host=HostBridge(self.root);guest=self.guest()
        self.handshake(host,guest)
        rx_before=(self.root/RX_NAME).read_bytes()
        self.assertEqual(guest.data(b'x'*1025),-1)
        self.assertEqual((self.root/RX_NAME).read_bytes(),rx_before)
    def test_actual_host_data_reaches_compiled_guest(self):
        host=HostBridge(self.root);guest=self.guest()
        self.handshake(host,guest)
        host.send(b'PFIS:frame:one')
        self.assertEqual(guest.tick(),0)
        self.assertEqual(guest.receive(),(14,b'PFIS:frame:one'))
        self.assertEqual(guest.receive(),(0,b''))
    def test_backpressure_refuses_overwrite_unread_host_frame(self):
        host=HostBridge(self.root);guest=self.guest()
        self.handshake(host,guest)
        host.send(b'one');self.assertEqual(guest.tick(),0)
        host.send(b'two');self.assertEqual(guest.tick(),-1)
        self.assertEqual(guest.receive(),(3,b'one'))
    def test_host_restart_clears_old_unread_payload(self):
        host=HostBridge(self.root);guest=self.guest()
        self.handshake(host,guest)
        host.send(b'stale');guest.tick()
        newer=HostBridge(self.root)
        self.handshake(newer,guest)
        self.assertEqual(guest.receive(),(0,b''))
    def test_two_independent_player_slots(self):
        paths=[self.root/'p1',self.root/'p2']
        for p in paths:p.mkdir()
        hosts=[HostBridge(p) for p in paths]
        guests=[self.guest(p) for p in paths]
        for h,g in zip(hosts,guests):self.handshake(h,g)
        self.assertEqual(guests[0].data(b'p1-only'),0)
        hosts[0].poll()
        self.assertEqual(hosts[0].receive(),(b'p1-only',))
        self.assertEqual(hosts[1].receive(),())

if __name__=='__main__':unittest.main()
