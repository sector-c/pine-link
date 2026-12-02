import copy
import unittest

from research.gt3.automatic_install_contract import (
    ADAPTER_DIGEST, EARLY_BIND, HISTORICAL_FULL_DIGEST, derive_inventory,
    summarize_stage_evidence)


def fixture():
    row = dict(staged=True, armed=True, core_gate_verified=True, guest_status=0,
               guest_pointer='0x004B333C', code_sha256=HISTORICAL_FULL_DIGEST,
               guest_hook_count=13, guest_writes_not_yet_executed=True,
               safe_for_production=False)
    return [dict(event='staged', index=i, result=copy.deepcopy(row)) for i in range(2)] + [
        dict(event='host_attached', result=dict(state='active', preinstalled_peers=0, cohort_size=2))]


class ContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = derive_inventory()

    def test_rebuild_exact_base_adapter(self):
        self.assertEqual(self.plan['adapter_bytes'], 1792)
        self.assertEqual(self.plan['adapter_sha256'], ADAPTER_DIGEST)

    def test_thirteen_sites_preserve_early_binding(self):
        addresses = {int(h['address'],16) for h in self.plan['hooks']}
        self.assertEqual(len(addresses), 13)
        self.assertNotIn(EARLY_BIND, addresses)
        self.assertEqual(int(self.plan['preserved_early_binding']['original'],16), 0x0C09B94C)

    def test_never_authorizes_execution(self):
        for key in ('guest_transaction_reconstructed','permanent_gate_reconstructed','safe_to_install'):
            self.assertIs(self.plan[key], False)

    def test_stage_trace_matches(self):
        result = summarize_stage_evidence(fixture())
        self.assertTrue(result['historical_staging_matches'])
        self.assertFalse(result['safe_to_install'])

    def test_wrong_digest_rejected(self):
        rows = fixture(); rows[1]['result']['code_sha256'] = ADAPTER_DIGEST
        self.assertFalse(summarize_stage_evidence(rows)['historical_staging_matches'])

    def test_missing_and_duplicate_peer_rejected(self):
        rows = fixture(); rows[1]['index'] = 0
        self.assertFalse(summarize_stage_evidence(rows)['historical_staging_matches'])
        self.assertFalse(summarize_stage_evidence(rows[1:])['historical_staging_matches'])

    def test_premature_attachment_rejected(self):
        rows = fixture(); rows.insert(1, rows.pop())
        self.assertFalse(summarize_stage_evidence(rows)['historical_staging_matches'])

    def test_premature_installation_rejected(self):
        rows = fixture(); rows[0]['result']['guest_status'] = 2
        self.assertFalse(summarize_stage_evidence(rows)['historical_staging_matches'])


if __name__ == '__main__':
    unittest.main()
