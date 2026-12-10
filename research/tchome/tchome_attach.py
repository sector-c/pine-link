"""Hook retail PS2 Time Crisis II or Time Crisis 3 as it boots, or later at its title screen or menus.

Watches the given PINE ports. TC2 (SLUS-20219) and TC3 (SLUS-20645) are
recognised by their code in memory, not by any file or disc image. In the
moment between the game loading its code and starting its i.LINK setup (the
end of its boot sequence), the native link is installed with no pause and no
key presses. Each game runs on its own as soon as it is hooked; the two find
each other as soon as both are hooked. The first port is player 1 (i.LINK
node 0), the second player 2 (node 1). Both ports must run the same game.

A game that already ran its link setup (PiNE.LINK started after the game
reached its menus) is hooked late: its sleeping receive thread is restarted
on the shim (tchome_native.install_late). If a game was already in a linked
game, or the hook does not verify, the port prints a CONNECT FAILED line with
a code and waits for that game to be reset (PCSX2 System > Reset, or restart
it). See docs/games/time-crisis/tc-ps2-native-ilink.md.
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
from research.rrv.rrv_attach import FAST
from research.tchome import tchome_native as tn

FAILED = 'PORT {port}: PINE.LINK CONNECT FAILED. HARD RESET GAME TO TRY AGAIN. (CODE {code})'
# game -> (revision table, title shown to the player, PINE serial)
GAMES = {'tc2': (tn.TC2, 'TIME CRISIS II', tn.SERIAL_TC2),
         'tc3ps2': (tn.TC3, 'TIME CRISIS 3', tn.SERIAL_TC3)}


class Slot(rrv_attach.Slot):
    """One PINE port for one retail TC game: the shared i.LINK attach flow."""
    failed_text = FAILED

    def __init__(self, endpoint, index, say, pine=Pine, identity=None, *, game, excluded_serials=()):
        table, title, _ = GAMES[game]
        super().__init__(endpoint, index, say, pine, identity, excluded_serials=excluded_serials,
                         table=table, title=title)

    def late_install(self, rev):
        """At the title or main menu: restart the receive thread on the shim."""
        late = tn.LATE.get(rev.name)
        if late is None:
            return None
        ready, why = tn.late_ready(self.client, rev, late)
        if not ready:
            if why == 'the game is already linked':
                return None
            self.state = 'loading'     # link setup still running: wait for the thread
            return FAST
        self.pin()
        cab = tn.install_late(self.client, rev, self.index, late, check=self.check_lease)
        self.say({'event': 'late_hook', 'port': self.port, 'revision': rev.name})
        return self.hooked(rev, cab)


def detect(p):
    """Which retail TC game's code is in memory ('tc2', 'tc3ps2') or None."""
    from research.rrv.rrv_native import running_revision
    for game, (table, _, _) in GAMES.items():
        if running_revision(p, table)[0] is not None:
            return game
    return None


def watch(endpoints, emit, *, game, seconds=None, pine=Pine, identity=None, **kw):
    slots = [Slot(e, i, emit, pine, identity, game=game) for i, e in enumerate(endpoints)]
    emit(f'PINE.LINK READY. START BOTH EMULATORS AND {GAMES[game][1]}. PORTS: ' + ', '.join(s.port for s in slots))
    try:
        rrv_attach.serve_slots(slots, emit, seconds=seconds, **kw)
    finally:
        for slot in slots:
            slot.drop()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('game', choices=sorted(GAMES), help='tc2 or tc3ps2')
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

    emit({'event': 'start', 'game': args.game, 'slots': args.slots})
    print('Logs:', out, flush=True)
    try:
        from research.native_attach import attach_backend
        from research.cobra_native_windows import timer_period
        backend = attach_backend()
        with (timer_period() if sys.platform == 'win32' else nullcontext()):
            watch(args.slots, emit, game=args.game, seconds=args.seconds,
                  pine=lambda endpoint: Pine(endpoint, backend=backend))
    except KeyboardInterrupt:
        print('Stopped.', flush=True)
    finally:
        log.close()


if __name__ == '__main__':
    main()
