import json
from pathlib import Path
import unittest
from research.gt3.hook_audit import AuditRejected
from research.gt3.live_hook_probe import IDENTITY, targets, once, wait_for_original_code

PLAN=json.loads((Path(__file__).resolve().parents[1]/'research/gt3/native-patch-plan.json').read_text())

class Fake:
    def __init__(self):
        self.expected=targets(PLAN)
        self.values=dict(self.expected)
        self.identity=IDENTITY
        self.status=0
        self.reads=0
    def info(self):return self.identity,self.status
    def read(self,addr):
        self.reads+=1
        return self.values[addr]
    def write_block(self,*a,**k):raise AssertionError('never write')

class ProbeTests(unittest.TestCase):
    def test_24_original_anchors(self):
        p=Fake();self.assertEqual(len(p.expected),24)
        self.assertTrue(once(p,p.expected));self.assertEqual(p.reads,48)
    def test_game_identity_before_code_load_is_not_success(self):
        p=Fake();p.values={address:0 for address in p.expected}
        self.assertFalse(once(p,p.expected))
    def test_wrong_revision_fails_early(self):
        p=Fake();p.identity=('pbpx-95503','00000000','1.10')
        with self.assertRaises(AuditRejected):once(p,p.expected)
        self.assertEqual(p.reads,0)
    def test_paused_vm_waits(self):
        p=Fake();p.status=1
        self.assertFalse(once(p,p.expected));self.assertEqual(p.reads,0)
    def test_wait_until_original_code_arrives(self):
        p=Fake();p.values={address:0 for address in p.expected}
        i=0
        def sleep(_):
            nonlocal i
            i+=1;p.values=dict(p.expected)
        self.assertTrue(wait_for_original_code(p,p.expected,20,sleep=sleep,clock=lambda:0))
        self.assertEqual(i,1)
    def test_timeout_fails_closed(self):
        p=Fake();p.values={address:0 for address in p.expected}
        self.assertFalse(wait_for_original_code(p,p.expected,0,clock=lambda:0))

if __name__=='__main__':unittest.main()
