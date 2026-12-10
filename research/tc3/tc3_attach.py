"""Start PiNE.LINK first, then the emulators: hook arcade Time Crisis 3 as it boots.

Watches the given PINE ports. TC3 (JP, EX or US) is recognised by its code in
memory, not by any file, so it does not matter whether the emulator boots
elf=boot.elf (the dongle loader) or TC3LOAD. In the seconds between the game
loading its code and starting its link (about 10 s at full speed), the native
link is installed with no pause and no key presses.

Each game runs on its own as soon as it is hooked (the link never makes a game
wait for PiNE.LINK); the two find each other as soon as both are hooked. The
first port is player 1's cabinet, the second player 2's. Player 2's emulator
needs "Link as 2P" ticked (LINK AS is a cabinet switch PiNE.LINK cannot set);
a hint is printed if a cabinet reports the wrong side. If a game was already
past startup, or the hook does not verify, the port prints a CONNECT FAILED
line with a code and waits for that game to be closed and restarted. See
docs/games/time-crisis/tc3-native-ilink.md.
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
from research.tc3 import tc3_native

TITLE = 'TIME CRISIS 3'
PINE_ERRORS = rrv_attach.PINE_ERRORS


class Slot(rrv_attach.Slot):
    """One PINE port for TC3: the RRV attach flow with TC3's revision table."""

    def __init__(self, endpoint, index, say, pine=Pine, identity=None, *, excluded_serials=()):
        super().__init__(endpoint, index, say, pine, identity, excluded_serials=excluded_serials,
                         table=tc3_native.REVISIONS, title=TITLE)
        self.advised = None

    def hooked(self, rev, cabinet, again=False):
        self.advised = None
        return super().hooked(rev, cabinet, again)

    def advise(self):
        """Tell the player about LINK AS and CABINET, which only they can set."""
        if self.advised is not None:
            return
        try:
            got = tc3_native.settings(self.client, self.revision)
        except PINE_ERRORS:
            return
        if got is None:
            return             # I/O board not up yet; ask again later
        side, linked = got
        self.advised = got
        self.say({'event': 'tc3_settings', 'port': self.port, 'link_as': side, 'cabinet_linked': linked})
        want = self.index + 1
        if side != want:
            tick = 'TICK' if want == 2 else 'UNTICK'
            self.say(f'PORT {self.port}: THIS CABINET IS LINK AS {side}, PLAYER {want} NEEDS LINK AS {want}. '
                     f'{tick} "LINK AS 2P" IN THIS EMULATOR (CONTROLLER SETTINGS > JVS CONTROLS > CABINET SETTINGS), '
                     'THEN CLOSE AND RESTART THE GAME.')
        if not linked:
            self.say(f'PORT {self.port}: CABINET IS SET TO SINGLE. SET TEST MODE > OTHERS > CABINET TO LINKED.')


def watch(endpoints, emit, *, seconds=None, pine=Pine, identity=None, **kw):
    slots = [Slot(e, i, emit, pine, identity) for i, e in enumerate(endpoints)]
    emit('PINE.LINK READY. START BOTH EMULATORS AND TIME CRISIS 3. PORTS: ' + ', '.join(s.port for s in slots))
    try:
        rrv_attach.serve_slots(slots, emit, seconds=seconds, **kw)
    finally:
        for slot in slots:
            slot.drop()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--slots', nargs=2, default=['28011', '28012'],
                    help='PINE ports (or socket paths), player 1 first')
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

    emit({'event': 'start', 'game': 'tc3', 'slots': args.slots})
    print('Logs:', out, flush=True)
    try:
        from research.native_attach import attach_backend
        from research.cobra_native_windows import timer_period
        backend = attach_backend()
        with (timer_period() if sys.platform == 'win32' else nullcontext()):
            watch(args.slots, emit, seconds=args.seconds, pine=lambda endpoint: Pine(endpoint, backend=backend))
    except KeyboardInterrupt:
        print('Stopped.', flush=True)
    finally:
        log.close()


if __name__ == '__main__':
    main()
