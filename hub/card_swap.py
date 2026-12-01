"""One-shot safe live card selection for an existing Cobra cabinet.

The running PiNE.READER applies the request at a safe idle/read boundary.
This command never opens a competing PINE connection or changes game memory.
"""
# SPDX-License-Identifier: GPL-3.0-only
import argparse

from .card_picker import CardPicker
from .reader_paths import default_reader_state_dir, parse_reader_card_selections


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--card-swap', required=True, metavar='[SLOT:]CARD',
                        help='queue a saved card.bin.N or blank for one cabinet; omit SLOT for slot 1')
    parser.add_argument('--revision', required=True, choices=('ex','jp'),
                        help='Cobra revision; inventories are not mixed between EX and JP')
    parser.add_argument('--reader-state-dir', default=None)
    args=parser.parse_args(argv)
    raw=args.card_swap
    choice=raw if ':' in raw else '1:'+raw
    try:
        selected=parse_reader_card_selections([choice], tuple(range(1,9)))
        slot,name=next(iter(selected.items()))
        picker=CardPicker(args.reader_state_dir or default_reader_state_dir(),
                          'cobra.'+args.revision, slot)
        picker.request(name)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f'CARD SWAP QUEUED: cobra.{args.revision} slot={slot} card={name} '
          '(applies when that reader reaches a safe boundary)',flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
