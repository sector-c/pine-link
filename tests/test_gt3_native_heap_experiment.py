"""Synthetic-only paused GT3 allocator metadata transaction tests."""
import unittest
from research.gt3.native_heap_experiment import (OBJECT, MIN_HEAP, END_HEAP,
    VTABLE, FLAG, REQUEST, ALIGN, HeapRejected, prepare, apply,
    restore_without_resume)


class Fake:
    def __init__(self):
        self.status=1
        self.writes=[]
        self.mem={}
        self.rep=0xfcf800
        self.nf=0xf66780
        self.prev=0xf667f0
        for i,x in enumerate((MIN_HEAP,END_HEAP,MIN_HEAP,self.rep,0,VTABLE)):
            self.mem[OBJECT+4*i]=x
        for addr,vals in ((self.rep,(self.prev,END_HEAP,0,self.nf)),
                          (self.nf,(0,0,self.rep,0))):
            for i,x in enumerate(vals):
                self.mem[addr+i*4]=x
        self.mem[self.prev+4]=self.rep

    def info(self):
        return (('pbpx-95503','8aa991b0','1.10'),self.status)

    def words(self,addrs):
        return tuple(self.mem.get(a,0) for a in addrs)

    def write_words(self,items):
        for a,x in items:
            self.writes.append((a,x))
            self.mem[a]=x


class HeapTests(unittest.TestCase):
    def test_paused_host_alloc_and_restore(self):
        p=Fake()
        plan=prepare(p)
        self.assertEqual(plan.base%ALIGN,0)
        self.assertEqual(plan.base,0xfcf840)
        before=dict(p.mem)
        apply(p,plan,disposable_confirmed=True)
        self.assertEqual(p.words((plan.header+8,plan.header+12)),
                         (FLAG,FLAG))
        self.assertEqual(p.words((OBJECT+12,)),(plan.tail,))
        restore_without_resume(p,plan)
        self.assertTrue(all(p.mem[k]==v for k,v in before.items()))
        self.assertTrue(all(p.mem[k]==0 for k in set(p.mem)-set(before)))

    def test_cannot_unpause(self):
        p=Fake()
        p.status=0
        with self.assertRaisesRegex(HeapRejected,'paused'):
            prepare(p)
        self.assertFalse(p.writes)

    def test_requires_explicit_disposable_authorization(self):
        p=Fake()
        plan=prepare(p)
        with self.assertRaises(HeapRejected):
            apply(p,plan)
        self.assertFalse(p.writes)

    def test_reject_corrupted_freelist(self):
        p=Fake()
        p.mem[p.nf+8]=0
        with self.assertRaises(HeapRejected):
            prepare(p)
        self.assertFalse(p.writes)

    def test_reject_torn_prewrite_snapshot(self):
        p=Fake()
        plan=prepare(p)
        p.mem[plan.header]=123
        with self.assertRaises(HeapRejected):
            apply(p,plan,disposable_confirmed=True)
        self.assertFalse(p.writes)

    def test_no_rollback_after_guest_mutation(self):
        p=Fake()
        plan=prepare(p)
        apply(p,plan,disposable_confirmed=True)
        p.mem[OBJECT+12]=plan.tail+16
        with self.assertRaises(HeapRejected):
            restore_without_resume(p,plan)

    def test_wrong_patched_header_prevents_rollback(self):
        p=Fake()
        plan=prepare(p)
        apply(p,plan,disposable_confirmed=True)
        p.mem[plan.header+8]=0
        with self.assertRaises(HeapRejected):
            restore_without_resume(p,plan)


if __name__=='__main__':
    unittest.main()
