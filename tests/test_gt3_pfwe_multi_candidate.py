"""Offline only: no PINE writes, emulator processes or generated patch files."""
import struct
import unittest

from research.gt3.native_retirement_candidate import build_retiring_commit
from research.gt3.build_guest import Arena
from research.gt3.pfwe_multi_candidate import (
    UnsafeNativeCandidate, plan_original_callback_args, offline_image_with_edits,
)


def original(base=0x00933580, generation=2351035783, boot=0x006F5540):
    return build_retiring_commit(Arena(base,0x8000),generation,boot)[0]


class OriginalCallbackArgsTests(unittest.TestCase):
    def test_exact_original_guest_image_allows_four_offline_edits(self):
        base=0x00933580
        image=original(base)
        edits=plan_original_callback_args(image,base,confirm_disposable=True)
        self.assertEqual(len(edits),4)
        self.assertEqual([hex(e.original) for e in edits],
                         ['0x15ae002a','0x15ae0026','0x2404ffff','0x2406004c'])
        self.assertEqual([hex(e.proposed) for e in edits],
                         ['0x0','0x0','0x8d840a04','0x8d860a08'])
        edited=offline_image_with_edits(image,base,edits)
        differing=[x for x in range(0,len(image),4) if image[x:x+4]!=edited[x:x+4]]
        self.assertEqual(differing,[e.address-base for e in edits])
        self.assertEqual(len(edited),3952)
        self.assertEqual(image,original(base))  # no mutation of baseline

    def test_requires_explicit_bool_not_merely_truthy(self):
        src=original()
        for opt in (False, 1, 'yes', None):
            with self.subTest(opt=opt), self.assertRaises(UnsafeNativeCandidate):
                plan_original_callback_args(src,0x00933580,confirm_disposable=opt)

    def test_base_relocation_and_distinct_generation(self):
        for base,generation,boot in ((0x00933580,2351035783,0x006F5540),
                                     (0x00996F40,2351035784,0x0098EF00)):
            with self.subTest(base=hex(base)):
                src=original(base,generation,boot)
                edits=plan_original_callback_args(src,base,confirm_disposable=True)
                self.assertTrue(all(base<=e.address<base+3952 for e in edits))
                self.assertEqual(len(offline_image_with_edits(src,base,edits)),3952)

    def test_original_guards_must_match_exactly(self):
        base=0x00933580;src=original(base)
        edits=plan_original_callback_args(src,base,confirm_disposable=True)
        for e in edits:
            changed=bytearray(src)
            struct.pack_into('<I',changed,e.address-base,0)
            with self.subTest(e=e),self.assertRaises(UnsafeNativeCandidate):
                plan_original_callback_args(bytes(changed),base,confirm_disposable=True)

    def test_source_length_and_coordinates_rejected(self):
        src=original()
        for bad_base in (0,0x00933581,0x02000000,1.5):
            with self.subTest(bad_base=bad_base),self.assertRaises(UnsafeNativeCandidate):
                plan_original_callback_args(src,bad_base,confirm_disposable=True)
        for bad_src in (src[:-4],src+b'\0'*4,bytearray(src)):
            with self.subTest(length=len(bad_src)),self.assertRaises(UnsafeNativeCandidate):
                plan_original_callback_args(bad_src,0x00933580,confirm_disposable=True)

    def test_cannot_reapply_or_accept_corrupt_source(self):
        base=0x00933580;src=original(base)
        edits=plan_original_callback_args(src,base,confirm_disposable=True)
        changed=offline_image_with_edits(src,base,edits)
        with self.assertRaises(UnsafeNativeCandidate):
            offline_image_with_edits(changed,base,edits)
        with self.assertRaises(UnsafeNativeCandidate):
            plan_original_callback_args(changed,base,confirm_disposable=True)


if __name__=='__main__':
    unittest.main()
