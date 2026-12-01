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


def reader_cards_dir(state_dir, protocol_id, slot):
    """Isolate cards by exact game protocol and cabinet slot.

    Reject unsafe path components even when a caller supplies a protocol ID.
    The protocol registry performs its own signature and capability checks.
    """
    if not isinstance(protocol_id, str) or not _PROTOCOL_DIRECTORY.fullmatch(protocol_id):
        raise ValueError('unsafe reader game protocol identifier')
    if type(slot) is not int or not 1 <= slot <= 8:
        raise ValueError('reader slot must be 1..8')
    return Path(state_dir) / 'games' / protocol_id / f'slot-{slot}' / 'cards'
