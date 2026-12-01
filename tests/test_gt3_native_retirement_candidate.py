"""Offline-only MIPS build/ABI tests; not stock PCSX2 runtime proof."""
import shutil
import struct
import unittest

from research.gt3.build_guest import Arena
from research.gt3.guest_commit_candidate import build_commit,fnv1a
from research.gt3.native_retirement_candidate import build_retiring_commit

class RetirementInputTests(unittest.TestCase):
    def test_disjoint_arena_required(self):
        arena=Arena(0x00933580,0x8000)
        for bad in (None, True, 0x0049ED40, 0x00933580, 0x009335c0):
            with self.subTest(bad=bad), self.assertRaises((TypeError, ValueError)):
                build_retiring_commit(arena,0x8c21f539,bad)

@unittest.skipUnless(shutil.which('clang') and shutil.which('ld.lld'),
                     'MIPS target toolchain required')
class RetirementBuilderTests(unittest.TestCase):
    def test_full_positive_preserves_exact_pfwe_and_guest_entry(self):
        arena=Arena(0x00933580,0x8000)
        gen=0x8c21f539
        old_raw,old,hooks,old_syms,old_digest=build_commit(arena,gen)
        code,boot,rows,syms,digest=build_retiring_commit(
            arena,gen,0x004b2c80,hold_after=-1)
        self.assertEqual(code[:2736],old[:2736])
        self.assertEqual(digest,old_digest)
        self.assertEqual(len(boot),1024)
        self.assertEqual(len(rows),14)
        self.assertEqual(rows,hooks)
        self.assertEqual(syms['guest_commit_once'],arena.base+0xab0)
        self.assertTrue(arena.base<=syms['guest_bootstrap_retire']
                        <arena.base+len(code))
        self.assertEqual(boot[:4],struct.pack('<I',0xffb00000))
        self.assertLessEqual(len(code),4096)

    def test_midway_rollback_variant_does_not_rewrite_pfwe(self):
        arena=Arena(0x00933580,0x8000)
        gen=0x8c21f539
        positive,*_=build_retiring_commit(arena,gen,0x004b2c80,
                                             hold_after=-1)
        injected,boot,rows,syms,digest=build_retiring_commit(
            arena,gen,0x004b2c80,hold_after=7)
        self.assertEqual(positive[:2736],injected[:2736])
        self.assertEqual(len(rows),14)
        self.assertTrue(syms['guest_commit_once']==arena.base+0xab0)
        self.assertNotEqual(positive,injected)

if __name__ == '__main__':
    unittest.main()
