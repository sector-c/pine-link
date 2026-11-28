import struct
import unittest

from research.gt3.build_guest import Arena, build, load_segment


class ArenaTests(unittest.TestCase):
    def test_layout(self):
        a = Arena(0x01d205c0, 0x8000)
        self.assertEqual(a.mailbox, a.base + 0x1000)
        self.assertEqual(a.stack, a.base + 0x3000)
        self.assertLessEqual(a.stack + 0x4000, a.base + a.size)

    def test_invalid_arena(self):
        for base, size in ((0x01d205c0, 4096), (0x00200000, 32768),
                           (0x004B2C00, 32768), (0x01801001, 32768),
                           (0x01ffc000, 32768), (0x01801000, 32769)):
            with self.subTest(base=base, size=size), self.assertRaises(ValueError):
                Arena(base, size)


class LegacyLayoutTests(unittest.TestCase):
    def test_legacy_rejects_arbitrary_arena(self):
        with self.assertRaisesRegex(ValueError, 'legacy modified-core layout'):
            build(Arena(0x01801000, 0x8000), '/tmp/unused.elf',
                  legacy_modified_core=True)

    def test_legacy_rejects_cooperative_stop_without_building(self):
        with self.assertRaisesRegex(ValueError, 'legacy modified-core layout'):
            build(Arena(0x004C0000, 0x8000), '/tmp/unused.elf',
                  cooperative_stop=True, legacy_modified_core=True)


class SegmentTests(unittest.TestCase):
    def setUp(self):
        self.a = Arena(0x01d205c0, 0x8000)
        self.raw = bytearray(96)
        self.raw[:6] = b'\x7fELF\x01\x01'
        struct.pack_into('<HH', self.raw, 16, 2, 8)
        struct.pack_into('<II', self.raw, 24, self.a.base, 52)
        struct.pack_into('<HH', self.raw, 42, 32, 1)
        struct.pack_into('<8I', self.raw, 52, 1, 84, self.a.base,
                         self.a.base, 12, 12, 5, 64)

    def test_valid(self):
        self.assertEqual(load_segment(self.raw, self.a), (self.a.base, bytes(12)))

    def test_truncation(self):
        for n in (50, 60, 95):
            with self.subTest(n=n), self.assertRaises(ValueError):
                load_segment(self.raw[:n], self.a)

    def test_wrong_segment(self):
        for offset, value in ((52, 2), (56, 52), (60, self.a.base+64),
                              (68, 0x1004), (72, 16), (76, 7)):
            raw = bytearray(self.raw)
            struct.pack_into('<I', raw, offset, value)
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                load_segment(raw, self.a)
