"""Synthetic-only strict native GT3 allocator geometry tests."""
import unittest
from tests.test_gt3_native_heap_experiment import Fake
from research.gt3.native_heap_experiment import OBJECT, END_HEAP, FLAG, HeapRejected
from research.gt3.native_heap_general import prepare_general, apply_general, restore_never_resumed

class GeneralHeapTests(unittest.TestCase):
    def test_head_candidate_matches_narrow(self):
        f=Fake()
        c=prepare_general(f)
        self.assertEqual(c.base,0xfcf840)
        before=dict(f.mem)
        apply_general(f,c,disposable_confirmed=True)
        self.assertEqual(f.words((c.header+8,c.header+12)),(FLAG,FLAG))
        restore_never_resumed(f,c)
        self.assertTrue(all(f.mem[k]==v for k,v in before.items()))

    def test_internal_block_with_allocated_successor(self):
        f=Fake()
        head=f.rep
        first=0xfef800
        gap_prev=0xfef7c0
        after=0xff1000
        f.mem[OBJECT+12]=first
        for i,w in enumerate((gap_prev,after,0,head)):
            f.mem[first+4*i]=w
        f.mem[gap_prev+4]=first
        f.mem[after]=first
        f.mem[head+8]=first
        c=prepare_general(f)
        self.assertEqual(c.rep,head)
        before=dict(f.mem)
        apply_general(f,c,disposable_confirmed=True)
        self.assertEqual(f.mem[first+12],c.tail)
        self.assertEqual(f.mem[c.tail+8],first)
        restore_never_resumed(f,c)
        self.assertTrue(all(f.mem[k]==v for k,v in before.items()))

    def test_reject_corrupt_cycle(self):
        f=Fake()
        f.mem[f.rep+12]=f.rep
        with self.assertRaises(HeapRejected):
            prepare_general(f)
        self.assertFalse(f.writes)

    def test_requires_paused_and_disposable(self):
        f=Fake()
        c=prepare_general(f)
        with self.assertRaises(HeapRejected):
            apply_general(f,c)
        f.status=0
        with self.assertRaises(HeapRejected):
            apply_general(f,c,disposable_confirmed=True)
        self.assertFalse(f.writes)

    def test_never_rewind_old_heap(self):
        f=Fake()
        c=prepare_general(f)
        apply_general(f,c,disposable_confirmed=True)
        f.mem[OBJECT+12]=f.nf
        with self.assertRaises(HeapRejected):
            restore_never_resumed(f,c)

class LiveGeometryTests(unittest.TestCase):
    def test_actual_jit_single_terminal_block_gap16(self):
        f=Fake()
        f.rep=0x4b2c60
        f.prev=0x4b2c10
        f.mem[OBJECT+12]=f.rep
        for i,w in enumerate((f.prev,END_HEAP,0,0)):
            f.mem[f.rep+4*i]=w
        f.mem[f.prev+4]=f.rep
        before=dict(f.mem)
        c=prepare_general(f)
        self.assertEqual(c.scanned,1)
        self.assertEqual(c.base,0x4b2c80)
        self.assertEqual(c.header,0x4b2c70)
        apply_general(f,c,disposable_confirmed=True)
        self.assertEqual(f.mem[f.prev+4],c.header)
        self.assertEqual(f.mem[OBJECT+12],c.tail)
        self.assertEqual(f.mem[c.header+8],FLAG)
        self.assertEqual(f.mem[c.tail+12],0)
        restore_never_resumed(f,c)
        self.assertTrue(all(f.mem[k]==v for k,v in before.items()))

    def test_already_aligned_gap_zero(self):
        f=Fake()
        f.rep=0x4b2c30
        f.prev=0x4b2c10
        f.mem[OBJECT+12]=f.rep
        for i,w in enumerate((f.prev,END_HEAP,0,0)):
            f.mem[f.rep+4*i]=w
        f.mem[f.prev+4]=f.rep
        c=prepare_general(f)
        self.assertEqual(c.header,f.rep)
        self.assertEqual(c.base,0x4b2c40)
        apply_general(f,c,disposable_confirmed=True)
        self.assertEqual(f.mem[OBJECT+12],c.tail)
        restore_never_resumed(f,c)
        self.assertEqual(f.mem[OBJECT+12],f.rep)

if __name__=='__main__':
    unittest.main()
