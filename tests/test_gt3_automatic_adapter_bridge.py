"""Regression for correct 64-byte aligned GT3 auto-bootstrap + existing adapter."""
import unittest
from research.gt3 import automatic_adapter_bridge as m

class TestAutomaticAdapterBridge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest=m.build_manifest()

    def test_shim_and_adapter_disjoint(self):
        self.assertEqual(m.SHIM+48,m.ADAPTER)
        self.assertEqual(m.ADAPTER+m.LENGTH,m.HEAP_BASE)
        self.assertEqual(m.HEAP_START&15,12)

    def test_exact_32k_native_arena(self):
        a=m.admission()
        self.assertEqual((a.base,a.size),(0x004B2C40,0x8000))
        self.assertEqual(a.mailbox,0x004B3C40)

    def test_real_relocated_guest(self):
        x=self.manifest
        self.assertLessEqual(x['adapter_code_bytes'],0x1000)
        self.assertEqual(x['worker_entry'],'late-pfim')
        self.assertTrue(x['adapter_code_sha256'])

    def test_fourteen_hooks_keep_bootstrap_dispatch_independent(self):
        x=self.manifest
        self.assertEqual(x['hook_count'],14)
        hooks={int(h['address'],16) for h in x['hooks']}
        self.assertEqual(len(hooks),14)
        self.assertNotIn(m.DISPATCH,hooks)
        self.assertIn(m.EARLY_BINDING,hooks)

    def test_fail_closed_until_hot_hooks_and_transport_verified(self):
        self.assertFalse(self.manifest['safe_to_hot_install'])
        self.assertFalse(self.manifest['safe_to_race'])
        self.assertTrue(self.manifest['early_bind_was_already_executed_at_menu'])

if __name__=='__main__':
    unittest.main()
