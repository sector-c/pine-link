"""Compare read-only PINE global-heap snapshots across Arcade enter/exit/reenter.

No game RAM writes. Detects the game's 0x380000 temporary Arcade backing block;
never treats it as adapter-owned storage.
"""
import argparse
import json
from pathlib import Path

ARCADE_BACKING_SIZE = 0x380000
ALLOCATED_MARKER = 0xFFFFFFFF


def backing_blocks(snapshot):
    result = []
    for block in snapshot.get('blocks', []):
        address, nxt, prev_free, next_free = block
        if prev_free == next_free == ALLOCATED_MARKER and nxt - address - 16 == ARCADE_BACKING_SIZE:
            result.append({'header': f'0x{address:08X}', 'payload': f'0x{address+16:08X}', 'size': ARCADE_BACKING_SIZE})
    return result


def audit(entered, exited, reentered):
    stages = (entered, exited, reentered)
    errors = [f'{name}: inconsistent sampled address chain' for name, snap in
              zip(('entered', 'exited', 'reentered'), stages) if snap.get('errors')]
    a, b, c = [backing_blocks(s) for s in stages]
    if len(a) != 1: errors.append(f'expected one Arcade backing allocation on entry, found {len(a)}')
    if b: errors.append(f'Arcade backing allocation unexpectedly retained after exit: {b}')
    if len(c) != 1: errors.append(f'expected one Arcade backing allocation on reentry, found {len(c)}')
    return {
        'passed': not errors,
        'arcade_entry_backing': a,
        'after_exit_backing': b,
        'arcade_reentry_backing': c,
        'same_entry_reentry_heap_fingerprint': entered.get('sha256') == reentered.get('sha256'),
        'errors': errors,
        'scope': 'GT3-owned temporary Arcade heap; does not allocate PiNE.LINK storage',
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for stage in ('entered', 'exited', 'reentered'):
        p.add_argument(stage, type=Path)
    args = p.parse_args()
    report = audit(*(json.loads(getattr(args, stage).read_text()) for stage in ('entered', 'exited', 'reentered')))
    print(json.dumps(report, indent=2))
    if not report['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
