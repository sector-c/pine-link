"""Offline-only ABI and relocation tests; no emulator or guest RAM access."""
import shutil
import struct
import unittest

from research.gt3.native_reserved_bootstrap_marker import build_marker


class NativeReservedMarkerValidation(unittest.TestCase):
    def test_disallowed_native_addresses(self):
        for addr in (None, True, -1, 0, 0x0049ED40, 0x4b2c81,
                     0x01f00000, 0x100000000):
            with self.subTest(addr=addr), self.assertRaises(ValueError):
                build_marker(addr)


@unittest.skipUnless(shutil.which('clang') and shutil.which('ld.lld'),
                     'MIPS cross toolchain required')
class NativeReservedMarkerBuild(unittest.TestCase):
    def test_two_relocations_preserve_prologue_and_restore(self):
        first, second = 0x004B2C80, 0x00FCF840
        a, b = build_marker(first), build_marker(second)
        self.assertEqual((len(a), len(b)), (1024, 1024))
        self.assertNotEqual(a, b)
        for base, code in ((first, a), (second, b)):
            words = struct.unpack('<256I', code)
            state = base + 0x200
            self.assertEqual(words[0], 0xFFB00000)
            self.assertIn(0x3C080000 | (state >> 16), words)
            self.assertIn(0x35080000 | (state & 0xFFFF), words)
            self.assertIn(0x3C095155, words)
            self.assertIn(0x35294254, words)
            self.assertIn(0x3C080026, words)
            self.assertIn(0x3508C3AC, words)
            self.assertIn(0x3C09FFB0, words)
            self.assertIn(0x08000000 | ((0x0026C3B4 >> 2) & 0x03FFFFFF), words)
            self.assertEqual(words[0x200 // 4], 0)
            self.assertNotIn(0x3508F000, words)
            self.assertNotIn(0x3C080049, words)
