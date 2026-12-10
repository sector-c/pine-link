"""Start PiNE.LINK first, then the emulators: hook Gran Turismo 3 A-spec (USA 1.10) as it runs.

Watches the given PINE ports. GT3 is recognised by its code in memory, not by
any file. As soon as the game's i.LINK driver is up (during boot), the native
link is written into memory with no pause and no key presses; it can also be
installed later, at any moment outside a linked race. The first port is
console 1, the second console 2. On both consoles choose Arcade > i.LINK
Battle; Console IDs 1 and 2 appear once both are hooked.

Each game runs on its own as soon as it is hooked. A game that is reset or
closed is hooked again when it boots; if that happens mid-race, the other
console's race ends as on a cable pull. See
docs/games/gran-turismo-3/gt3-native-ilink.md.
"""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import sys
import time
import uuid

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pine_sol import Pine
from research.rrv import rrv_attach
from research.gt3.gt3_native import (A, REGION, REGION_BYTES, AttachFailed, Console, Router, H_FAULT, H_NODE,
                                     H_XCHG, H_WAITS, H_LASTSEQ, H_MSGS, H_DELIV, H_QUIT, H_FDROP, H_MDROP,
                                     H_STARTED, _read, code_matches, driver_ready, hooked_code_matches,
                                     in_session, install_running, running_revision, still_hooked, SERIAL)

LOAD_GRACE = 2.0
FAST, SLOW = .01, .5
TICK = .001
HEALTH = 1.0
TITLE = 'GRAN TURISMO 3'
FAILED = 'PORT {port}: PINE.LINK CONNECT FAILED. HARD RESET GAME TO TRY AGAIN. (CODE {code})'
PINE_ERRORS = rrv_attach.PINE_ERRORS


class Slot(rrv_attach.Slot):
    """One PINE port running GT3."""
    failed_text = FAILED

    def __init__(self, endpoint, index, say, pine=Pine, identity=None, *, excluded_serials=()):
        super().__init__(endpoint, index, say, pine, identity, excluded_serials=excluded_serials, title=TITLE)

    def step(self, clock=time.monotonic, *, expected=None, observed=None):
        got = self.info() if observed is None else observed
        if got is None:
            if self.state != 'failed':
                self.state = 'empty'
            self.tell('empty', f'PORT {self.port}: WAITING FOR EMULATOR')
            return SLOW
        (serial, _, _), status = got
        if not serial:
            self.state, self.failed_generation = 'empty', None
            self.tell('nogame', f'PORT {self.port}: EMULATOR FOUND, WAITING FOR GAME')
            return SLOW
        if serial.lower() in self.excluded_serials:
            self.tell('mismatch', f'PORT {self.port}: DIFFERENT GAME. CLOSE AND RESTART WITH THE SAME GAME.')
            return SLOW
        try:
            rev, how = running_revision(self.client)
            if self.state == 'failed':
                snap = self.client.connection_snapshot()
                generation = None if snap is None or snap[1] is None else self.identity(snap[1])
                if generation is not None and self.failed_generation is not None and generation != self.failed_generation:
                    self.state, self.loading_since = 'booting', None
                elif rev is None:
                    self.state, self.loading_since = 'booting', None
                    return FAST
                elif how == 'original' and not any(_read(self.client, REGION, REGION_BYTES)):
                    self.state, self.loading_since = 'booting', None   # reset and booted again
                else:
                    return SLOW
        except PINE_ERRORS:
            self.drop()
            return SLOW
        if rev is None:
            self.state, self.loading_since = 'booting', None
            self.tell('booting', f'PORT {self.port}: GAME BOOTING, WAITING FOR {TITLE}')
            return FAST
        if expected is not None and rev != expected:
            self.tell('mismatch', f'PORT {self.port}: DIFFERENT {TITLE} VERSION. CLOSE AND RESTART WITH THE SAME VERSION.')
            return SLOW
        if status != 0:
            return FAST            # paused by hand; wait
        self.revision = rev
        try:
            if how == 'hooked':
                # Hooked by an earlier PiNE.LINK run: pick the link back up.
                self.pin()
                con = Console(self.client, self.index, rev)
                h = con.header()
                if not hooked_code_matches(self.client, rev) or h[H_NODE] != self.index or h[H_FAULT]:
                    raise AttachFailed(2, 'existing shim has an incompatible node or a fault')
                self.check_lease()
                con.attach()
                return self.hooked(rev, con, again=True)
            if not code_matches(self.client, rev) or not driver_ready(self.client, rev):
                # CORE still decompressing, or pdi1394_init not run yet.
                if self.loading_since is None:
                    self.loading_since = clock()
                self.state = 'loading'
                if not code_matches(self.client, rev) and clock() - self.loading_since >= LOAD_GRACE:
                    return self.fail(AttachFailed(2, f'{TITLE} code is not the expected original'))
                return FAST
            if in_session(self.client, rev):
                # Hooking mid-race would split one exchange between the stock
                # IOP and the shim: wait for the race to end.
                self.state = 'loading'
                self.tell('session', f'PORT {self.port}: FINISH OR QUIT THE CURRENT i.LINK RACE TO CONNECT')
                return SLOW
            self.pin()
            return self.hooked(rev, install_running(self.client, rev, self.index, check=self.check_lease))
        except AttachFailed as exc:
            return self.fail(exc)
        except PINE_ERRORS as exc:
            return self.fail(AttachFailed(2, f'hook interrupted: {exc}'))

    def hooked(self, rev, console, again=False):
        self.state, self.revision, self.cabinet = 'hooked', rev, console
        self.say({'event': 'hooked', 'port': self.port, 'revision': rev.name, 'again': again})
        self.tell('hooked', f'PORT {self.port}: PINE.LINK CONNECTED (CONSOLE {self.index + 1}, {rev.name.upper()})')
        return SLOW

    def healthy(self):
        try:
            self.check_lease()
            self.cabinet.check_code()
            return still_hooked(self.client, self.revision) and hooked_code_matches(self.client, self.revision)
        except PINE_ERRORS:
            return False


