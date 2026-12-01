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
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--card-swap', metavar='[SLOT:]CARD',
                       help='change a cabinet default without inserting it')
    group.add_argument('--card-insert', metavar='[SLOT:]CARD|SLOT',
                       help='physically insert selected, saved or blank card at waiting 0x33')
    group.add_argument('--card-remove', type=int, metavar='SLOT',
                       help='take a card once the original game has ejected it')
    parser.add_argument('--revision', required=True, choices=('ex', 'jp'))
    parser.add_argument('--reader-state-dir', default=None)
    args = parser.parse_args(argv)
    try:
        if args.card_remove is not None:
            slot = args.card_remove
            if not 1 <= slot <= 8:
                raise ValueError('reader slot must be 1..8')
            picker = CardPicker(args.reader_state_dir or default_reader_state_dir(),
                                'cobra.' + args.revision, slot)
            picker.remove()
            action, name = 'REMOVE', '(ejected card)'
        else:
            if args.card_insert is not None:
                choice = args.card_insert
                if choice.isdecimal() and len(choice) == 1:
                    slot, name = int(choice), None
                else:
                    arg = choice if ':' in choice else '1:' + choice
                    selection = parse_reader_card_selections([arg], tuple(range(1, 9)))
                    slot, name = next(iter(selection.items()))
                picker = CardPicker(args.reader_state_dir or default_reader_state_dir(),
                                    'cobra.' + args.revision, slot)
                name = picker.insert(name)
                action = 'INSERT'
            else:
                choice = args.card_swap
                arg = choice if ':' in choice else '1:' + choice
                selection = parse_reader_card_selections([arg], tuple(range(1, 9)))
                slot, name = next(iter(selection.items()))
                picker = CardPicker(args.reader_state_dir or default_reader_state_dir(),
                                    'cobra.' + args.revision, slot)
                picker.request(name)
                action = 'SELECT'
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f'CARD {action} QUEUED: cobra.{args.revision} slot={slot} card={name}', flush=True)
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
