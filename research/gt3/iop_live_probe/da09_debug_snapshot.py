"""Decode read-only DA09 guest PINEGT3.DBG diagnostic snapshots.

The debug spool is optional and private to a disposable PCSX2 profile. This
module never opens the game, executes code, or modifies the guest mailbox.
These counters are diagnostic samples, not a synchronized EE/IOP trace.
"""
from pathlib import Path
import struct

_WORDS = struct.Struct('<78I')
_MARKERS = {
    0: 0x47443347, 1: 0x31474244, 15: 0x12345678,
    31: 0x21474451, 50: 0x31504751, 57: 0x31544944,
    58: 0x57495431, 67: 0x57495432, 69: 0x32544944,
    76: 0x45575646, 77: 0x00010001,
}


def decode_snapshot(data):
    """Return verified DA09 counter fields, or None for absent/torn input."""
    if type(data) is not bytes or len(data) < _WORDS.size:
        return None
    values = _WORDS.unpack_from(data)
    if any(values[i] != marker for i, marker in _MARKERS.items()):
        return None
    if (values[75] != 64 or values[71] < values[70]
            or values[72] < values[73] or values[71] - values[70] > 64
            or values[30] != values[71] - values[70]):
        return None
    return {
        'pfim_calls': values[2], 'pfis_calls': values[3],
        'pfim_failures': values[4], 'pfis_failures': values[5],
        'last_pfim_selector': values[6], 'last_pfis_selector': values[7],
        'live_fault': values[8], 'live_phase': values[9],
        'pfwe_phase': values[10], 'status_accepted': bool(values[11]),
        'callback_failure': bool(values[12]),
        'host_ready': bool(values[13]), 'host_connected': bool(values[14]),
        'sif_queue_thread_id': values[35],
        'sif_queue_polls': values[40], 'sif_queue_dispatches': values[41],
        'pfwe_queued': values[30], 'pfwe_enqueued': values[72],
        'pfwe_completed': values[73], 'pfwe_overflow': values[74],
    }


def read_snapshot(media_dir):
    """Read only the optional precreated spool; missing/invalid gives None."""
    path = Path(media_dir) / 'PINEGT3.DBG'
    try:
        with path.open('rb') as source:
            return decode_snapshot(source.read(_WORDS.size))
    except (OSError, ValueError):
        return None
