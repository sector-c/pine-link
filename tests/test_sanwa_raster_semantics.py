"""Documented Sanwa host controls; synthetic bitmaps, no proprietary assets."""
# SPDX-License-Identifier: GPL-3.0-only
import unittest
from unittest.mock import patch
from adapters.reader.print_render import (
    render_job_png, PrintGeometry, LEUCO_BLUE, BLACK,
)
from tests.test_reader_print_render import rgb_at

GEOMETRY = PrintGeometry(origin_x=0, origin_y=0, scale=1)
WHITE = (255, 255, 255)
SOLID = {'5': [255] * 72}
GLYPH = b'\x1bg\x05'


def entry(data=GLYPH, *, line=1, mode='0', clear='0', overprint=False,
          bold=False, medium=0x37, cycle=None):
    out = dict(mode=mode, bufferControl=clear, offset=line, data=list(data),
               glyphs=SOLID, printConditionsRaw=[medium, 0x31 if overprint else 0x30,
                                                  0x31 if bold else 0x30, 0x30, 0x30, 0x30])
    if cycle is not None:
        out['printCycle'] = cycle
    return out


def render(*passes):
    return render_job_png({'schema': 'cta-print-job-v2', 'passes': list(passes)},
                          geometry=GEOMETRY)


def at(png, x, y):
    return rgb_at(png, x, y)[0]


class SanwaRasterSemantics(unittest.TestCase):
    def test_one_based_line_and_native_dimensions(self):
        png = render(entry(line=2))
        self.assertEqual(at(png, 0, 27), WHITE)
        self.assertEqual(at(png, 0, 28), LEUCO_BLUE)
        self.assertEqual(at(png, 23, 51), LEUCO_BLUE)
        self.assertEqual(at(png, 24, 51), WHITE)
        self.assertEqual(at(png, 23, 52), WHITE)
        self.assertEqual(render(entry(line=0)), render(entry(line=1)))

    def test_prepare_only_never_changes_printed_card(self):
        self.assertEqual(render(entry(mode='1')), render())

    def test_prepare_then_retain_raster_and_print(self):
        png = render(entry(mode='1'), entry(line=2, clear='1'))
        self.assertEqual(at(png, 0, 0), LEUCO_BLUE)
        self.assertEqual(at(png, 0, 28), LEUCO_BLUE)

    def test_clear_discards_prepared_dots(self):
        png = render(entry(mode='1'), entry(line=2))
        self.assertEqual(at(png, 0, 0), WHITE)
        self.assertEqual(at(png, 0, 28), LEUCO_BLUE)

    def test_overprint_preserves_previous_card_when_buffer_cleared(self):
        png = render(entry(), entry(line=2, overprint=True))
        self.assertEqual(at(png, 0, 0), LEUCO_BLUE)
        self.assertEqual(at(png, 0, 28), LEUCO_BLUE)

    def test_overwrite_replaces_previous_printed_layer(self):
        png = render(entry(), entry(line=2))
        self.assertEqual(at(png, 0, 0), WHITE)
        self.assertEqual(at(png, 0, 28), LEUCO_BLUE)

    def test_execution_conditions_drive_physical_ink(self):
        e = entry()
        e['executionConditionsRaw'] = [0x36, 0x30, 0x30, 0x30]
        self.assertEqual(at(render(e), 0, 0), BLACK)

    def test_magnification_and_explicit_cr(self):
        png = render(entry(b'\x11'+GLYPH+b'\x14\r\r'+GLYPH))
        self.assertEqual(at(png, 23, 47), LEUCO_BLUE)
        self.assertEqual(at(png, 23, 48), WHITE)
        self.assertEqual(at(png, 0, 56), WHITE)
        self.assertEqual(at(png, 0, 84), LEUCO_BLUE)
        png = render(entry(b'\x1bs22'+GLYPH))
        self.assertEqual(at(png, 47, 47), LEUCO_BLUE)
        self.assertEqual(at(png, 48, 47), WHITE)

    def test_mixed_height_line_retains_maximum_after_reset(self):
        png = render(entry(b'\x11'+GLYPH+b'\x14'+GLYPH+b'\r'+GLYPH))
        self.assertEqual(at(png, 0, 48), WHITE)
        self.assertEqual(at(png, 0, 55), WHITE)
        self.assertEqual(at(png, 0, 56), LEUCO_BLUE)
        self.assertEqual(at(png, 24, 23), LEUCO_BLUE)
        self.assertEqual(at(png, 24, 24), WHITE)

    def test_height_command_without_glyph_does_not_enlarge_line(self):
        png = render(entry(b'\x1bs44\x14\r'+GLYPH))
        self.assertEqual(at(png, 0, 28), LEUCO_BLUE)

    def test_overprint_independent_line_origin_after_tall_first_pass(self):
        png = render(entry(b'\x11'+GLYPH+b'\x14\r'+GLYPH),
                     entry(b' '+GLYPH, line=2, overprint=True))
        self.assertEqual(at(png, 0, 56), LEUCO_BLUE)
        self.assertEqual(at(png, 35, 28), LEUCO_BLUE)
        self.assertEqual(at(png, 35, 56), WHITE)

    def test_retained_mode_zero_inside_snapshot_not_extra_print(self):
        # Intermediate line would wipe the old card if treated as a new
        # physical print. It is only a replayed queued entry in this cycle.
        first = entry(line=1, cycle=1)
        old_queue_entry = entry(line=2, cycle=2)
        final = entry(line=3, cycle=2, clear='1', overprint=True)
        png = render(first, old_queue_entry, final)
        for y in (0, 28, 56):
            self.assertEqual(at(png, 0, y), LEUCO_BLUE)

    def test_halfwidth_weight_is_selected_independently_of_size(self):
        class Flash:
            def glyph(self, ch, *, fullwidth=False):
                return [[1]+[0]*11]+[[0]*12 for _ in range(23)]
        class Resident:
            def glyph(self, ch, *, bold=False):
                self.bold = bold
                return [[0,1]+[0]*10]+[[0]*12 for _ in range(23)]
        resident = Resident()
        with patch('adapters.reader.print_render.load_font', return_value=Flash()), \
             patch('adapters.reader.print_render.load_resident', return_value=resident):
            standard = render(entry(b'A'))
            heavy = render(entry(b'A', bold=True))
        self.assertEqual(at(standard, 0, 0), LEUCO_BLUE)
        self.assertEqual(at(standard, 1, 0), WHITE)
        self.assertEqual(at(heavy, 0, 0), WHITE)
        self.assertEqual(at(heavy, 1, 0), LEUCO_BLUE)
        self.assertTrue(resident.bold)

    def test_invalid_coordinates_and_line_rejected(self):
        e = entry()
        e['printConditionsRaw'][3] = 0x31
        with self.assertRaises(ValueError):
            render(e)
        with self.assertRaises(ValueError):
            render(entry(line=21))


if __name__ == '__main__':
    unittest.main()
