import unittest
from unittest.mock import patch
from research.gt3.fileless_dynamic_guest import build_dynamic_guest
from research.gt3.late_allocator_relocation import LateAllocationRejected
import tests.test_gt3_automatic_transaction_candidate as interpreter


class DynamicGuestTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases=[build_dynamic_guest(base) for base in (0x01d205c0,0x0098ef00,0x009c4100)]

    def test_relocates_native_mailbox_status_and_hooks(self):
        fingerprints=set()
        for p in self.cases:
            base=p['native_pointer'];fingerprints.add(p['code_sha256'])
            self.assertEqual(len(p['code']),2468)
            self.assertEqual(p['installer'],base+1792)
            self.assertEqual(p['ready_address'],base+0xff8)
            self.assertEqual(p['status_address'],base+0xffc)
            self.assertEqual(p['mailbox'],base+0x1000)
            self.assertEqual(len(p['hooks']),13)
            self.assertNotIn(0x00102ac8,{a for a,old,new in p['hooks']})
            self.assertFalse(p['production_ready'])
        self.assertEqual(len(fingerprints),3)

    def run_transaction(self,p,**kwargs):
        with patch.object(interpreter,'ENTRY',p['installer']),\
             patch.object(interpreter,'READY',p['ready_address']),\
             patch.object(interpreter,'STATUS_ADDR',p['status_address']):
            return interpreter.run({'code':p['transaction'],'hooks':p['hooks']},**kwargs)

    def test_linked_guest_installs_thirteen_sites_correctly(self):
        for p in self.cases:
            with self.subTest(base=hex(p['native_pointer'])):
                end,mem,events,before,after=self.run_transaction(p)
                self.assertEqual(end,'stock')
                self.assertEqual(mem[p['status_address']],2)
                self.assertEqual([e for e in events if e[0]=='cache'],[('cache',0),('cache',2)])
                self.assertEqual([e for e in events if e[0]=='store' and e[1] in {a for a,_,_ in p['hooks']}],
                                 [('store',a,new) for a,old,new in p['hooks']])
                for reg in (4,5,6,7,16,17,18,19,29,31):
                    self.assertEqual(before[reg],after[reg])

    def test_repeat_entry_does_not_rewrite_original_code(self):
        for p in self.cases:
            end,mem,events,_,_=self.run_transaction(p,state=2)
            self.assertEqual((end,mem[p['status_address']],events),('stock',2,[]))

    def test_corrupt_original_hook_prevents_all_hook_writes(self):
        for p in self.cases:
            a,old,new=p['hooks'][5]
            end,mem,events,_,_=self.run_transaction(p,corrupt={a:old^1})
            self.assertEqual(end,'fault')
            self.assertEqual(mem[p['status_address']],3)
            self.assertFalse(any(x[0]=='store' and x[1] in {row[0] for row in p['hooks']} for x in events))

    def test_corrupt_ready_pointer_fails_closed(self):
        p=self.cases[0]
        end,mem,events,_,_=self.run_transaction(p,corrupt={p['ready_address']:0})
        self.assertEqual((end,mem[p['status_address']]),('fault',3))
        self.assertFalse(any(x[0]=='store' and x[1] in {row[0] for row in p['hooks']} for x in events))

    def test_alignment_and_arena_limits(self):
        for base in (0x01d205c4,0x02000000,0x004b2c10):
            with self.subTest(base=hex(base)),self.assertRaises(ValueError):
                build_dynamic_guest(base)


if __name__=='__main__':unittest.main()
