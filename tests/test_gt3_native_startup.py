"""Synthetic startup contract tests; never connects to an emulator."""
from dataclasses import replace
import unittest

from hub.gt3_native_startup import NativeAllocatorStartup, PeerStartup, Phase


class NativeStartupTests(unittest.TestCase):
    def setUp(self):
        self.ids = ('owned-A', 'owned-B')
        self.startup = NativeAllocatorStartup(self.ids)
        self.boot = PeerStartup(original_running=True, input_owned=True, arcade_ilink_selected=True)
        self.allocated = replace(self.boot, native_allocation_verified=True)
        self.armed = replace(self.allocated, package_staged=True, host_armed=True)
        self.ready = replace(self.armed, installed=True, worker_ready=True)

    def see(self, a, b=None):
        return self.startup.observe(self.ids, (a, a if b is None else b))

    def test_full_sequence_requires_both_workers(self):
        self.assertEqual(self.see(self.boot).phase, Phase.ALLOCATION)
        self.assertEqual(self.see(self.allocated, self.boot).phase, Phase.ALLOCATION)
        self.assertEqual(self.see(self.allocated).phase, Phase.ARM)
        self.assertEqual(self.see(self.armed, self.allocated).phase, Phase.ARM)
        self.assertEqual(self.see(self.armed).phase, Phase.INSTALL)
        self.assertFalse(self.see(self.ready, self.armed).ready)
        self.assertTrue(self.see(self.ready).ready)
        self.assertEqual(self.see(replace(self.ready, input_owned=False)).phase, Phase.ACTIVE)

    def test_no_adoption_of_existing_installation(self):
        self.assertEqual(self.see(self.allocated).phase, Phase.FAILED)
        self.assertEqual(self.see(self.boot).phase, Phase.FAILED)

    def test_both_original_boot_and_menu_required(self):
        self.assertEqual(self.see(self.boot, replace(self.boot, arcade_ilink_selected=False)).phase, Phase.BOOT)
        self.assertEqual(self.see(self.boot, replace(self.boot, original_running=False)).phase, Phase.BOOT)
        self.assertEqual(self.see(self.boot, replace(self.boot, input_owned=False)).phase, Phase.BOOT)

    def test_no_premature_staging(self):
        self.see(self.boot)
        self.assertEqual(self.see(self.armed, self.allocated).phase, Phase.FAILED)

    def test_input_loss_fails_closed(self):
        self.see(self.boot)
        self.assertEqual(self.see(self.allocated, replace(self.allocated, input_owned=False)).phase, Phase.FAILED)

    def test_no_install_before_complete_arm(self):
        self.see(self.boot)
        self.see(self.allocated)
        self.assertEqual(self.see(self.ready, self.armed).phase, Phase.FAILED)

    def test_process_generation_change_is_terminal(self):
        self.see(self.boot)
        self.assertEqual(self.startup.observe(('owned-A', 'new-B'), (self.allocated, self.allocated)).phase, Phase.FAILED)
        self.assertEqual(self.see(self.boot).phase, Phase.FAILED)

    def test_active_epoch_loss_is_not_a_reconnect(self):
        for row in (self.boot, self.allocated, self.armed, self.ready):
            self.see(row)
        self.assertEqual(self.see(self.ready, self.armed).phase, Phase.FAILED)
        self.assertFalse(self.see(self.ready).ready)

    def test_inconsistent_receipts_rejected(self):
        self.assertEqual(self.see(replace(self.boot, worker_ready=True)).phase, Phase.FAILED)

    def test_distinct_fixed_cohort_required(self):
        for ids in (('A',), ('A', 'A'), tuple(range(9))):
            with self.assertRaises(ValueError):
                NativeAllocatorStartup(ids)


if __name__ == '__main__':
    unittest.main()
