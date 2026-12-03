"""Synthetic admission / lifecycle for research-only dynamic GT3 relay host."""
import struct
import unittest
from research.gt3 import auto_reserved_host as m
from research.gt3.automatic_guest_hook_transaction import ADAPTER_BASE, READY_ADDR, STATUS_ADDR, build


class FakeProcess:
    def __init__(self):self.running=True;self.terminated=False
    def poll(self):return None if self.running else 0
    def terminate(self):self.running=False;self.terminated=True
    def wait(self,timeout=None):return 0
    def kill(self):self.terminate()


class FakePine:
    def __init__(self,package):
        self.memory={}
        for address,value in {
            0x003531D0:0x004BAC3C,0x003531C8:0x004BAC40,
            0x00352CB8:0x00111111,
            m.DISPATCH:m.jump(3,m.DISPATCH,m.GATE),
            0x001152D0:0x0200202D,m.EARLY_BIND:0x0C09B94C,
            **{m.GATE+i*4:w for i,w in enumerate(m.gate_words())},
            READY_ADDR:package['installer'],STATUS_ADDR:0,
            **{a:o for a,o,n in package['hooks']},
        }.items():self.memory[address]=value
        for i in range(0,len(package['code']),4):
            self.memory[ADAPTER_BASE+i]=struct.unpack_from('<I',package['code'],i)[0]
        self.status=('pbpx-95503','8aa991b0','1.10')
        self.running=True
    def info(self):return self.status,0
    def words(self,addresses):return tuple(self.memory.get(a,0) for a in addresses)
    def block(self,address,n):return b''.join(struct.pack('<I',self.memory.get(a,0)) for a in range(address,address+n,4))
    def write_words(self,entries):
        for address,value in entries:self.memory[address]=value


class TestAutoReservedHost(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.package=build()
    def new(self):
        ps=[FakePine(self.package),FakePine(self.package)]
        processes=[FakeProcess(),FakeProcess()]
        h=m.AutoReservedHost(ps,processes,package=self.package,explicitly_disposable=True)
        return h,ps,processes

    def test_attach_only_two_preinstalled_eligible_guests(self):
        h,ps,procs=self.new()
        self.assertEqual(h.attach()['preinstalled_peers'],0)
        data=h.poll()
        self.assertEqual(data['states'],(0,0))
        self.assertEqual(data['rpc_requests'],0)
        self.assertEqual(data['rpc_completions'],0)

    def test_reject_no_disposal_authorization(self):
        peers=[FakePine(self.package) for _ in range(2)]
        procs=[FakeProcess() for _ in range(2)]
        with self.assertRaises(m.AutoHostRejected):m.AutoReservedHost(peers,procs,package=self.package)

    def test_reject_early_binding_modification(self):
        h,ps,pr=self.new()
        ps[0].memory[m.EARLY_BIND]=0
        with self.assertRaises(m.AutoHostRejected):h.attach()
        self.assertEqual(h.stage,'faulted')

    def test_fail_closed_if_any_guest_code_word_differs(self):
        h,ps,pr=self.new()
        ps[0].memory[ADAPTER_BASE]^=1
        with self.assertRaises(m.AutoHostRejected):h.attach()

    def test_reject_premature_guest_installation(self):
        h,ps,pr=self.new()
        ps[0].memory[STATUS_ADDR]=2
        with self.assertRaises(m.AutoHostRejected):h.attach()

    def test_wait_for_short_transitional_writing_stage(self):
        h,ps,pr=self.new();h.attach()
        ps[0].memory[STATUS_ADDR]=1
        self.assertEqual(h.poll()['states'],(1,0))
        self.assertEqual(h.poll()['rpc_requests'],0)

    def test_report_both_installed_and_use_existing_mailbox(self):
        h,ps,pr=self.new();h.attach()
        for p in ps:
            p.memory[STATUS_ADDR]=2
            for a,o,n in self.package['hooks']:p.memory[a]=n
        a=h.poll()
        self.assertEqual(a['states'],(2,2))
        self.assertEqual(a['rpc_requests'],0)
        self.assertEqual(a['rpc_completions'],0)
        self.assertEqual(a['workers_ready'],(False,False))

    def test_never_accept_reverted_hook_or_guest_epoch(self):
        h,ps,pr=self.new();h.attach()
        p=ps[0];p.memory[STATUS_ADDR]=2
        for addr,old,new in self.package['hooks']:p.memory[addr]=new
        self.assertEqual(h.poll()['states'],(2,0))
        p.memory[STATUS_ADDR]=0
        with self.assertRaises(m.AutoHostRejected):h.poll()
        self.assertTrue(h.faulted)

    def test_status_transition_during_snapshot_defers_until_complete(self):
        h,ps,pr=self.new();h.attach()
        p=ps[0]
        original=p.words
        hooks={a for a,_,_ in self.package['hooks']}
        state={'switched':False}
        def transition(addresses):
            if len(addresses)==13 and set(addresses)==hooks and not state['switched']:
                state['switched']=True
                p.memory[STATUS_ADDR]=1
                for addr,old,new in self.package['hooks'][:5]:p.memory[addr]=new
            return original(addresses)
        p.words=transition
        self.assertEqual(h.poll()['states'],(1,0))
        for addr,old,new in self.package['hooks']:p.memory[addr]=new
        p.memory[STATUS_ADDR]=2
        self.assertEqual(h.poll()['states'],(2,0))
        self.assertTrue(h.installed_seen[0])

    def test_status_zero_to_two_during_snapshot_requires_exact_inventory(self):
        h,ps,pr=self.new();h.attach()
        p=ps[0];original=p.words
        hook_addresses={a for a,_,_ in self.package['hooks']}
        state={'changed':False}
        def transition(addresses):
            if len(addresses)==13 and set(addresses)==hook_addresses and not state['changed']:
                state['changed']=True
                # Return a transient inventory, with the guest finishing by the
                # time the status is re-read. A second sample must match.
                halfway=original(addresses)
                for addr,old,new in self.package['hooks']:p.memory[addr]=new
                p.memory[STATUS_ADDR]=2
                return halfway
            return original(addresses)
        p.words=transition
        self.assertEqual(h.poll()['states'],(1,0))
        self.assertEqual(h.poll()['states'],(2,0))
        self.assertTrue(h.installed_seen[0])

    def test_status_two_with_corrupt_inventory_rejected(self):
        h,ps,pr=self.new();h.attach()
        ps[0].memory[STATUS_ADDR]=2
        for addr,old,new in self.package['hooks']:ps[0].memory[addr]=new
        ps[0].memory[self.package['hooks'][5][0]]=0
        with self.assertRaisesRegex(m.AutoHostRejected,'inventory differs'):
            h.poll()
        self.assertTrue(h.faulted)

    def test_no_detach_before_owned_process_exit(self):
        h,ps,pr=self.new();h.attach()
        with self.assertRaises(m.AutoHostRejected):h.close_after_all_guest_processes_exit()
        result=h.dispose()
        self.assertTrue(result['all_guest_processes_exited'])
        self.assertTrue(all(p.terminated for p in pr))

if __name__=='__main__':unittest.main()