def serve_slots(slots, emit, *, seconds=None, clock=time.monotonic, sleep=time.sleep, stop_when_empty=False):
    """Route frames and messages between hooked consoles; hook late arrivals."""
    router = Router(s.cabinet for s in slots if s.state == 'hooked')
    started = clock()
    next_health = next_sample = started
    running = False
    last = {}
    while seconds is None or clock() - started < seconds:
        now = clock()
        for s in slots:
            if s.state != 'hooked' and now >= s.due:
                expected = next((o.revision for o in slots if o.state == 'hooked'), None)
                s.due = now + s.step(clock, expected=expected)
                if s.state == 'hooked':
                    router.add(s.cabinet)
        hooked = [s for s in slots if s.state == 'hooked']
        if len(hooked) == len(slots) and not running:
            running = True
            emit('LINK RUNNING. CTRL+C TO STOP. ON BOTH CONSOLES: ARCADE > i.LINK BATTLE.')
        if hooked:
            broken = []
            try:
                if any(not s.client.connection_is_pinned(s.lease[0][0]) for s in hooked):
                    raise RuntimeError('PINE lease lost')
                router.tick()
            except PINE_ERRORS as exc:
                broken = [s for s in hooked if not s.healthy()]
                if not broken:
                    emit({'event': 'route_error', 'detail': str(exc)})
                    for s in hooked:
                        router.remove(s.index)
                        s.fail(AttachFailed(2, 'routing stopped with uncertain ring state'))
                    running, hooked = False, []
            if now >= next_health:
                next_health = now + HEALTH
                broken += [s for s in hooked if s not in broken and not s.healthy()]
                if not broken:
                    for i in router.topology():
                        emit({'event': 'topology', 'console': i + 1, 'nodes': 2 if len(router.cons) == 2 else 1})
            for s in broken:
                router.remove(s.index)
                s.lost()
                running = False
            if now >= next_sample:
                next_sample = now + 10
                emit({'event': 'sample', 't': round(now - started, 1), 'host': router.stats(),
                      'guest': [sample(s, last, now) for s in hooked if s not in broken]})
        hooked = [s for s in slots if s.state == 'hooked']
        if stop_when_empty and not hooked:
            break
        sleep(TICK if hooked else max(0.0, min(s.due for s in slots) - clock()))
    emit({'event': 'complete', 'host': router.stats()})


def sample(slot, last, now):
    """Guest counters; steps_per_s is the race exchange rate (60 = full frame rate)."""
    try:
        h = slot.cabinet.header()
        session = in_session(slot.client, slot.revision)
        game = slot.client.words(tuple(A + a for a in GAME_WORDS))
    except PINE_ERRORS:
        return {'port': slot.port}
    prev = last.get(slot.port)
    last[slot.port] = (now, h[H_XCHG])
    rate = None if prev is None or now <= prev[0] else round((h[H_XCHG] - prev[1]) / (now - prev[0]), 1)
    return {'port': slot.port, 'race': session, 'exchanges': h[H_XCHG], 'steps_per_s': rate,
            'waits': h[H_WAITS], 'seq': h[H_LASTSEQ], 'given_up': h[H_QUIT], 'messages_sent': h[H_MSGS],
            'messages_delivered': h[H_DELIV], 'drops': [h[H_FDROP], h[H_MDROP]], 'started': h[H_STARTED],
            'game': dict(zip(('state', 'cmd_in', 'cmd_out', 'bus_reset'), game))}


# The game's link session words shown in the samples (T473 globals).
GAME_WORDS = (0x00352CB4, 0x00352CC4, 0x00352CC8, 0x00352CDC)


def watch(endpoints, emit, *, seconds=None, pine=Pine, identity=None, clock=time.monotonic, sleep=time.sleep):
    slots = [Slot(e, i, emit, pine, identity) for i, e in enumerate(endpoints)]
    emit(f'PINE.LINK READY. START BOTH EMULATORS AND {TITLE}. PORTS: ' + ', '.join(s.port for s in slots))
    try:
        serve_slots(slots, emit, seconds=seconds, clock=clock, sleep=sleep)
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

    emit({'event': 'start', 'game': 'gt3', 'slots': args.slots})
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
