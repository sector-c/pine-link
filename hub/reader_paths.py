"""Portable PiNE.READER persistence paths, independent of the current directory.

The reader never falls back to AppData or the OS user profile. An explicitly
supplied --reader-state-dir still overrides the application-local default.
"""
from pathlib import Path
import re
import sys


_PROTOCOL_DIRECTORY = re.compile(r'[a-z0-9]+(?:[._-][a-z0-9]+)*\Z')


def default_reader_state_dir():
    """Store virtual cards next to PiNE.LINK (also for a frozen executable)."""
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent / 'reader'
    return Path(__file__).resolve().parents[1] / 'reader'


def reader_slot_dir(state_dir, protocol_id, slot):
    """Per-cabinet selection and insertion requests, never magnetic cards."""
    if not isinstance(protocol_id, str) or not _PROTOCOL_DIRECTORY.fullmatch(protocol_id):
        raise ValueError('unsafe reader game protocol identifier')
    if type(slot) is not int or not 1 <= slot <= 8:
        raise ValueError('reader slot must be 1..8')
    return Path(state_dir) / 'games' / protocol_id / 'slots' / f'slot-{slot}'


def reader_cards_dir(state_dir, protocol_id, slot):
    """Share magnetic cards and their artwork between cabinets of one game.

    The slot is still validated, but not included in the inventory path.
    Selection, insertion and cleaning markers live in reader_slot_dir().
    """
    reader_slot_dir(state_dir, protocol_id, slot)  # validate both components
    return Path(state_dir) / 'games' / protocol_id / 'cards'


def parse_reader_card_selections(values, slots):
    """Parse explicit SLOT:blank or SLOT:card.bin.N selections."""
    from adapters.reader.card_inventory import valid_saved_name
    selected = {}
    allowed = set(slots)
    for value in values:
        if not isinstance(value, str) or ':' not in value:
            raise ValueError('--reader-card requires SLOT:blank or SLOT:card.bin.N')
        number, name = value.split(':', 1)
        if (not number.isascii() or not number.isdecimal() or
                number.startswith('0') or len(number) > 2):
            raise ValueError('--reader-card slot must be an integer 1..8')
        slot = int(number)
        if slot not in allowed or not 1 <= slot <= 8:
            raise ValueError('--reader-card slot is not configured')
        if slot in selected:
            raise ValueError('duplicate --reader-card for this slot')
        if name != 'blank' and not valid_saved_name(name):
            raise ValueError('--reader-card must be blank or a numbered player card')
        selected[slot] = name
    return selected
