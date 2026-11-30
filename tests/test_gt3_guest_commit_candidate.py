"""Only tests the opt-in, offline guest-commit research build and ABI."""
import json
import shutil
import struct
import unittest
from pathlib import Path

from research.gt3.build_guest import Arena, load_segment
from research.gt3.full_driver_plan import integration_plan
from research.gt3.guest_commit_candidate import (
    ADAPTER_BYTES, COMMIT_ENTRY_OFFSET, build_bootstrap, build_commit, fnv1a,
)
from research.gt3.pfwe_handoff_candidate import build_handoff_guest


class ChecksumTests(unittest.TestCase):
    def test_fnv1a_known_vectors(self):
        self.assertEqual(fnv1a(b''), 0x811c9dc5)
        self.assertEqual(fnv1a(b'hello'), 0x4f9f2cab)

    def test_bad_generation_rejected_without_build(self):
        for value in (0, -1, 0x100000000, True, 1.1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                build_commit(Arena(0xac4140, 0x8000), value)

    def test_arena_required(self):
        with self.assertRaises(TypeError):
            build_commit(None, 7)


@unittest.skipUnless(shutil.which('clang') and shutil.which('ld.lld'),
                     'MIPS cross tools required')
class GuestCommitBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.arena = Arena(0xac4140, 0x8000)
        cls.generation = 2151050042  # exact prior live PINE-only test generation
        cls.raw, cls.code, cls.hooks, cls.symbols, cls.checksum = build_commit(
            cls.arena, cls.generation)

    def test_exact_original_pfwe_prefix_preserved(self):
        base = build_handoff_guest(self.arena, generation=self.generation)
        _, original = load_segment(base, self.arena)
        self.assertEqual(len(original), ADAPTER_BYTES)
        self.assertEqual(self.code[:ADAPTER_BYTES], original)
        self.assertEqual(len(self.code), 3472)
        self.assertEqual(self.checksum, 0xca4d9ab7)
        self.assertEqual(fnv1a(original), self.checksum)

    def test_audited_exact_fourteen_hook_rows(self):
        base = build_handoff_guest(self.arena, generation=self.generation)
        plan = json.loads((Path(__file__).resolve().parents[1]
                          / 'research/gt3/native-patch-plan.json').read_text())
        expected = integration_plan(base, plan, worker_entry='late-pfim')
        rows = tuple((int(h['address'], 16), int(h['original'], 16),
                      int(h['proposed'], 16)) for h in expected['hooks'])
        self.assertEqual(self.hooks, rows)
        self.assertEqual(len({a for a, _, _ in rows}), 14)
        off = self.symbols['guest_commit_table'] - self.arena.base
        recorded = struct.pack('<' + 'I' * (len(rows) * 3),
                               *(word for row in rows for word in row))
        self.assertEqual(self.code[off:off + len(recorded)], recorded)

    def test_commit_entry_and_image_inside_allocated_block(self):
        self.assertEqual(self.symbols['guest_commit_once'],
                         self.arena.base + COMMIT_ENTRY_OFFSET)
        self.assertLess(len(self.code), 0x1000)
        self.assertEqual(load_segment(self.raw, self.arena)[1], self.code)
        self.assertTrue(self.arena.base <= self.symbols['native_ignore']
                        < self.arena.base + ADAPTER_BYTES)

    def test_generation_is_not_reused_implicitly(self):
        _, other, hooks, _, digest = build_commit(self.arena, self.generation + 1)
        self.assertNotEqual(self.code, other)
        self.assertNotEqual(self.checksum, digest)
        self.assertEqual(tuple(a for a, _, _ in self.hooks),
                         tuple(a for a, _, _ in hooks))

    def test_relocatable_native_reservation(self):
        new_arena = Arena(0x98ef00, 0x8000)
        _, image, hooks, symbols, checksum = build_commit(
            new_arena, self.generation)
        self.assertEqual(len(image), 3472)
        self.assertEqual(len(hooks), 14)
        self.assertEqual(symbols['guest_commit_once'],
                         new_arena.base + COMMIT_ENTRY_OFFSET)
        self.assertNotEqual(checksum, self.checksum)

    def test_bootstrap_exact_1k_code_cave(self):
        raw = build_bootstrap(confirm_disposable=True)
        phoff = struct.unpack_from('<I', raw, 28)[0]
        typ, off, va, pa, filesz, memsz, flags, align = struct.unpack_from(
            '<8I', raw, phoff)
        self.assertEqual((typ, va, pa, filesz, memsz, flags),
                         (1, 0x0049ed40, 0x0049ed40, 1024, 1024, 5))
        self.assertEqual(struct.unpack_from('<I', raw, off)[0], 0xffb00000)


if __name__ == '__main__':
    unittest.main()
