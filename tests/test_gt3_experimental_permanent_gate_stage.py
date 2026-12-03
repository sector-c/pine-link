"""Two-phase no-pause staging isolation, with synthetic pinned PINE guests."""
import socket
import struct
import unittest

from research.gt3.automatic_guest_hook_transaction import ADAPTER_BASE, HEAP_BASE, READY_ADDR, STATUS_ADDR, build
from research.gt3.experimental_permanent_gate_stage import StageRejected, stage_cohort
from tests.test_gt3_auto_reserved_host import FakePine, FakeProcess


class FakeSocket:
    family = socket.AF_UNIX
    def __init__(self, pid): self.pid = pid
    def getsockopt(self, level, option, n):
        assert (level, option, n) == (socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        return struct.pack('3i', self.pid, 1000, 1000)


class Process(FakeProcess):
    def __init__(self, pid): super().__init__();self.pid = pid


class StageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.pkg = build()

    def make(self):
        ps = [FakePine(self.pkg), FakePine(self.pkg)]
        procs = [Process(1001), Process(1002)]
        for peer, proc in zip(ps, procs):
            peer.sock = FakeSocket(proc.pid)
            for a in range(ADAPTER_BASE, HEAP_BASE, 4):peer.memory.pop(a, None)
            peer.memory[READY_ADDR] = 0
            peer.memory[STATUS_ADDR] = 0
            peer.writes = []
            old = peer.write_words
            def capture(words, peer=peer, old=old):
                peer.writes.extend(words)
                return old(words)
            peer.write_words = capture
        return ps, procs

    def do(self, ps, processes):
        return stage_cohort(ps, processes, package=self.pkg,
                            explicitly_disposable=True, sleep=lambda _:None)

    def test_two_phase_upload_and_arm_only_owned_arena(self):
        peers, procs = self.make()
        result = self.do(peers,procs)
        self.assertEqual((result['staged'],result['armed'],result['states']),(2,2,(0,0)))
        self.assertFalse(result['safe_for_production'])
        for peer in peers:
            self.assertEqual(peer.memory[READY_ADDR],self.pkg['installer'])
            self.assertEqual(peer.memory[STATUS_ADDR],0)
            self.assertEqual(peer.block(ADAPTER_BASE,2468),self.pkg['code'])
            self.assertTrue(all(ADAPTER_BASE <= addr <= READY_ADDR for addr, _ in peer.writes))
            self.assertEqual([peer.memory[a] for a,_,_ in self.pkg['hooks']],
                             [old for a,old,new in self.pkg['hooks']])
        self.assertEqual(peers[0].writes[-1],(READY_ADDR,self.pkg['installer']))
        self.assertEqual(peers[1].writes[-1],(READY_ADDR,self.pkg['installer']))

    def test_no_arm_when_second_upload_readback_fails(self):
        peers, procs = self.make()
        original = peers[1].write_words
        def break_upload(writes):
            original(writes)
            if len(writes)>1:peers[1].memory[ADAPTER_BASE]^=1
        peers[1].write_words = break_upload
        with self.assertRaisesRegex(StageRejected,'readback'):self.do(peers,procs)
        self.assertEqual([p.memory[READY_ADDR] for p in peers],[0,0])

    def test_refuses_stale_code_and_wrong_revision(self):
        for addr in (0x00102AC8,0x001152CC,0x0028E760,0x003531D0):
            peers,procs=self.make();peers[0].memory[addr]^=1
            with self.subTest(addr=hex(addr)), self.assertRaises(StageRejected):
                self.do(peers,procs)
        peers,procs=self.make();peers[0].status=('other','game','v1')
        with self.assertRaises(StageRejected):self.do(peers,procs)

    def test_owner_id_process_and_signature_required(self):
        ps,procs=self.make()
        with self.assertRaises(StageRejected):stage_cohort(ps,procs,package=self.pkg)
        procs[1].pid=12345
        with self.assertRaisesRegex(StageRejected,'match owned'):self.do(ps,procs)
        ps,procs=self.make();procs[0].terminate()
        with self.assertRaises(StageRejected):self.do(ps,procs)

    def test_nonempty_reservation_and_premature_status_refused(self):
        ps,procs=self.make();ps[0].memory[ADAPTER_BASE]=1
        with self.assertRaises(StageRejected):self.do(ps,procs)
        ps,procs=self.make();ps[1].memory[STATUS_ADDR]=1
        with self.assertRaises(StageRejected):self.do(ps,procs)

    def test_requires_stable_original_driver(self):
        ps,procs=self.make()
        def tick(_):ps[1].memory[0x00352CB8]+=4
        with self.assertRaisesRegex(StageRejected,'driver changed'):
            stage_cohort(ps,procs,package=self.pkg,explicitly_disposable=True,sleep=tick)
        self.assertEqual([p.memory[READY_ADDR] for p in ps],[0,0])

    def test_reject_payload_checksum(self):
        ps,procs=self.make();bad=dict(self.pkg);bad['code']=b'x'+self.pkg['code'][1:]
        with self.assertRaisesRegex(StageRejected,'differs'):stage_cohort(ps,procs,package=bad,explicitly_disposable=True,sleep=lambda _:None)


if __name__=='__main__': unittest.main()
