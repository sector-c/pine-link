"""Consolidated font-only Sanwa pack: runtime, integrity and print compatibility."""
# SPDX-License-Identifier: GPL-3.0-only
from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile, ZIP_DEFLATED

from adapters.reader import sanwa_fonts
from adapters.reader.print_render import render_job_png


PACK = sanwa_fonts.FONT_DIR / sanwa_fonts.PACK_FILE


class SanwaFontPackTests(unittest.TestCase):
    def test_pack_is_shipped_in_the_reader_font_folder(self):
        self.assertTrue(PACK.is_file())
        self.assertLess(PACK.stat().st_size, sanwa_fonts.FLASH_SIZE)
        with ZipFile(PACK) as archive:
            self.assertEqual(set(archive.namelist()), {'manifest.json', *sanwa_fonts.PACK_RECORDS})
            info = json.loads(archive.read('manifest.json'))
            self.assertEqual(info['magic'], 'PiNE.SANWA.FONT.PACK')
            self.assertEqual(info['schema_version'], 1)
            self.assertEqual(info['resident']['records_count'], 278)
            self.assertEqual(info['flash']['slots_count'], 6941)

    def test_default_and_explicit_loader_use_the_same_font_pack(self):
        auto_flash, auto_resident = sanwa_fonts.load_font(), sanwa_fonts.load_resident()
        self.assertIsNotNone(auto_flash)
        self.assertIsNotNone(auto_resident)
        self.assertIs(auto_flash, sanwa_fonts.load_font(PACK))
        self.assertIs(auto_resident, sanwa_fonts.load_resident(PACK))
        self.assertEqual(auto_flash.valid_banks, frozenset(('narrow', 'wide')))
        self.assertTrue(auto_flash.jis_verified_source)
        self.assertIsNotNone(auto_flash.glyph('A'))
        self.assertIsNotNone(auto_flash.glyph('Ａ', fullwidth=True))
        self.assertIsNotNone(auto_flash.glyph('ア', fullwidth=True))
        self.assertIsNotNone(auto_resident.glyph('A'))
        self.assertIsNotNone(auto_resident.glyph('ｱ'))
        self.assertIsNotNone(auto_resident.double_digit('7'))
        self.assertIsNone(auto_flash.glyph('🚀', fullwidth=True))

    def test_corrupted_bitmap_record_is_rejected_not_rendered(self):
        with ZipFile(PACK) as origin:
            entries = {name: origin.read(name) for name in origin.namelist()}
        mutated = bytearray(entries['flash24x32_rows.bin'])
        mutated[173] ^= 0x20
        entries['flash24x32_rows.bin'] = bytes(mutated)
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / 'crp-1231br-fonts.bin'
            with ZipFile(bad, 'w', compression=ZIP_DEFLATED) as archive:
                for name, payload in entries.items():
                    archive.writestr(name, payload)
            self.assertIsNone(sanwa_fonts.load_font(bad))
            self.assertIsNone(sanwa_fonts.load_resident(bad))

    def test_non_font_binary_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'invalid.bin'
            p.write_bytes(b'NOT A FONT\x00\x01')
            self.assertIsNone(sanwa_fonts.load_font(p))
            self.assertIsNone(sanwa_fonts.load_resident(p))

    def test_render_auto_discovery_matches_explicit_font_pack(self):
        record = {'schema': 'cta-print-job-v2', 'passes': [{
            'mode': '0', 'bufferControl': '0', 'offset': 1,
            'printConditionsRaw': [0x37, 0x30, 0x30, 0x30, 0x30, 0x30],
            'data': list(b'A1' + 'アリエス'.encode('shift_jis') + b'\r' + b'\x1bg\x05'),
            'glyphs': {'5': [255] * 72},
        }]}
        self.assertEqual(render_job_png(record), render_job_png(
            record, sanwa_flash=PACK, sanwa_resident=PACK))


if __name__ == '__main__':
    unittest.main()
