"""Focused offline relocation tests. No PINE connection or guest writes."""
from pathlib import Path
import shutil
import struct
import unittest

from research.gt3.native_reserved_bootstrap import build_reserved_bootstrap


class ReservedBootstrapAdmission(unittest.TestCase):
    def test_disallow_frame_buffer_and_unaligned_unowned_sites(self):
        for value in (None, True, 0, -1, 0x0049ED40, 0x0049F000,
                      0x004B2C81, 0x01F00000, 0x100000000):
            with self.subTest(value=value), self.assertRaises(ValueError):
                build_reserved_bootstrap(value)

    def test_source_has_no_statically_borrowed_frame_mailbox(self):
        p = Path(__file__).resolve().parents[1] / 'research/gt3/guest/native_alloc_reserved_pineonly.S'
        code = p.read_text().split('.set noreorder', 1)[1]
        self.assertNotIn('0x0049ed40', code.lower())
        self.assertNotIn('0x0049f000', code.lower())
        self.assertNotIn('ori $12,$12,0xf000', code.lower())


@unittest.skipUnless(shutil.which('clang') and shutil.which('ld.lld'),
                     'MIPS cross-toolchain required')
class ReservedBootstrapBuild(unittest.TestCase):
    def test_two_relations_preserve_prologue_and_guest_state(self):
        code1 = build_reserved_bootstrap(0x004B2C80)
        code2 = build_reserved_bootstrap(0x00FCF840)
        self.assertEqual(len(code1), 1024)
        self.assertEqual(len(code2), 1024)
        self.assertNotEqual(code1, code2)
        for base, code in ((0x004B2C80, code1), (0x00FCF840, code2)):
            words = struct.unpack('<256I', code)
            state = base + 0x2c0
            self.assertEqual(words[0], 0xFFB00000)
            self.assertIn(0x3C0C0000 | (state >> 16), words)
            self.assertIn(0x358C0000 | (state & 0xffff), words)
            self.assertEqual(words[0x2d0 // 4], 0x47543341)
