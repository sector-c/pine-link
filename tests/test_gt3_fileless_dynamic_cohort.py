import hashlib
import struct
import unittest

from research.gt3.fileless_dynamic_cohort import (
    FilelessRejected,FilelessDynamicHost,install_unarmed_gate,
    upload_native_payloads,compile_gate,POINTER,READY_POINTER)
from research.gt3.fileless_dynamic_guest import build_dynamic_guest
from research.gt3.hook_transaction import IDENTITY
from research.gt3.late_allocator_relocation import HEAP_START,HEAP_END,SIZE

PTRS=(0x01d205c0,0x009c4100)

class Proc:
    def __init__(self,pid):self.pid=pid;self.alive=True;self.killed=False
    def poll(self):return None if self.alive else 0
    def terminate(self):self.alive=False
    def kill(self):self.killed=True;self.alive=False
    def wait(self,timeout=None):return 0

class Peer:
    def __init__(self,ptr):
        self.ptr=ptr;self.memory={0x003531C8:HEAP_START,0x003531D0:0x004B2C0C,
           0x001152CC:0x0C0453F0,0x001152D0:0x0200202D,
           0x00102AC8:0x0C09B94C,
           0x00352CB4:0,0x00352CB8:0x00300101,0x00352CC0:0,
           0x004AB238:0,0x004AB23C:0}
        self.writes=[];self.fail_at=None
    def info(self):return (IDENTITY,0)
    def words(self,addresses):return tuple(self.memory.get(a,0) for a in addresses)
    def block(self,addr,length):
        return b''.join(struct.pack('<I',self.memory.get(i,0)) for i in range(addr,addr+length,4))
    def write_words(self,entries):
        for a,value in entries:
            if self.fail_at==a:raise OSError('injected PINE failure')
            self.writes.append((a,value));self.memory[a]=value
    def emulate_native_alloc(self):
        gate=compile_gate()
        self.memory[POINTER]=self.ptr
        self.memory[self.ptr-16]=0x004b2c10
        self.memory[self.ptr-12]=self.ptr+SIZE
        self.memory[self.ptr-8]=self.memory[self.ptr-4]=0xffffffff
        pkg=build_dynamic_guest(self.ptr)
        for a,old,new in pkg['hooks']:self.memory[a]=old
        return pkg

class FilelessCohortTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkgs=[build_dynamic_guest(p) for p in PTRS]
    def new(self):
        peers=[Peer(p) for p in PTRS]
        procs=[Proc(i+100) for i in range(2)]
        return peers,procs
    @staticmethod
    def own(peer,proc,*,allow_paused=False):
        if proc.poll() is not None:raise FilelessRejected('guest exited')
        return 0

    def prepare(self):
        peers,procs=self.new()
        install_unarmed_gate(peers,procs,explicitly_disposable=True,owner=self.own,sleep=lambda x:None)
        for p in peers:p.emulate_native_alloc()
        return peers,procs

    def test_unarmed_gate_never_sets_ready(self):
        peers,procs=self.new()
        outcome=install_unarmed_gate(peers,procs,explicitly_disposable=True,
                                     owner=self.own,sleep=lambda x:None)
        self.assertEqual(outcome['installed_on_owned_guests'],2)
        self.assertTrue(all(p.words((POINTER,READY_POINTER))==(0,0) for p in peers))
        for p in peers:self.assertEqual(p.words((0x001152CC,)),(compile_gate()['dispatch_jal'],))

    def test_exact_native_alloc_and_upload_before_core_arm(self):
        peers,procs=self.prepare()
        pkgs=upload_native_payloads(peers,procs,explicitly_disposable=True,
                                    owner=self.own,sleep=lambda x:None)
        self.assertEqual([x['native_pointer'] for x in pkgs],list(PTRS))
        for p,pkg in zip(peers,pkgs):
            self.assertEqual(p.words((READY_POINTER,)),(0,))
            self.assertEqual(p.words((pkg['ready_address'],pkg['status_address'])),
                             (pkg['installer'],0))
            self.assertEqual(p.block(p.ptr,len(pkg['code'])),pkg['code'])
            self.assertTrue(all(a not in {h[0] for h in pkg['hooks']} for a,v in p.writes))

    def test_host_attaches_then_arms_both_before_poll(self):
        peers,procs=self.prepare()
        pkgs=upload_native_payloads(peers,procs,explicitly_disposable=True,
                                    owner=self.own,sleep=lambda x:None)
        h=FilelessDynamicHost(peers,procs,pkgs,explicitly_disposable=True,owner=self.own)
        with self.assertRaises(FilelessRejected):h.poll()
        self.assertEqual(h.attach()['preinstalled_peers'],0)
        self.assertEqual(h.arm()['armed'],2)
        self.assertEqual([p.words((READY_POINTER,))[0] for p in peers],
                         [pkg['installer'] for pkg in pkgs])
        self.assertEqual(h.poll()['states'],(0,0))
        for p,pkg in zip(peers,pkgs):
            p.memory[pkg['status_address']]=2
            for a,old,new in pkg['hooks']:p.memory[a]=new
        self.assertEqual(h.poll()['states'],(2,2))
        self.assertEqual(h.poll()['rpc_requests'],0)
        with self.assertRaises(FilelessRejected):h.close_after_all_guest_processes_exit()
        h.dispose()
        self.assertTrue(all(p.poll() is not None for p in procs))

    def test_unknown_guest_owner_rejected_before_writes(self):
        peers,procs=self.new()
        procs[0].alive=False
        with self.assertRaises(FilelessRejected):
            install_unarmed_gate(peers,procs,explicitly_disposable=True,
                                 owner=self.own,sleep=lambda x:None)
        self.assertFalse(any(p.writes for p in peers))

    def test_original_cave_changed_rejects_before_writes(self):
        peers,procs=self.new()
        peers[1].memory[0x00308100]=0xdeadbeef
        with self.assertRaises(FilelessRejected):
            install_unarmed_gate(peers,procs,explicitly_disposable=True,
                                 owner=self.own,sleep=lambda x:None)
        self.assertFalse(any(p.writes for p in peers))

    def test_foreign_native_pointer_rejected_before_payload_writes(self):
        peers,procs=self.prepare()
        peers[1].memory[PTRS[1]-4]=0
        before=[len(p.writes) for p in peers]
        with self.assertRaises(FilelessRejected):
            upload_native_payloads(peers,procs,explicitly_disposable=True,
                                   owner=self.own,sleep=lambda x:None)
        self.assertEqual(before,[len(p.writes) for p in peers])

    def test_one_peer_upload_readback_failure_never_arms_core(self):
        peers,procs=self.prepare()
        peers[1].fail_at=PTRS[1]+120
        with self.assertRaises(OSError):
            upload_native_payloads(peers,procs,explicitly_disposable=True,
                                   owner=self.own,sleep=lambda x:None)
        self.assertEqual([p.words((READY_POINTER,))[0] for p in peers],[0,0])

    def test_second_peer_arm_failure_is_terminal(self):
        peers,procs=self.prepare()
        pkgs=upload_native_payloads(peers,procs,explicitly_disposable=True,
                                    owner=self.own,sleep=lambda x:None)
        h=FilelessDynamicHost(peers,procs,pkgs,explicitly_disposable=True,owner=self.own)
        h.attach()
        peers[1].fail_at=READY_POINTER
        with self.assertRaises(OSError):h.arm()
        self.assertEqual(h.stage,'faulted')
        self.assertEqual(peers[0].words((READY_POINTER,)),(pkgs[0]['installer'],))
        self.assertEqual(peers[1].words((READY_POINTER,)),(0,))
        h.dispose()
        self.assertTrue(all(p.poll() is not None for p in procs))

    def test_corrupt_dynamic_payload_reports_exact_peer_and_byte(self):
        peers,procs=self.prepare()
        pkgs=upload_native_payloads(peers,procs,explicitly_disposable=True,
                                    owner=self.own,sleep=lambda x:None)
        h=FilelessDynamicHost(peers,procs,pkgs,explicitly_disposable=True,owner=self.own)
        h.attach();h.arm()
        address=pkgs[1]['native_pointer']+8
        peers[1].memory[address]^=1
        with self.assertRaisesRegex(FilelessRejected,'peer=1 offset=0x8'):
            h.poll()
        self.assertTrue(h.faulted)
        h.dispose()

    def test_corrupt_dynamic_payload_reports_exact_peer_and_byte(self):
        peers,procs=self.prepare()
        pkgs=upload_native_payloads(peers,procs,explicitly_disposable=True,
                                    owner=self.own,sleep=lambda x:None)
        h=FilelessDynamicHost(peers,procs,pkgs,explicitly_disposable=True,owner=self.own)
        h.attach();h.arm()
        address=pkgs[1]['native_pointer']+8
        peers[1].memory[address]^=1
        with self.assertRaisesRegex(FilelessRejected,'peer=1 offset=0x8'):
            h.poll()
        self.assertTrue(h.faulted)
        h.dispose()

    def test_caller_cannot_claim_live_guests_have_exited(self):
        peers,procs=self.prepare()
        pkgs=upload_native_payloads(peers,procs,explicitly_disposable=True,
                                    owner=self.own,sleep=lambda x:None)
        h=FilelessDynamicHost(peers,procs,pkgs,explicitly_disposable=True,owner=self.own)
        h.attach();h.arm()
        with self.assertRaisesRegex(FilelessRejected,'cannot detach'):
            h.close_after_all_guest_processes_exit(verified_all_exited=True)
        self.assertEqual(h.stage,'active')
        h.dispose()
        self.assertEqual(h.stage,'closed')

    def test_stale_inventory_after_installed_fails_closed(self):
        peers,procs=self.prepare()
        pkgs=upload_native_payloads(peers,procs,explicitly_disposable=True,
                                    owner=self.own,sleep=lambda x:None)
        h=FilelessDynamicHost(peers,procs,pkgs,explicitly_disposable=True,owner=self.own)
        h.attach();h.arm()
        p=peers[0];pkg=pkgs[0];p.memory[pkg['status_address']]=2
        for a,old,new in pkg['hooks']:p.memory[a]=new
        self.assertEqual(h.poll()['states'],(2,0))
        p.memory[pkg['hooks'][0][0]]=0
        with self.assertRaises(FilelessRejected):h.poll()
        self.assertEqual(h.stage,'faulted')
        h.dispose()

if __name__=='__main__':unittest.main()
