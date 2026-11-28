"""Diagnostic classification of supplied GT3 USA 1.10 menu observations.

No emulator access or membership authorization. A nonzero layout/owner is
necessary evidence, not proof of live object ownership or an atomic sample.
"""
from dataclasses import dataclass

IDENTITY = ('pbpx-95503', '8aa991b0', '1.10')
WATCH_KEYS = ('session_state', 'driver_pointer', 'sequence', 'node_count', 'node_mask')
PAGES = {
    'ar/top': 'arcade',
    'ar/connect': 'role-settings',
    'ar/wait_other': 'waiting',
    'ar/level': 'difficulty',
    'ar/select_course': 'course-selection',
    'ar/select_class': 'class-selection',
    'ar/select_car': 'car-selection',
}


@dataclass(frozen=True)
class MenuEvidence:
    phase: str
    peers: tuple

    @property
    def all_arcade(self):
        return self.phase == 'arcade-candidate'

    @property
    def membership_locked(self):
        return True


def _reference(value):
    if type(value) is str and value.startswith('0x'):
        value = int(value, 16)
    if type(value) is not int or not 0 <= value <= 0xffffffff:
        raise ValueError('invalid reference observation')
    return bool(value)


def _checked(row):
    identity, status = row['info']
    if tuple(identity) != IDENTITY or type(status) is not int or status not in (0, 1):
        raise ValueError('wrong revision or VM status')
    if row['consistent'] is not True:
        raise ValueError('inconsistent sample')
    flags = row['exited'], row['decided']
    if any(type(v) is not int or v not in (0, 1) for v in flags):
        raise ValueError('invalid lifecycle flags')
    name = row['name']
    if type(name) is not str:
        raise ValueError('invalid page name')
    watches = tuple(row['watches'])
    if len(watches) != len(WATCH_KEYS) or any(type(v) is not int or v < 0 for v in watches):
        raise ValueError('invalid watch observation')
    layout, owner = _reference(row['layout']), _reference(row['owner'])
    if flags[0] or (name == 'ar/top' and flags[1]):
        phase = 'transition'
    elif not name and not layout:
        phase = 'no-active-page'
    elif not owner or not layout or name not in PAGES:
        phase = 'unknown'
    else:
        phase = PAGES[name]
    return phase, dict(zip(WATCH_KEYS, watches))


def classify_menus(rows):
    """Return screen evidence plus transport watches in supplied peer order."""
    try:
        rows = tuple(rows)
        if not 2 <= len(rows) <= 8:
            raise ValueError('invalid cohort size')
        checked = tuple(_checked(row) for row in rows)
    except (KeyError, TypeError, ValueError, IndexError, OverflowError):
        return MenuEvidence('unknown', ()), ()
    peers = tuple(phase for phase, _ in checked)
    if 'unknown' in peers:
        phase = 'unknown'
    elif all(p == 'arcade' for p in peers):
        phase = 'arcade-candidate'
    elif len(set(peers)) == 1:
        phase = peers[0]
    else:
        phase = 'mixed'
    return MenuEvidence(phase, peers), tuple(w for _, w in checked)
