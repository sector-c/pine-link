"""DA02 native-reserved bootstrap -> unchanged PFWE guest-commit composition.

Offline-only regression. Does not attach to an emulator or write guest RAM.
A passing result does not grant execution synchronization or user-VM rights.
"""
import hashlib
import shutil
import unittest
from pathlib import Path

from research.gt3.build_guest import Arena, load_segment
from research.gt3.guest_commit_candidate import (
    ADAPTER_BYTES, COMMIT_ENTRY_OFFSET, HOOK_COUNT, build_commit, fnv1a,
)
from research.gt3.native_reserved_bootstrap import build_reserved_bootstrap
from research.gt3.pfwe_handoff_candidate import build_handoff_guest


@unittest.skipUnless(shutil.which("clang") and shutil.which("ld.lld"),
                     "MIPS target clang/LLD required")
class NativeReservedFullIntegration(unittest.TestCase):
    BOOT_BASE = 0x004B2C80
    ADAPTER_BASE = 0x00933580
    GENERATION = 0x8C21F539
    LIVE_CODE_SHA256 = "532e9a7ac0591110f93207490e3766761a9dab9ce1b96dc7f2937fe7ba03bdea"

    def test_native_bootstrap_is_outside_original_receive_frames(self):
        bootstrap = build_reserved_bootstrap(self.BOOT_BASE)
        self.assertEqual(len(bootstrap), 1024)
        self.assertEqual(int.from_bytes(bootstrap[:4], "little"), 0xFFB00000)
        self.assertNotEqual(self.BOOT_BASE, 0x0049ED40)
        self.assertNotEqual(self.BOOT_BASE + 0x2C0, 0x0049F000)

    def test_native_guest_commit_retains_original_pfwe_prefix_and_hooks(self):
        arena = Arena(self.ADAPTER_BASE, 0x8000)
        raw, code, hooks, symbols, digest = build_commit(
            arena, self.GENERATION)
        original = build_handoff_guest(arena, generation=self.GENERATION)
        _, old_code = load_segment(original, arena)
        self.assertEqual(len(old_code), ADAPTER_BYTES)
        self.assertEqual(len(code), 3472)
        self.assertEqual(code[:ADAPTER_BYTES], old_code)
        self.assertEqual(fnv1a(old_code), digest)
        self.assertEqual(symbols["guest_commit_once"],
                         self.ADAPTER_BASE + COMMIT_ENTRY_OFFSET)
        self.assertEqual(len(hooks), HOOK_COUNT)
        self.assertEqual(len({address for address, _, _ in hooks}), 14)
        self.assertEqual(
            hashlib.sha256(code).hexdigest(), self.LIVE_CODE_SHA256)

    def test_native_allocator_generation_relocation_changes_image(self):
        first = Arena(self.ADAPTER_BASE, 0x8000)
        second = Arena(0x0098EF00, 0x8000)
        _, a, hooks_a, _, _ = build_commit(first, self.GENERATION)
        _, b, hooks_b, _, _ = build_commit(second, self.GENERATION)
        self.assertNotEqual(a, b)
        self.assertEqual(tuple(address for address, _, _ in hooks_a),
                         tuple(address for address, _, _ in hooks_b))
        _, changed, hooks_new, _, _ = build_commit(
            first, self.GENERATION + 1)
        self.assertNotEqual(a[:ADAPTER_BYTES], changed[:ADAPTER_BYTES])
        self.assertEqual(tuple(address for address, _, _ in hooks_a),
                         tuple(address for address, _, _ in hooks_new))


if __name__ == "__main__":
    unittest.main()
