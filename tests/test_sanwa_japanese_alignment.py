"""Regression checks for Japanese glyph output and CR80 print registration.

The printed payload is the *recorded* Cobra EX PRINT TEST, not a simulated
hardware or Japanese gameplay capture. Circle alignment is relative to the
three supplied card-design SVGs, not a measurement of the Sanwa print head.
"""
# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
import zlib
import struct
import unittest
from unittest.mock import patch

from adapters.reader import print_render, sanwa_fonts

# The fixture may not ship with a source-only tree. The printer payload is
# placed as a small checked-in sanitized regression fixture below.
FIXTURE = Path(__file__).parent / 'fixtures' / 'cobra-print-circles.json'


def ink_bounds_in_row(png, y, left, right):
    """Find the horizontal run extent of actual leuco ink using only stdlib."""
    assert png[:8] == b'\x89PNG\r\n\x1a\n'
    offset, compressed = 8, bytearray()
    while offset < len(png):
        length = struct.unpack_from('>I',png,offset)[0]
        kind = png[offset+4:offset+8]
        if kind == b'IDAT':
            compressed += png[offset+8:offset+8+length]
        offset += 12+length
        if kind == b'IEND':
            break
    raw = zlib.decompress(compressed)
    row_size = 1+print_render.WIDTH*3
    row = raw[y*row_size+1:(y+1)*row_size]
    color = bytes(print_render.LEUCO_BLUE)
    hits = [x for x in range(left,right)
            if row[x*3:x*3+3] == color]
    if not hits:
        raise AssertionError('the expected captured ink row is empty')
    return min(hits), max(hits)


class SanwaJapaneseAlignmentTests(unittest.TestCase):
    def test_recovered_sora_aries_and_kanji_glyphs_are_not_missing_boxes(self):
        original = sanwa_fonts.load_font(preference='pack')
        fallback = sanwa_fonts.load_fallback()
        self.assertIsNotNone(original)
        self.assertIsNotNone(fallback)
        for ch in 'ソラアリエスカードこんにちは日本語世界漢字進行':
            with self.subTest(character=ch):
                self.assertGreater(sum(map(sum, original.glyph(ch,fullwidth=True) or ())), 0)
                self.assertGreater(sum(map(sum, fallback.glyph(ch,fullwidth=True) or ())), 0)

    def test_all_valid_double_byte_shift_jis_has_a_printable_path(self):
        """Do not let any valid Shift-JIS glyph silently become a square."""
        packed = sanwa_fonts.load_font(preference='pack')
        backup = sanwa_fonts.load_fallback()
        valid = 0
        unrenderable = []
        for lead in (*range(0x81,0xA0), *range(0xE0,0xFD)):
            for trail in range(0x40,0xFD):
                if trail == 0x7F:
                    continue
                try:
                    char = bytes((lead,trail)).decode('shift_jis','strict')
                except UnicodeError:
                    continue
                valid += 1
                if char in ('\u3000','\u2502'):
                    continue  # fullwidth space or known ruled-line substitute
                if packed.glyph(char,fullwidth=True) is None and backup.glyph(char,fullwidth=True) is None:
                    unrenderable.append((char,lead,trail))
        self.assertEqual(valid,6879)
        self.assertEqual(unrenderable,[])

    def test_japanese_printing_uses_glyphs_without_square_placeholder(self):
        # Include U+2502, the one Shift-JIS printable missing from both banks.
        text = 'ソラアリエス\rこんにちは│\r日本語世界漢字進行'.encode('shift_jis')
        job = {'schema':'cta-print-job-v2','passes':[{
            'mode':'0','bufferControl':'0','offset':1,
            'printConditionsRaw':[55,48,48,48,48,48],
            'data':list(text), 'glyphs':{},
        }]}
        for mode in ('pack','fallback'):
            with self.subTest(font_source=mode), patch.object(print_render,'_missing',wraps=print_render._missing) as missing:
                image = print_render.render_job_png(job,font_source=mode)
                self.assertTrue(image.startswith(b'\x89PNG'))
                missing.assert_not_called()

    def test_printed_progress_circles_are_inside_svg_boxes(self):
        # The SVGs' original two circle rows have x=153..332 and x=400..547.
        # The original estimated x=89 offset printed to x=335 and x=550,
        # visibly outside these boxes. Moving the printer origin 7px left
        # allows 3..4 pixels of space at both ends of the first five glyphs.
        record = json.loads(FIXTURE.read_text('utf-8'))
        self.assertEqual(print_render.DEFAULT_GEOMETRY.origin_x,82)
        image = print_render.render_job_png(record,font_source='pack')
        five = ink_bounds_in_row(image,235,145,340)
        four = ink_bounds_in_row(image,235,395,555)
        self.assertEqual(five,(156,328))
        self.assertEqual(four,(405,542))
        self.assertGreaterEqual(five[0],153)
        self.assertLess(five[1],332)
        self.assertGreaterEqual(four[0],400)
        self.assertLess(four[1],547)

    def test_single_unmapped_jis_rule_is_a_line_not_square(self):
        job={'schema':'cta-print-job-v2','passes':[{'mode':'0','bufferControl':'0','offset':1,
            'printConditionsRaw':[55,48,48,48,48,48],
            'data':list('│'.encode('shift_jis')),'glyphs':{}}]}
        with patch.object(print_render,'_missing',wraps=print_render._missing) as missing:
            png=print_render.render_job_png(job,font_source='pack')
            missing.assert_not_called()
        self.assertEqual(ink_bounds_in_row(png,105,75,125), (98,100))

    def test_x_registration_does_not_change_japanese_raster_shape(self):
        text = 'ソラ'.encode('shift_jis')
        record = {'schema':'cta-print-job-v2','passes':[{
            'mode':'0','bufferControl':'0','offset':1,
            'printConditionsRaw':[55,48,48,48,48,48],
            'data':list(text), 'glyphs':{},
        }]}
        with patch.object(print_render,'_missing',wraps=print_render._missing) as missing:
            image = print_render.render_job_png(record,font_source='pack')
            missing.assert_not_called()
        # No ASCII grid square: the first glyph is inked on multiple rows.
        rows = [ink_bounds_in_row(image,y,75,200) for y in (97,104,112)]
        self.assertTrue(any(a!=b for a,b in zip(rows,rows[1:])))


if __name__ == '__main__':
    unittest.main()
