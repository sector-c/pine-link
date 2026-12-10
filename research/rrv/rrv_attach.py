"""Start PiNE.LINK first, then the emulators: hook Ridge Racer V as it boots.

Watches the given PINE ports. RRV is recognised by its code in memory, not by
any file, so it does not matter whether the emulator boots START, a boot.elf
made by PCSX2x6, or one pulled from the dongle or disc. In the seconds between
the game loading its code and starting its link (about 7 s at full speed), the
native link is installed with no pause and no key presses.

Each game runs on its own as soon as it is hooked (the link never makes a game
wait for PiNE.LINK); the two find each other as soon as both are hooked. The
first port is player 1's cabinet, the second player 2's. If a game was already
past startup, or the hook does not verify, the port prints a CONNECT FAILED
line with a code and waits for that game to be closed and restarted. A game that is
reset or closed later is hooked again when it boots; the other keeps running.
See docs/games/ridge-racer-v/rrv-native-ilink.md.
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
from platforms import get_backend
from research.rrv.rrv_native import (AttachFailed, Cabinet, Router, H_CALLS, H_DROPS, H_RECVS,
                                     H_SENDS, code_matches, install_running, region_image,
                                     running_revision, still_hooked, hooked_code_matches,
                                     H_NODE, H_FAULT, H_SEND_HEAD, H_SEND_TAIL, H_RECV_HEAD, H_RECV_TAIL, SLOTS,
                                     A, REGION, REGION_BYTES, _read, link_started)

LOAD_GRACE = 2.0      # call sites present but the rest of the code still loading
FAST, SLOW = .01, .5  # poll period while a game boots / while nothing is there
TICK = .001           # routing period once a game is hooked
HEALTH = 1.0          # how often hooked games are checked for a reset

FAILED = 'PORT {port}: PINE.LINK CONNECT FAILED. CLOSE AND RESTART GAME TO TRY AGAIN. (CODE {code})'
PINE_ERRORS = (OSError, EOFError, RuntimeError, ValueError)


def label(endpoint):
    return endpoint if str(endpoint).isdecimal() else Path(endpoint).name


class Slot:
    """One PINE port and what is booting on it."""

    failed_text = FAILED   # a game may word its recovery step differently

    def __init__(self, endpoint, index, say, pine=Pine, identity=None, *, excluded_serials=(),
                 table=None, title='RRV'):
        self.endpoint, self.index, self.say, self.pine = str(endpoint), index, say, pine
        # Another libilsock game reuses this flow with its own revision table.
        self.table, self.title = table, title
        self.port = label(endpoint)
        self.identity = identity or get_backend().process_identity
        self.excluded_serials = frozenset(serial.lower() for serial in excluded_serials)
        self.lease = None
        self.failed_generation = None
        self.client = None
        self.cabinet = None
        self.revision = None
        self.state = 'empty'       # empty, booting, loading, hooked, failed
        self.loading_since = None
        self.notice = None
        self.due = 0.0

    def tell(self, key, text):
        if self.notice != key:
            self.notice = key
            self.say(text)

    def drop(self):
        if self.client is not None:
            try:
                self.client.close()
            except Exception:
                pass
        self.client = None
        self.cabinet = None
        self.lease = None

    def listening(self):
        """On Windows a connect to a closed port stalls ~2 s; check first."""
        if sys.platform != 'win32' or not self.endpoint.isdecimal():
            return True
        from platforms.windows_ports import listener_table
        rows = listener_table()
        return rows is None or any(p == int(self.endpoint) and a in ('127.0.0.1', '0.0.0.0') for a, p, _ in rows)

    def info(self):
        if self.client is None:
            if not self.listening():
                return None
            self.client = self.pine(self.endpoint)
        try:
            return self.client.info()
        except PINE_ERRORS:
            self.drop()
            return None

    def pin(self):
        snap = self.client.connection_snapshot()
        gen = None if snap is None or snap[1] is None else self.identity(snap[1])
        if gen is None:
            raise AttachFailed(2, 'emulator process could not be identified')
        self.client.pin_connection(snap[0])
        self.lease = (snap, gen)
        self.check_lease()

    def check_lease(self):
        snap, gen = self.lease
        if (not self.client.connection_is_pinned(snap[0]) or self.client.connection_snapshot() != snap
                or self.identity(snap[1]) != gen or self.client.info()[1] != 0):
            raise AttachFailed(2, 'running VM or PINE lease changed')

    def step(self, clock=time.monotonic, *, expected=None, observed=None):
        """Advance this port while it is not hooked; returns the poll period it wants."""
        got = self.info() if observed is None else observed
        if got is None:
            if self.state != 'failed':
                self.state = 'empty'
            self.tell('empty', f'PORT {self.port}: WAITING FOR EMULATOR')
            return SLOW
        (serial, _, _), status = got
        if not serial:
            self.state = 'empty'   # no game: a failed one was closed or reset
            self.failed_generation = None
            self.tell('nogame', f'PORT {self.port}: EMULATOR FOUND, WAITING FOR GAME')
            return SLOW
        if serial.lower() in self.excluded_serials:
            self.tell('mismatch', f'PORT {self.port}: DIFFERENT GAME. CLOSE AND RESTART WITH THE SAME GAME.')
            return SLOW
        try:
            rev, how = running_revision(self.client, self.table)
        except PINE_ERRORS:
            self.drop()
            return SLOW
        try:
            if self.state == 'failed':
                # Never retry an uncertain installation on the same loaded boot.
                snap = self.client.connection_snapshot()
                generation = None if snap is None or snap[1] is None else self.identity(snap[1])
                if generation is not None and self.failed_generation is not None and generation != self.failed_generation:
                    self.state, self.loading_since = 'booting', None
                elif rev is None and self.revision is not None and not any(self.client.words(tuple(A + a for a, _ in self.revision.sites))):
                    self.state, self.loading_since = 'booting', None
                    return FAST
                elif how == 'original' and not link_started(self.client, rev) and not any(_read(self.client, REGION, REGION_BYTES)):
                    # A full cold reload can occur between observations. Do not
                    # clear a failure for a partially installed or still-live shim.
                    self.state, self.loading_since = 'booting', None
                else:
                    return SLOW
        except PINE_ERRORS:
            self.drop()
            return SLOW
        if rev is None:
            self.state, self.loading_since = 'booting', None
            self.tell('booting', f'PORT {self.port}: GAME BOOTING, WAITING FOR {self.title}')
            return FAST
        if expected is not None and rev != expected:
            self.tell('mismatch', f'PORT {self.port}: DIFFERENT {self.title} VERSION. CLOSE AND RESTART WITH THE SAME VERSION.')
            return SLOW
        if status != 0:
            return FAST            # paused by hand; wait
        self.revision = rev
        try:
            if how == 'hooked':
                # Hooked by an earlier PiNE.LINK run: pick the link back up.
                cab = Cabinet(self.client, self.index, region_image(rev.rpc, node=self.index, wake=rev.wake))
                self.pin()
                h = cab.header()
                if (not hooked_code_matches(self.client, rev) or h[H_NODE] != self.index or h[H_FAULT]
                        or (h[H_SEND_HEAD]-h[H_SEND_TAIL]) & 0xffffffff > SLOTS
                        or (h[H_RECV_HEAD]-h[H_RECV_TAIL]) & 0xffffffff > SLOTS):
                    raise AttachFailed(2, 'existing shim has incompatible node or ring state')
                self.check_lease()
                cab.attach()
                return self.hooked(rev, cab, again=True)
            if not code_matches(self.client, rev):
                if self.loading_since is None:
                    self.loading_since = clock()
                if clock() - self.loading_since < LOAD_GRACE:
                    self.state = 'loading'
                    return FAST
                return self.fail(AttachFailed(2, f'{self.title} code is not the expected original'))
            if link_started(self.client, rev):
                # A loader can copy the code before the game clears its
                # memory: give stale link words the same grace as the code.
                if self.loading_since is None:
                    self.loading_since = clock()
                if clock() - self.loading_since < LOAD_GRACE:
                    self.state = 'loading'
                    return FAST
                late = self.late_install(rev)
                if late is not None:
                    return late
                return self.fail(AttachFailed(1, 'the game had already started its link'))
            self.pin()
            return self.hooked(rev, install_running(self.client, rev, self.index, check=self.check_lease))
        except AttachFailed as exc:
            return self.fail(exc)
        except PINE_ERRORS as exc:
            return self.fail(AttachFailed(2, f'hook interrupted: {exc}'))

    def late_install(self, rev):
        """Hook a game that already started its link, or None (RRV: code 1).
        Returns the poll period like step(); may raise AttachFailed."""
        return None

    def hooked(self, rev, cabinet, again=False):
        self.state, self.revision, self.cabinet = 'hooked', rev, cabinet
        self.say({'event': 'hooked', 'port': self.port, 'revision': rev.name, 'again': again})
        self.tell('hooked', f'PORT {self.port}: PINE.LINK CONNECTED (PLAYER {self.index + 1}, {rev.name.upper()})')
        return SLOW

    def fail(self, exc):
        self.state = 'failed'
        self.failed_generation = self.lease[1] if self.lease is not None else None
        self.tell(('failed', exc.code), self.failed_text.format(port=self.port, code=exc.code))
        self.say({'event': 'attach_failed', 'port': self.port, 'code': exc.code, 'detail': str(exc)})
        self.drop()
        return SLOW

    def advise(self):
        """Game-specific hints about settings PiNE.LINK cannot change (none for RRV)."""

    def healthy(self):
        try:
            self.check_lease()
            self.cabinet.check_code()
            return (still_hooked(self.client, self.revision) and hooked_code_matches(self.client, self.revision))
        except PINE_ERRORS:
            return False

    def lost(self):
        """The hooked game was reset or closed; wait for it to boot again."""
        self.say({'event': 'game_lost', 'port': self.port})
        self.tell('lost', f'PORT {self.port}: GAME RESET OR CLOSED. IT RECONNECTS WHEN IT BOOTS AGAIN.')
        # A broken transport does not prove that the game was reset. Keep
        # the generation and revision so this watcher cannot re-adopt a
        # possibly half-published ring. A cold reload or new process recovers.
        self.state, self.loading_since = 'failed', None
        self.failed_generation = self.lease[1] if self.lease is not None else None
        self.drop()


def watch(endpoints, emit, *, seconds=None, pine=Pine, identity=None, clock=time.monotonic, sleep=time.sleep):
    """Hook each cabinet as it boots and route datagrams between hooked ones."""
    slots = [Slot(e, i, emit, pine, identity) for i, e in enumerate(endpoints)]
    emit('PINE.LINK READY. START BOTH EMULATORS AND RIDGE RACER V. PORTS: '
         + ', '.join(s.port for s in slots))
    try:
        serve_slots(slots, emit, seconds=seconds, clock=clock, sleep=sleep)
    finally:
        for slot in slots:
            slot.drop()


def serve_slots(slots, emit, *, seconds=None, clock=time.monotonic, sleep=time.sleep,
                stop_when_empty=False):
    """Route already-hooked and later-arriving slots; caller owns connections.

    The unified watcher resumes discovery when the last RRV cabinet leaves.
    The dedicated watcher instead waits indefinitely for another RRV boot.
    """
    latest = max((rev.latest for s in slots for rev in (s.table or {}).values()), default=0)
    router = Router((s.cabinet for s in slots if s.state == 'hooked'), latest=latest)
    started = clock()
    next_health = next_sample = started
    running = False
    while seconds is None or clock() - started < seconds:
        now = clock()
        for s in slots:
            if s.state != 'hooked' and now >= s.due:
                expected = next((other.revision for other in slots if other.state == 'hooked'), None)
                s.due = now + s.step(clock, expected=expected)
                if s.state == 'hooked':
                    router.add(s.cabinet)
        hooked = [s for s in slots if s.state == 'hooked']
        if len(hooked) == len(slots) and not running:
            running = True
            emit('LINK RUNNING. CTRL+C TO STOP.')
        if hooked:
            try:
                if any(not s.client.connection_is_pinned(s.lease[0][0]) for s in hooked):
                    raise RuntimeError('PINE lease lost')
                router.tick()
                broken = []
            except PINE_ERRORS as exc:
                broken = [s for s in hooked if not s.healthy()]
                if not broken:
                    emit({'event': 'route_error', 'detail': str(exc)})
                    for s in hooked:
                        router.remove(s.index)
                        s.fail(AttachFailed(2, 'routing stopped with uncertain ring state'))
                    running = False
                    hooked = []
            if now >= next_health:
                next_health = now + HEALTH
                broken += [s for s in hooked if s not in broken and not s.healthy()]
                for s in hooked:
                    if s not in broken:
                        s.advise()
            for s in broken:
                router.remove(s.index)
                s.lost()
                running = False
            if now >= next_sample:
                next_sample = now + 10
                emit({'event': 'sample', 't': round(now - started, 1), 'host': router.stats(),
                      'guest': [sample(s) for s in hooked if s not in broken]})
        hooked = [s for s in slots if s.state == 'hooked']
        if stop_when_empty and not hooked:
            break
        due = min([TICK] if hooked else [max(0.0, min(s.due for s in slots) - clock())])
        sleep(due)
    emit({'event': 'complete', 'host': router.stats()})


def sample(slot):
    try:
        h = slot.cabinet.header()
        state = slot.client.words((0x80000000 + slot.revision.state_word,))[0]
    except PINE_ERRORS:
        return {'port': slot.port}
    return {'port': slot.port, 'calls': h[H_CALLS], 'sends': h[H_SENDS], 'recvs': h[H_RECVS],
            'drops': h[H_DROPS], 'link_state': state}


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

    emit({'event': 'start', 'game': 'rrv', 'slots': args.slots})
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
