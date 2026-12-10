"""Start PiNE.LINK first, then the emulators: hook Silent Scope 2 (USA) as it boots.

Watches the given PINE ports. Silent Scope 2: Dark Silhouette (SLUS-20243) is
recognised by its code in memory, not by any file or disc image. In the
moment between the game loading its code and starting its i.LINK setup
(about 6 s into boot), the native link is installed with no pause and no key
presses. Each game runs on its own as soon as it is hooked; the two find each
other as soon as both are hooked, and the title screen shows LINKED PLAY
AVAILABLE. The first port is console 1, the second console 2.

Set Options > System Settings > Link ID to Player1 on one console and Player2
on the other (the game refuses linked play when both are the same). If a game
was already past startup, or the hook does not verify, the port prints a
CONNECT FAILED line with a code and waits for that game to be reset (PCSX2
System > Reset, or restart it). See docs/games/silent-scope-2/ss2-native-ilink.md.
"""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import sys
import uuid

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pine_sol import Pine
from research.rrv import rrv_attach
from research.ss2 import ss2_native as sn

FAILED = 'PORT {port}: PINE.LINK CONNECT FAILED. HARD RESET GAME TO TRY AGAIN. (CODE {code})'


class Slot(rrv_attach.Slot):
    """One PINE port for Silent Scope 2: the shared i.LINK attach flow."""
    failed_text = FAILED

    def __init__(self, endpoint, index, say, pine=Pine, identity=None, *, excluded_serials=()):
        super().__init__(endpoint, index, say, pine, identity, excluded_serials=excluded_serials,
                         table=sn.REVISIONS, title=sn.TITLE)


def detect(p):
    """True if Silent Scope 2 (USA) code is in memory."""
    from research.rrv.rrv_native import running_revision
    return running_revision(p, sn.REVISIONS)[0] is not None


def watch(endpoints, emit, *, seconds=None, pine=Pine, identity=None, **kw):
    slots = [Slot(e, i, emit, pine, identity) for i, e in enumerate(endpoints)]
    emit('PINE.LINK READY. START BOTH EMULATORS AND SILENT SCOPE 2. PORTS: ' + ', '.join(s.port for s in slots))
    try:
        rrv_attach.serve_slots(slots, emit, seconds=seconds, **kw)
    finally:
        for slot in slots:
            slot.drop()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--slots', nargs=2, default=['28011', '28012'],
                    help='PINE ports (or socket paths), console 1 first')
    ap.add_argument('--seconds', type=float, help='stop after this long (default: until Ctrl+C)')
    ap.add_argument('--log', type=Path, help='events file (default under ~/PiNE.LINK-native-runs)')
    args = ap.parse_args(argv)
    if len(set(args.slots)) != 2:
        raise SystemExit('two different PINE ports required')
    out = Path.home() / 'PiNE.LINK-native-runs' / uuid.uuid4().hex
    out.mkdir(parents=True)
    log = (args.log or out / 'events.jsonl').open('x', encoding='utf-8', buffering=1)

    def emit(row):
        if isinstance(row, str):
            print(row, flush=True)
            row = {'event': 'message', 'text': row}
        elif row.get('event') in ('attach_failed', 'route_error', 'complete'):
            print(json.dumps(row), flush=True)
        log.write(json.dumps(row) + '\n')

    emit({'event': 'start', 'game': 'ss2', 'slots': args.slots})
    print('Logs:', out, flush=True)
    try:
        from research.native_attach import attach_backend
        from research.cobra_native_windows import timer_period
        backend = attach_backend()
        with (timer_period() if sys.platform == 'win32' else nullcontext()):
            watch(args.slots, emit, seconds=args.seconds,
                  pine=lambda endpoint: Pine(endpoint, backend=backend))
    except KeyboardInterrupt:
        print('Stopped.', flush=True)
    finally:
        log.close()


if __name__ == '__main__':
    main()
