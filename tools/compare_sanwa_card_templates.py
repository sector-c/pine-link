#!/usr/bin/env python3
"""Replay a captured Sanwa print job across Cobra's three card-design SVGs.

Only source captures are used; no game process, real card, or reader state is
created or mutated. --test-name substitutes only the known PRINTTEST title to
check Japanese text coverage. It does NOT represent a Cobra gameplay print.
"""
# SPDX-License-Identifier: GPL-3.0-only
import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from adapters.reader.card_layout import CardLayout
from adapters.reader.print_render import PrintGeometry, render_job_png

DESIGNS = ('CR80_cobra_red.svg', 'CR80_lady_blue.svg', 'CR80_crystalboy_gold.svg')


def with_test_name(job, name):
    """Controlled Japanese title substitution in the recorded PRINTTEST job."""
    if not name or len(name) > 9:
        raise ValueError('test name must have 1..9 characters')
    encoded = name.encode('shift_jis','strict')
    if len(encoded) != len(name)*2:
        raise ValueError('this test requires double-byte Japanese name glyphs')
    out = deepcopy(job)
    data = bytes(out['passes'][0]['data'])
    head = data.find(b'\x11')
    tail = data.find(b'\x14', head+1)
    if head < 0 or tail < 0 or data[head+1:tail].decode('shift_jis') != 'ＰＲＩＮＴＴＥＳＴ':
        raise ValueError('the capture does not contain the known PRINTTEST header')
    out['passes'][0]['data'] = list(data[:head+1] + encoded + data[tail:])
    return out


def replay_designs(record, designs, output, *, font_source='pack', geometry=PrintGeometry()):
    output.mkdir(parents=True,exist_ok=True)
    paths=[]
    for design in DESIGNS:
        path=designs/design
        if not path.is_file():
            raise FileNotFoundError(path)
        with tempfile.TemporaryDirectory(prefix='pine-card-art-') as directory:
            cards=Path(directory)/'cards'
            cards.mkdir()
            layout=CardLayout(cards)
            shutil.copy2(path,layout.designs/design)
            # Temporary research assignment only: no fabricated magnetic card.
            layout.remember('card.bin.1',design,source='random')
            png=render_job_png(record,cards=cards,card_name='card.bin.1',
                               font_source=font_source,geometry=geometry)
        target=output/(path.stem+'.png')
        target.write_bytes(png)
        paths.append(target)
    return paths


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture',type=Path)
    parser.add_argument('output_dir',type=Path)
    parser.add_argument('--designs',type=Path,default=Path(__file__).resolve().parents[1]/'reader/games/cobra.jp/designs')
    parser.add_argument('--font-source',choices=('auto','hardware','pack','fallback'),default='pack')
    parser.add_argument('--origin-x',type=int,default=PrintGeometry().origin_x)
    parser.add_argument('--test-name',help='for controlled TEST-mode substitution only, e.g. ソラ')
    args=parser.parse_args()
    if args.capture.stat().st_size > 1048576:
        parser.error('capture is too large')
    job=json.loads(args.capture.read_text(encoding='utf-8'))
    if args.test_name:
        job=with_test_name(job,args.test_name)
    paths=replay_designs(job,args.designs,args.output_dir,
                         font_source=args.font_source,
                         geometry=PrintGeometry(origin_x=args.origin_x))
    for path in paths:
        print(path)
    if args.test_name:
        print('CONTROLLED GLYPH CHECK: name was substituted into a captured PRINT TEST, not printed by game gameplay')


if __name__=='__main__':
    main()
