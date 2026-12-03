"""Offline integration checks for the automatic-reservation GT3 layout."""
import unittest
from pathlib import Path
from research.gt3 import automatic_adapter_plan as a


class AutomaticAdapterPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest=a.build_plan()

    def test_reserved_arena_covers_full_adapter_plus_prefix_shim(self):
        arena=a.assert_layout()
        self.assertEqual(arena.base,0x004B2C40)
        self.assertEqual(arena.size,32768)
        self.assertEqual(a.GUEST_SHIM+48,arena.base)
        self.assertEqual(arena.base+arena.size,a.NEW_HEAP_BASE)
        self.assertEqual((a.NEW_HEAP_START+15)&~15,a.NEW_HEAP_BASE)

    def test_relocated_guest_builds_with_original_late_worker(self):
        r=self.manifest
        self.assertEqual(r['worker_entry'],'late-pfim')
        self.assertEqual(r['code_bytes'],1792)
        self.assertEqual(r['mailbox'],'0x004B3C40')
        self.assertTrue(r['entry'].startswith('0x004B'))

    def test_exact_fourteen_hooks_no_dispatch_conflict(self):
        hooks=self.manifest['hooks']
        self.assertEqual(len(hooks),14)
        addresses={int(h['address'],16) for h in hooks}
        self.assertEqual(len(addresses),14)
        self.assertNotIn(a.DISPATCH,addresses)
        self.assertIn(0x00102AC8,addresses)

    def test_original_early_binding_is_not_claimed_to_run_again(self):
        self.assertTrue(self.manifest['early_binding_already_executed_on_menu_entry'])
        self.assertFalse(self.manifest['ready_for_race'])
        self.assertEqual(self.manifest['status'],'OFFLINE_VALIDATED_ONLY')

    def test_original_binary_builds_twelve_word_handoff(self):
        boot=Path('/mnt/data/gt3-automatic-bootstrap/PBPX-original.elf')
        core=Path('/mnt/data/gt3-current/CORE-original-decoded.bin')
        if not boot.exists() or not core.exists():
            self.skipTest('private test originals not available in generic checkout')
        changes=a.patch_words(boot.read_bytes(),core.read_bytes())
        self.assertEqual(len(changes),13)
        self.assertEqual(changes[0],(0x01000650,0x0C406DE3))
        self.assertIn((0x0101B78C+3*4,0x3529AC3C),changes)
        self.assertIn((0x0101B78C+8*4,0x3529CB04),changes)

    def test_mismatched_original_rejected(self):
        with self.assertRaisesRegex(ValueError,'unrecognized boot ELF'):
            a.patch_words(b'wrong',b'wrong')

    def test_shim_end_and_game_heap_cannot_overlap(self):
        self.assertLess(a.GUEST_SHIM,a.GUEST_BASE)
        self.assertEqual(a.GUEST_BASE+a.ADAPTER_SIZE,a.NEW_HEAP_BASE)
        self.assertLess(a.MARKER,a.NEW_HEAP_BASE)


if __name__=='__main__':unittest.main()
