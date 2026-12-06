import unittest
from unittest.mock import patch
from . import paused_boot as p
from .test_fileless_entry import VM, ORIGINAL, SHIM
from . import fileless_entry as f

class BootTests(unittest.TestCase):
    def setUp(self):
        x=patch.object(f,'process_identity',side_effect=lambda pid:('generation',pid))
        x.start();self.addCleanup(x.stop)
    def vm(self,pid):
        v=VM(pid);v.m.clear();return v
    def load(self,v):
        v.m.update(VM(v.pid).m)
    def window(self,v):return p.BootWindow(v,v.pid,ORIGINAL)
    def advance(self,w,step):return w.advance_until_loaded(step,max_steps=2,sleep=lambda _:None)
    def test_two_windows_and_one_pin_per_peer(self):
        a,b=self.vm(1),self.vm(2);wa,wb=self.window(a),self.window(b)
        self.advance(wa,lambda:self.load(a));self.advance(wb,lambda:self.load(b))
        self.assertEqual(p.install_pair([wa,wb],SHIM),[wa.lease,wb.lease])
        self.assertEqual(a.block(f.ENTRY,len(SHIM)),SHIM)
        self.assertEqual(b.block(f.ENTRY,len(SHIM)),SHIM)
    def test_already_loaded_rejected(self):
        with self.assertRaisesRegex(RuntimeError,'unloaded'):self.window(VM(1))
    def test_nonzero_context_rejected(self):
        a=self.vm(1);a.m[f.COLD_WORDS[-1]]=1
        with self.assertRaisesRegex(RuntimeError,'unloaded'):self.window(a)
    def test_late_context_rejected(self):
        a=self.vm(1);w=self.window(a)
        def late():self.load(a);a.m[f.COLD_WORDS[-1]]=1
        with self.assertRaisesRegex(RuntimeError,'missed'):self.advance(w,late)
        self.assertFalse(a.writes)
    def test_partial_load_rejected(self):
        a=self.vm(1);w=self.window(a)
        with self.assertRaisesRegex(RuntimeError,'missed'):
            self.advance(w,lambda:a.m.update(zip(f.ANCHORS,f.ANCHOR_WORDS)))
    def test_missing_window_bounded(self):
        a=self.vm(1);w=self.window(a)
        with self.assertRaisesRegex(RuntimeError,'step bound'):self.advance(w,lambda:None)
        self.assertEqual(w.steps,2)
    def test_lease_change_rejected(self):
        a=self.vm(1);w=self.window(a);a.epoch=2
        with self.assertRaisesRegex(RuntimeError,'lease lost'):self.advance(w,lambda:None)
    def test_second_window_required(self):
        a,b=self.vm(1),self.vm(2);wa,wb=self.window(a),self.window(b)
        self.advance(wa,lambda:self.load(a))
        with self.assertRaisesRegex(RuntimeError,'both cold'):p.install_pair([wa,wb],SHIM)
        self.assertFalse(a.writes)
    def test_window_changed_before_install(self):
        a,b=self.vm(1),self.vm(2);wa,wb=self.window(a),self.window(b)
        self.advance(wa,lambda:self.load(a));self.advance(wb,lambda:self.load(b))
        b.m[f.COLD_WORDS[-1]]=1
        with self.assertRaisesRegex(RuntimeError,'changed'):p.install_pair([wa,wb],SHIM)
        self.assertFalse(a.writes)
