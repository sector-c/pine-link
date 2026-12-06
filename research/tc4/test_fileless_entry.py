"""Offline pre-first-call installation contract tests."""
import struct
import unittest
from unittest.mock import patch
from . import fileless_entry as f

ORIGINAL = bytes([42])*(f.END-f.ENTRY)
SHIM = bytes([17])*360

class VM:
    def __init__(self,pid):
        self.pid=pid;self.endpoint=str(pid);self.status=1;self.epoch=1;self.pinned=False
        self.m=dict(zip(f.ANCHORS,f.ANCHOR_WORDS))
        self.m.update({f.ENTRY+4*i:w for i,(w,) in enumerate(struct.iter_unpack('<I',ORIGINAL))})
        self.writes=[];self.fail=False;self.corrupt=False
    def info(self):return f.IDENTITY,self.status
    def words(self,addresses):return tuple(self.m.get(a,0) for a in addresses)
    def block(self,a,n):return struct.pack('<'+'I'*(n//4),*self.words(range(a,a+n,4)))
    def connection_snapshot(self):return self.epoch,self.pid
    def pin_connection(self,epoch):
        assert not self.pinned and epoch==self.epoch;self.pinned=True
    def connection_is_pinned(self,epoch):return self.pinned and self.epoch==epoch
    def write_words(self,rows):
        self.writes.append(tuple(rows))
        if self.fail:
            self.m.update(rows[:1]);self.pinned=False;raise OSError('uncertain write')
        self.m.update(rows)
        if self.corrupt:self.m[rows[-1][0]]=0

class EntryInstallTests(unittest.TestCase):
    def setUp(self):
        self.a,self.b=VM(1),VM(2);self.peers=[self.a,self.b]
        p=patch.object(f,'process_identity',side_effect=lambda pid:('generation',pid))
        p.start();self.addCleanup(p.stop)
        p=patch('research.tc4.live_rpc_handoff.process_identity',side_effect=lambda pid:('generation',pid))
        p.start();self.addCleanup(p.stop)
    def install(self):return f.install_pair(self.peers,[1,2],ORIGINAL,SHIM)
    def test_install_only_shim_and_pin_once(self):
        leases=self.install()
        self.assertEqual(leases,[(1,('generation',1)),(1,('generation',2))])
        for p in self.peers:
            self.assertTrue(p.pinned)
            self.assertEqual(p.block(f.ENTRY,len(ORIGINAL)),SHIM+ORIGINAL[len(SHIM):])
            self.assertEqual(len(p.writes),1)
            self.assertEqual(p.words(f.COLD_WORDS),(0,)*len(f.COLD_WORDS))
    def test_reject_running_peer_before_any_write(self):
        self.b.status=0
        with self.assertRaisesRegex(RuntimeError,'paused'):self.install()
        self.assertFalse(any(p.writes for p in self.peers))
    def test_reject_initialized_context_before_any_write(self):
        self.b.m[f.COLD_WORDS[-1]]=1
        with self.assertRaisesRegex(RuntimeError,'already active'):self.install()
        self.assertFalse(any(p.writes for p in self.peers))
    def test_reject_modified_code_on_second_peer(self):
        self.b.m[f.ENTRY+len(ORIGINAL)-4]=0
        with self.assertRaisesRegex(RuntimeError,'code mismatch'):self.install()
        self.assertFalse(any(p.writes for p in self.peers))
    def test_reject_wrong_pid_before_any_write(self):
        self.b.pid=3
        with self.assertRaisesRegex(RuntimeError,'owner'):self.install()
        self.assertFalse(any(p.writes for p in self.peers))
    def test_failed_write_not_replayed(self):
        self.a.fail=True
        with self.assertRaises(OSError):self.install()
        self.assertEqual(len(self.a.writes),1);self.assertFalse(self.b.writes)
    def test_bad_readback_does_not_arm_second(self):
        self.a.corrupt=True
        with self.assertRaisesRegex(RuntimeError,'code mismatch'):self.install()
        self.assertEqual(len(self.a.writes),1);self.assertFalse(self.b.writes)
    def test_lease_loss_prevents_resume_admission(self):
        leases=self.install();self.b.epoch=2
        with self.assertRaisesRegex(RuntimeError,'lease lost'):
            f.await_running(self.peers,[1,2],leases,SHIM)
    def test_resume_does_not_repin(self):
        leases=self.install()
        self.a.status=self.b.status=0
        # Peer constructor's normal guard also reads live link state.
        peers=f.await_running(self.peers,[1,2],leases,SHIM)
        self.assertEqual([p.epoch for p in peers],[1,1])
