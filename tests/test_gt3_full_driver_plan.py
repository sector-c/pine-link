"""Synthetic only: no original GT3 media or emulator memory writes."""
import copy
import json
from pathlib import Path
import unittest
from research.gt3.hook_audit import AuditRejected
from research.gt3.full_driver_plan import integration_plan, INTEGRATION
from tests.test_gt3_reloc_hooks import guest_elf

PLAN=json.loads((Path(__file__).resolve().parents[1]/
                 'research/gt3/native-patch-plan.json').read_text())


class FullDriverPlanTests(unittest.TestCase):
    def test_expected_count_and_no_install_permission(self):
        p=integration_plan(guest_elf(),PLAN)
        self.assertEqual(len(p['hooks']),14)
        self.assertEqual(len(set(x['address'] for x in p['hooks'])),14)
        self.assertEqual((p['callrpc_count'],p['checkstat_count'],
                          p['callback_suppression_count'],p['worker_binding_count']),
                         (7,4,2,1))
        self.assertFalse(p['safe_to_install'])
        self.assertFalse(p['native_memory_free_authorized'])

    def test_tampered_original_pfwe_callback_refused(self):
        p=copy.deepcopy(PLAN)
        next(row for row in p['changes'] if row['reason']=='native callback ignore lo')['original']='0xdeadbeef'
        with self.assertRaisesRegex(AuditRejected,'wrong original'):
            integration_plan(guest_elf(),p)

    def test_missing_original_worker_entry_refused(self):
        p=copy.deepcopy(PLAN)
        p['changes']=[x for x in p['changes']
                      if x['reason']!='start native callback worker after binding']
        with self.assertRaisesRegex(AuditRejected,'integration site'):
            integration_plan(guest_elf(),p)

    def test_exact_integration_inventory(self):
        p=integration_plan(guest_elf(),PLAN)
        self.assertEqual(set(x['reason'] for x in p['hooks']) & set(INTEGRATION),
                         set(INTEGRATION))


if __name__=='__main__':
    unittest.main()
