"""Start PiNE.LINK first, then the emulators: hook Tekken 5 Dark Resurrection (cabinet and Live Monitor) as they boot.

Watches the given PINE ports. Tekken is recognised by its code in memory: the
cabinet build (TED1) and the Live Monitor build (TEDL) are told apart the same
way, so either may run on either port. Between the game's code loading and its
first network call (about 15 s at full speed), the shared LIBNET shim is
written over the game's sceSifMCallRpc with no pause and no key presses. A game
that already started its network prints CONNECT FAILED and is hooked again
when it is restarted.

The monitor listens on 192.168.23.9:10009; each cabinet connects there when a
match starts and the monitor shows it LIVE. A game that is reset or closed is
hooked again when it boots; the other keeps running and sees the connection
end. See docs/games/tekken-5/t5dr-native-link.md.
"""
import argparse
from contextlib import nullcontext
import json
import os
from pathlib import Path
import sys
import time
import uuid

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pine_sol import Pine
from research.rrv import rrv_attach
from research.t5dr.t5dr_native import (DEFAULT_MODE, MODES, REVISIONS, AttachFailed, Router, hooked_mode, install_running, libnet_started, running_revision, SERIAL)

LOAD_GRACE = 2.0
FAST, SLOW = .01, .5
TICK = .001
HEALTH = 1.0
SAMPLE = 10.0
TITLE = 'TEKKEN 5 DR'
FAILED = 'PORT {port}: PINE.LINK CONNECT FAILED. CLOSE AND RESTART GAME TO TRY AGAIN. (CODE {code})'
PINE_ERRORS = rrv_attach.PINE_ERRORS


def completion_mode():
    mode = os.environ.get('PINE_T5DR_COMPLETION', DEFAULT_MODE).strip().lower()
    if mode not in MODES:
        raise SystemExit(f'PINE_T5DR_COMPLETION must be one of {", ".join(MODES)}')
    return mode


class Slot(rrv_attach.Slot):
    """One PINE port running a Tekken 5 DR cabinet or Live Monitor."""
    failed_text = FAILED

    def __init__(self, endpoint, index, say, pine=Pine, identity=None, *, excluded_serials=(), mode=None):
        super().__init__(endpoint, index, say, pine, identity, excluded_serials=excluded_serials,
                         table=REVISIONS, title=TITLE)
        self.mode = mode or completion_mode()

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
        if expected is not None and getattr(expected, 'game', None) != 't5dr':
            self.tell('mismatch', f'PORT {self.port}: DIFFERENT GAME. CLOSE AND RESTART WITH THE SAME GAME.')
            return SLOW
        try:
            rev, how = running_revision(self.client)
            if self.state == 'failed':
                # Never retry on the same boot: wait for the game to be restarted.
                snap = self.client.connection_snapshot()
                generation = None if snap is None or snap[1] is None else self.identity(snap[1])
                if generation is not None and self.failed_generation is not None and generation != self.failed_generation:
                    self.state, self.loading_since = 'booting', None
                elif rev is None:
                    self.state, self.loading_since = 'booting', None
                    return FAST
                elif how == 'original' and not libnet_started(self.client, rev):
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
        if status != 0:
            return FAST            # paused by hand; wait
        self.revision = rev
        try:
            if how == 'hooked':
                # Hooked by an earlier PiNE.LINK run: serve it again. Its open
                # sockets are gone, so the games see their connections fail.
                self.pin()
                self.mode = hooked_mode(self.client, rev)
                self.check_lease()
                return self.hooked(rev, again=True)
            if libnet_started(self.client, rev):
                return self.fail(AttachFailed(1, f'{rev.name}: network already started before PiNE.LINK'))
            self.pin()
            install_running(self.client, rev, self.mode, check=self.check_lease)
            return self.hooked(rev)
        except AttachFailed as exc:
            return self.fail(exc)
        except PINE_ERRORS as exc:
            return self.fail(AttachFailed(2, f'hook interrupted: {exc}'))

    def hooked(self, rev, again=False):
        self.state, self.revision, self.cabinet = 'hooked', rev, rev
        what = 'LIVE MONITOR' if rev.role == 'monitor' else f'CABINET, 192.168.23.{self.index + 1}'
        self.say({'event': 'hooked', 'port': self.port, 'revision': rev.name, 'mode': self.mode, 'again': again})
        self.tell('hooked', f'PORT {self.port}: PINE.LINK CONNECTED ({TITLE} {what})')
        return SLOW

    def healthy(self):
        try:
            self.check_lease()
            rev, how = running_revision(self.client)
            return rev is self.revision and how == 'hooked'
        except PINE_ERRORS:
            return False


def serve_slots(slots, emit, *, seconds=None, clock=time.monotonic, sleep=time.sleep, stop_when_empty=False):
    """Serve every hooked game's libnet calls on one LAN; hook late arrivals."""
    router = Router(emit, clock)
    for s in slots:
        if s.state == 'hooked':
            router.add(s.index, s.client, s.revision)
    started = clock()
    next_health = next_sample = started
    running = False
    while seconds is None or clock() - started < seconds:
        now = clock()
        for s in slots:
            if s.state != 'hooked' and now >= s.due:
                expected = next((o.revision for o in slots if o.state == 'hooked'), None)
                s.due = now + s.step(clock, expected=expected)
                if s.state == 'hooked':
                    router.add(s.index, s.client, s.revision)
        hooked = [s for s in slots if s.state == 'hooked']
        if len(hooked) == len(slots) and not running:
            running = True
            emit('LINK RUNNING. CTRL+C TO STOP. START A MATCH ON THE CABINET; THE MONITOR SHOWS IT LIVE.')
        if hooked:
            broken = []
            try:
                router.tick()
            except PINE_ERRORS as exc:
                emit({'event': 'route_error', 'detail': str(exc)})
                broken = [s for s in hooked if not s.healthy()] or hooked
            if now >= next_health:
                next_health = now + HEALTH
                broken += [s for s in hooked if s not in broken and not s.healthy()]
            for s in broken:
                router.remove(s.index)
                s.lost()
                running = False
            if now >= next_sample and not broken:
                next_sample = now + SAMPLE
                try:
                    lag = router.lag()
                except PINE_ERRORS:
                    lag = None
                emit({'event': 'sample', 't': round(now - started, 1), 'host': router.stats(), 'monitor': lag})
        hooked = [s for s in slots if s.state == 'hooked']
        if stop_when_empty and not hooked:
            break
        sleep(TICK if hooked else max(0.0, min(s.due for s in slots) - clock()))
    emit({'event': 'complete', 'host': router.stats()})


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
                    help='PINE ports (or socket paths); cabinet and monitor in either order')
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
        elif row.get('event') in ('attach_failed', 'route_error', 'complete', 'sample'):
            print(json.dumps(row), flush=True)
        log.write(json.dumps(row) + '\n')

    emit({'event': 'start', 'game': 't5dr', 'slots': args.slots, 'serial': SERIAL})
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
