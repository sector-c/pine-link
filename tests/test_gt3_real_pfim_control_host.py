import struct
import unittest

from research.gt3.build_guest import Arena
from research.gt3.real_pfim_control_host import (
    GT3, PfiFault, RealPfimControlHost)


class Guest:
    def __init__(self, arena=Arena(0x01801000,0x8000)):
        self.arena=arena
        base=arena.base
        self.mem={base-16:base-0x30,base-12:base+0x8010,
                  base-8:0xffffffff,base-4:0xffffffff}
        self.vm=(GT3,0)
        self.writes=[]
        self.fail_reply=False
        self.torn=False

    def info(self):
        return self.vm

    def words(self, addresses):
        if self.torn and len(tuple(addresses))==8:
            self.torn=False
            self.mem[self.arena.mailbox+4]+=1
        return tuple(self.mem.get(a,0) for a in addresses)

    def write_words(self, entries):
        for address,value in entries:
            self.writes.append((address,value))
            if self.fail_reply and address==self.arena.mailbox+24:
                raise OSError('reply may already be applied')
            self.mem[address]=value

    def incoming(self, rid, selector, *, length=None, recv_len=0):
        slot=self.arena.mailbox
        if length is None:
            length=8 if selector==0 else 0
        for i,x in enumerate((1,rid,selector,length,recv_len,0,0,0)):
            self.mem[slot+i*4]=x
        if length:
            self.mem[slot+32]=0x240
            self.mem[slot+36]=0


class PfimHostTests(unittest.TestCase):
    def setUp(self):
        self.arena=Arena(0x01801000,0x8000)
        self.g=Guest(self.arena)
        self.h=RealPfimControlHost(self.g,self.arena,
                allow_disposable_writes=True)

    def test_explicit_permission(self):
        with self.assertRaises(ValueError):
            RealPfimControlHost(self.g,self.arena)

    def test_real_synchronous_control_reply(self):
        self.g.incoming(1,0)
        got=self.h.poll_and_ack()
        self.assertEqual(got['request_id'],1)
        self.assertEqual(got['send_payload'],['0x00000240','0x00000000'])
        slot=self.arena.mailbox
        self.assertEqual(self.g.mem[slot],1)
        self.assertEqual(self.g.mem[slot+24],1)
        self.assertEqual(self.g.writes,[(slot+20,0),(slot+24,1)])

    def test_async_nowait_reply_is_not_replayed(self):
        self.g.incoming(1,0x40000000)
        self.assertEqual(self.h.poll_and_ack()['selector'],'0x40000000')
        count=len(self.g.writes)
        self.assertIsNone(self.h.poll_and_ack())
        self.assertEqual(len(self.g.writes),count)
        self.assertEqual(self.g.mem[self.arena.mailbox],1)

    def test_consecutive_real_control_ids(self):
        for i,sel in enumerate((0,0x40000000,0,0x40000000,0),start=1):
            self.g.incoming(i,sel)
            self.assertEqual(self.h.poll_and_ack()['request_id'],i)
        self.assertEqual(self.h.last_id,5)
        self.assertEqual(len(self.h.accepted),5)
        self.assertFalse(any(a==self.arena.mailbox for a,_ in self.g.writes))

    def test_wrong_identity_prevents_writes(self):
        self.g.incoming(1,0)
        self.g.vm=(('pbpx-95503','ffffffff','1.10'),0)
        with self.assertRaisesRegex(PfiFault,'wrong GT3'):
            self.h.poll_and_ack()
        self.assertFalse(self.g.writes)
        self.assertTrue(self.h.faulted)

    def test_unowned_arena_prevents_writes(self):
        self.g.incoming(1,0)
        self.g.mem[self.arena.base-8]=0
        with self.assertRaisesRegex(PfiFault,'native allocator ownership'):
            self.h.poll_and_ack()
        self.assertFalse(self.g.writes)

    def test_wrong_selector_or_length_prevents_writes(self):
        for sel,size in ((0x12345678,0),(0,0),(0x40000000,8)):
            g=Guest(self.arena)
            g.incoming(1,sel,length=size)
            h=RealPfimControlHost(g,self.arena,allow_disposable_writes=True)
            with self.subTest(sel=sel,size=size),self.assertRaisesRegex(
                    PfiFault,'unqualified'):
                h.poll_and_ack()
            self.assertFalse(g.writes)

    def test_stale_sequence_refused(self):
        self.g.incoming(2,0)
        self.h.poll_and_ack()
        self.g.incoming(1,0)
        with self.assertRaisesRegex(PfiFault,'stale'):
            self.h.poll_and_ack()
        self.assertTrue(self.h.faulted)

    def test_partial_pine_reply_latches_host_fault(self):
        self.g.incoming(1,0)
        self.g.fail_reply=True
        with self.assertRaisesRegex(OSError,'may already'):
            self.h.poll_and_ack()
        self.assertTrue(self.h.faulted)
        writes=list(self.g.writes)
        self.g.fail_reply=False
        with self.assertRaisesRegex(PfiFault,'host faulted'):
            self.h.poll_and_ack()
        self.assertEqual(self.g.writes,writes)

    def test_poisoned_state_refused(self):
        self.g.incoming(1,0)
        self.g.mem[self.arena.mailbox]=4
        with self.assertRaisesRegex(PfiFault,'poisoned'):
            self.h.poll_and_ack()
        self.assertFalse(self.g.writes)

    def test_generation_guard_per_allocation(self):
        slot=self.arena.mailbox
        self.g.incoming(1,0)
        self.g.mem[slot+0xb18]=123
        h=RealPfimControlHost(self.g,self.arena,
            allow_disposable_writes=True,generation_token=123)
        self.assertEqual(h.poll_and_ack()['request_id'],1)
        self.g.incoming(2,0)
        self.g.mem[slot+0xb18]=456
        with self.assertRaisesRegex(PfiFault,'generation token mismatch'):
            h.poll_and_ack()
        self.assertTrue(h.faulted)

    def test_bounded_host_exit_cannot_be_mistaken_for_guest_quiescence(self):
        self.g.incoming(1,0)
        result=self.h.run(seconds=1,limit=1)
        self.assertEqual(result['observed'],1)
        self.assertFalse(result['guest_producer_quiesced'])
        self.assertFalse(result['safe_to_detach_host'])
        self.assertTrue(result['disposable_vm_must_be_terminated_if_host_stops'])
        self.assertFalse(result['native_free_allowed'])
        self.assertFalse(result['production_ready'])
        # A successful reply may still be active in guest slot state.
        self.assertEqual(self.g.mem[self.arena.mailbox],1)

    def test_idle_slot_requires_no_write(self):
        self.assertIsNone(self.h.poll_and_ack())
        self.assertEqual(self.g.writes,[])


if __name__=='__main__':
    unittest.main()
