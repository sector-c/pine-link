"""Actual live candidate MIPS hashes, without uploading anything to guests."""
import unittest
from research.gt3.automatic_guest_hook_transaction import build, FULL_CANDIDATE_DIGEST, READY_ADDR, STATUS_ADDR
from research.gt3.permanent_core_gate_boot import gate_words, jump, GATE, DISPATCH


class ReconstructedLivePackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.pkg=build()

    def test_full_compiled_package_exact_live_digest(self):
        self.assertEqual(len(self.pkg['code']),2468)
        self.assertEqual(self.pkg['code_sha256'],FULL_CANDIDATE_DIGEST)
        self.assertEqual(self.pkg['installer'],0x004B3340)
        self.assertFalse(self.pkg['safe_for_production'])

    def test_layout_inventory(self):
        self.assertEqual(len(self.pkg['hooks']),13)
        self.assertEqual(len(set(a for a,o,n in self.pkg['hooks'])),13)
        self.assertGreater(READY_ADDR,self.pkg['installer']+632)
        self.assertEqual(READY_ADDR,STATUS_ADDR-4)

    def test_gate_exact_live_digest_and_dispatch(self):
        words=gate_words()
        self.assertEqual(len(words),8)
        self.assertEqual(words[0],0x3c08004b)
        self.assertEqual(jump(3,DISPATCH,GATE),0x0c0a39d8)

    def test_bad_branch_region_and_alignment_rejected(self):
        for op,pc,target in ((1,DISPATCH,GATE),(3,DISPATCH,GATE+2),
                             (3,0x11000000,GATE),(3,DISPATCH+1,GATE)):
            with self.subTest(op=op,pc=pc,target=target),self.assertRaises(ValueError):
                jump(op,pc,target)

if __name__=='__main__': unittest.main()
