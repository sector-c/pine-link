"""Tests use generated fake bitmap cells, never distributed ROM bytes."""
# SPDX-License-Identifier: GPL-3.0-only
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from adapters.reader import sanwa_fonts
from adapters.reader.print_render import render_job_png


class SanwaFontRuntimeTests(unittest.TestCase):
    def make_fake_flash(self):
        data = bytearray(sanwa_fonts.FLASH_SIZE)
        # All 62 glyph addresses are intact. A synthetic single dot in both
        # family mappings tests the physical record stride and orientation.
        data[(0x0301*128) + 3*4 + 3] |= 0x04  # raw x=26 -> reversed x=5
        data[(0x0981*128) + 3*4 + 2] |= 0x20  # raw x=21 -> reversed x=2
        narrow = sanwa_fonts._records(data, 'narrow')
        wide = sanwa_fonts._records(data, 'wide')
        hashes = {'narrow':hashlib.sha256(narrow).hexdigest(),
                  'wide':hashlib.sha256(wide).hexdigest()}
        return bytes(data),hashes

    def test_32_bit_native_narrow_bank_and_24_bit_wide_bank(self):
        data, hashes = self.make_fake_flash()
        with patch.dict(sanwa_fonts.BANK_SHA256, hashes):
            font = sanwa_fonts.SanwaFlash(data)
            narrow = font.glyph('A')
            wide = font.glyph('\uff21', fullwidth=True)
            self.assertEqual((len(narrow),len(narrow[0])),(24,12))
            self.assertEqual((len(wide),len(wide[0])),(24,24))
            self.assertEqual([(x,y) for y,row in enumerate(narrow) for x,p in enumerate(row) if p],[(1,3)])
            self.assertEqual([(x,y) for y,row in enumerate(wide) for x,p in enumerate(row) if p],[(2,3)])
            self.assertIsNone(font.glyph('!'))
            self.assertIsNone(font.glyph('あ',fullwidth=True))

    def test_zeroing_everything_outside_verified_records_keeps_same_glyphs(self):
        data, hashes = self.make_fake_flash()
        mutable = bytearray(data)
        mutable[0x12345] = 0xfa
        with patch.dict(sanwa_fonts.BANK_SHA256, hashes):
            first = sanwa_fonts.SanwaFlash(bytes(data))
            second = sanwa_fonts.SanwaFlash(bytes(mutable))
            self.assertEqual(first.glyph('A'), second.glyph('A'))
            self.assertEqual(first.glyph('\uff21',fullwidth=True),second.glyph('\uff21',fullwidth=True))

    def test_renderer_can_use_native_or_fallback_without_protocol_changes(self):
        data, hashes = self.make_fake_flash()
        record={'schema':'cta-print-job-v2','passes':[
            {'mode':'0','bufferControl':'0','offset':0,'data':[ord('A')], 'glyphs':{}}
        ]}
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'flash.bin'
            path.write_bytes(data)
            with patch.dict(sanwa_fonts.BANK_SHA256, hashes):
                with_rom=render_job_png(record,sanwa_flash=path)
                without_rom=render_job_png(record,sanwa_flash=Path(directory)/'missing.bin')
            self.assertTrue(with_rom.startswith(b'\x89PNG\r\n\x1a\n'))
            self.assertNotEqual(with_rom,without_rom)

    def test_bad_or_missing_flash_is_not_fatal(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'bad.bin'
            path.write_bytes(b'not a valid ROM')
            self.assertIsNone(sanwa_fonts.load_font(path))
            self.assertIsNone(sanwa_fonts.load_font(Path(directory)/'not-present.bin'))

if __name__=='__main__':
    unittest.main()
