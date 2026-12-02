#!/usr/bin/env python3
"""Offline, reproducible BIZ UD Gothic Shift-JIS 24-dot raster cache builder.

Runtime uses stdlib only; building this cache requires Pillow + fonttools.
Keep the TTF + SIL OFL license beside the derived atlas.
"""
# SPDX-License-Identifier: GPL-3.0-only
import argparse
import hashlib
import json
from pathlib import Path
import struct
from zipfile import ZIP_DEFLATED, ZipFile

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

MAGIC = b'PINEBIZ1'


def codepoints():
    values = set()
    for b in list(range(0x20, 0x7f)) + list(range(0xa1, 0xe0)):
        values.add(bytes((b,)).decode('shift_jis'))
    for lead in (*range(0x81, 0xa0), *range(0xe0, 0xfd)):
        for trail in (*range(0x40, 0x7f), *range(0x80, 0xfd)):
            try:
                values.add(bytes((lead, trail)).decode('shift_jis'))
            except UnicodeDecodeError:
                continue
    return sorted(values, key=ord)


def build(ttf, destination):
    raw = ttf.read_bytes()
    face = ImageFont.truetype(str(ttf), 24)
    cmap = TTFont(str(ttf)).getBestCmap()
    records = []
    count_half = count_wide = 0
    for ch in codepoints():
        if ord(ch) not in cmap or ch in (' ', '\u3000'):
            continue
        width = 12 if len(ch.encode('shift_jis')) == 1 else 24
        img = Image.new('L', (width, 24), 0)
        ImageDraw.Draw(img).text((0, 0), ch, font=face, fill=255)
        pix = img.load()
        payload = bytearray()
        for y in range(24):
            for xbyte in range(width // 8 + (width % 8 > 0)):
                value = 0
                for shift in range(8):
                    x = xbyte*8+shift
                    if x < width and pix[x,y] >= 128:
                        value |= 128 >> shift
                payload.append(value)
        if not any(payload):
            continue
        records.append(struct.pack('<IB',ord(ch),width)+bytes(payload))
        if width==12: count_half+=1
        else: count_wide+=1
    bitmap = MAGIC + hashlib.sha256(raw).digest() + struct.pack('<I', len(records)) + b''.join(records)
    manifest = {
        'magic': 'PiNE.BIZUDGOTHIC.SJIS.ATLAS', 'version': 1,
        'font_file': ttf.name, 'font_sha256': hashlib.sha256(raw).hexdigest(),
        'raster_sha256': hashlib.sha256(bitmap).hexdigest(),
        'raster_bytes': len(bitmap), 'count': len(records),
        'halfwidth': count_half, 'fullwidth': count_wide,
        'license': 'SIL Open Font License, Version 1.1',
        'algorithm': 'Pillow ImageDraw text at 24px default baseline, 1bpp threshold 128',
    }
    with ZipFile(destination, 'w', compression=ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr('manifest.json',json.dumps(manifest,sort_keys=True,indent=2).encode())
        z.writestr('sjis-24px.bin',bitmap)
    print(json.dumps({**manifest, 'packed_bytes': destination.stat().st_size}, indent=2))


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ttf',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    build(args.ttf,args.output)
