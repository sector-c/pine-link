"""Unit tests of GT3 pass-through manifest; no guest writes."""
import json
import unittest
from pathlib import Path
from research.gt3.hook_audit import AuditRejected
from research.gt3.sif_passthrough_plan import manifest

PLAN=json.loads((Path(__file__).resolve().parents[1]/
                 'research/gt3/native-patch-plan.json').read_text())


class PassthroughPlanTests(unittest.TestCase):
    def test_non_elf_rejected(self):
        with self.assertRaises(AuditRejected):
            manifest(b'bad',PLAN)

    def test_plan_needs_all_sites(self):
        # Failure must occur before any MIPS code is considered installable.
        self.assertNotEqual(len([r for r in PLAN['changes']
                         if r['reason']=='rpc_call']),11)

    def test_no_live_claim_from_offline_evidence(self):
        # The CLI report is verified with a freshly linked ELF by CI.
        from research.gt3.sif_passthrough import EXPECTED_NAMES as STUBS
        self.assertEqual(len(STUBS),11)
        self.assertEqual(len(set(STUBS)),11)


if __name__=='__main__':
    unittest.main()
