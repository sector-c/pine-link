"""Tests for read-only original GT3 bootstrap handoff audit."""
import os
from pathlib import Path
import tempfile
import unittest
import struct

from research.gt3 import bootstrap_handoff_audit as boot


class BootstrapHandoffAuditTests(unittest.TestCase):
    def test_jal_finder(self):
        image=bytearray(32)
        struct.pack_into('<I',image,0,0x0c000000 | (0x01016f70>>2))
        struct.pack_into('<I',image,4,0x0c000000 | (0x010049c8>>2))
        self.assertEqual(boot.find_jal(image,0x01016f70),[boot.BASE])
        self.assertEqual(boot.find_jal(image,0x010049c8),[boot.BASE+4])

    def test_bad_bootloader_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'PBPX_955.03'
            p.write_bytes(b'fake ELF')
            with self.assertRaisesRegex(ValueError,'unsupported original'):
                boot.image_bytes(p)
        with self.assertRaisesRegex(ValueError,'invalid boot payload'):
            boot.audit(b'broken')

    def test_invalid_word_address_rejected(self):
        with self.assertRaisesRegex(ValueError,'invalid boot address'):
            boot.word(b'\0'*64,boot.BASE+3)
        with self.assertRaisesRegex(ValueError,'invalid boot address'):
            boot.word(b'\0'*64,boot.BASE+64)

    @unittest.skipUnless(os.getenv('GT3_ORIGINAL_BOOT'),'private original PBPX_955.03 only')
    def test_original_bootloader_handoff(self):
        report=boot.audit(boot.image_bytes(os.environ['GT3_ORIGINAL_BOOT']))
        self.assertEqual(report['original_execps2_handoff_call'],'0x01000650')
        self.assertEqual(report['original_execps2_handoff_word'],'0x0c405bdc')
        self.assertFalse(report['guest_bootstrap_ownership_proven'])


if __name__=='__main__':
    unittest.main()
