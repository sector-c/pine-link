#!/usr/bin/env python3
"""Verify packed Sanwa glyphs against both original ROM files and a print capture.

Read-only; writes no card state. All bitmap comparisons use the production
font decoders and compare the completed PNGs byte-for-byte when supplied.
"""
# SPDX-License-Identifier: GPL-3.0-only
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from adapters.reader.sanwa_fonts import FONT_DIR, PACK_FILE, load_font, load_resident
from adapters.reader.print_render import render_job_png


def run(original_flash: Path, original_resident: Path, pack: Path, capture: Path | None):
    a = load_font(original_flash)
    b = load_font(pack)
    c = load_resident(original_resident)
    d = load_resident(pack)
    if any(font is None for font in (a, b, c, d)):
        raise ValueError('One or more font sources failed verification')
    with ZipFile(pack) as archive:
        atlas = json.loads(archive.read('manifest.json'))
    mapped = atlas['glyph_mappings']['flash_jis_candidate']
    chars = [chr(int(key)) for key in mapped]
    chars.extend(chr(cp) for cp in range(0x20, 0x7f))
    chars.extend(chr(cp) for cp in range(0xff10, 0xff5b))
    flash_calls = 0
    for ch in chars:
        for fullwidth in (False, True):
            if a.glyph(ch, fullwidth=fullwidth) != b.glyph(ch, fullwidth=fullwidth):
                raise AssertionError(f'flash glyph mismatch U+{ord(ch):04X}, fullwidth={fullwidth}')
            flash_calls += 1
    resident_calls = 0
    for code in [*range(0x20, 0x7f), *range(0xa1, 0xe0)]:
        ch = bytes([code]).decode('shift_jis')
        for bold in (False, True):
            if c.glyph(ch, bold=bold) != d.glyph(ch, bold=bold):
                raise AssertionError(f'resident glyph mismatch 0x{code:02X}, bold={bold}')
            resident_calls += 1
    for ch in '0123456789':
        if c.double_digit(ch) != d.double_digit(ch):
            raise AssertionError(f'resident 24x48 digit mismatch {ch}')
        resident_calls += 1

    result = {'result': 'PASS', 'font_pack': str(pack),
              'font_pack_sha256': hashlib.sha256(pack.read_bytes()).hexdigest(),
              'flash_glyph_calls_checked': flash_calls,
              'resident_glyph_calls_checked': resident_calls}
    if capture is not None:
        job = json.loads(capture.read_text(encoding='utf-8'))
        raw_png = render_job_png(job, sanwa_flash=original_flash, sanwa_resident=original_resident)
        pack_png = render_job_png(job, sanwa_flash=pack, sanwa_resident=pack)
        if raw_png != pack_png:
            raise AssertionError('captured print PNG is not byte-for-byte identical')
        result['capture_sha256'] = hashlib.sha256(capture.read_bytes()).hexdigest()
        result['png_sha256'] = hashlib.sha256(pack_png).hexdigest()
        result['png_byte_identical'] = True
        result['differing_pixels'] = 0
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('original_flash', type=Path)
    parser.add_argument('original_resident', type=Path)
    parser.add_argument('--pack', type=Path, default=FONT_DIR / PACK_FILE)
    parser.add_argument('--capture', type=Path)
    parser.add_argument('--report', type=Path, help='Optional new JSON report output file')
    args = parser.parse_args()
    result = run(args.original_flash, args.original_resident, args.pack, args.capture)
    output = json.dumps(result, indent=2, sort_keys=True)
    print(output)
    if args.report:
        with args.report.open('x', encoding='utf-8') as fh:
            fh.write(output + '\n')


if __name__ == '__main__':
    main()
