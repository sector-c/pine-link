#!/usr/bin/env python3
"""Replay a local completed CTA print capture without an emulator or card writes."""
# SPDX-License-Identifier: GPL-3.0-only
import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from adapters.reader.print_render import DEFAULT_GEOMETRY, render_job_png


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--flash', type=Path)
    parser.add_argument('--resident', type=Path)
    parser.add_argument('--font-source', choices=('auto','hardware','pack','fallback'), default='auto')
    parser.add_argument('--fonts-dir', type=Path, help='optional font asset directory for replay')
    for name, kind in [('width', int), ('height', int), ('line-pitch', int),
                       ('origin-x', int), ('origin-y', int), ('scale', float)]:
        parser.add_argument('--'+name, type=kind)
    args = parser.parse_args()
    if args.capture.resolve() == args.output.resolve():
        parser.error('output must not replace input capture')
    if args.output.exists():
        parser.error('output already exists; choose a fresh filename')
    if args.capture.stat().st_size > 1048576:
        parser.error('capture exceeds maximum size')
    geometry = replace(DEFAULT_GEOMETRY, **{
        name: getattr(args,name) for name in ('width','height','line_pitch','origin_x','origin_y','scale')
        if getattr(args,name) is not None})
    job = json.loads(args.capture.read_text(encoding='utf-8'))
    result = render_job_png(job, sanwa_flash=args.flash, sanwa_resident=args.resident,
                            font_source=args.font_source, fonts_dir=args.fonts_dir, geometry=geometry)
    with args.output.open('xb') as output:
        output.write(result)
    print(f'Wrote {args.output}; geometry={geometry}')


if __name__ == '__main__':
    main()
