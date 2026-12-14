"""Start PiNE.LINK first, then the emulators: hook Cobra, TC3, TC4, RRV, PS2 TC2/TC3, GT3, SS2 or Tekken 5 DR as each game boots.

Watches the given PINE ports. When Cobra (EX or JP), Time Crisis 3 (JP, EX or
US), Time Crisis 4, Ridge Racer V, retail PS2 Time Crisis II or Time Crisis 3
(USA), Gran Turismo 3 A-spec (USA 1.10), Silent Scope 2 (USA) or Tekken 5 Dark
Resurrection (cabinet TED1 or Live Monitor TEDL) boots on one, the
native link is installed in the moment between the game loading its code and
starting its networking, with no pause and no key
presses. The first cabinet is served immediately; a matching second may join later.

The first port is player 1's cabinet, the second player 2's, so each port must
be the emulator set up as that cabinet. If a game was already past startup, or
the hook does not verify, the port prints a CONNECT FAILED line with a code and
waits for that game to be closed and restarted (not a save state); nothing needs
restarting on the PiNE.LINK side. See docs/hub/attach-messages.md.
"""
import argparse
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import sys
import time
import uuid

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from arcade_profiles import EX, JP
from pine_sol import Pine
from research.cobra_runtime_trial import (A, ORIGINAL, AttachFailed, OwnedCabinet, Peer,
                                          serve_attached)
from research.cobra_native_windows import compiled, completion_mode, timer_period
from research.tc4 import attach as tc4
from research.rrv import rrv_attach as rrv
from research.rrv import rrv_native
from research.tc3 import tc3_attach as tc3
from research.tc3 import tc3_native
from research.tchome import tchome_attach as tchome
from research.gt3 import gt3_attach as gt3
from research.gt3 import gt3_native
from research.ss2 import ss2_attach as ss2
from research.ss2 import ss2_native
from research.t5dr import t5dr_attach
from research.t5dr import t5dr_native

# The i.LINK socket games share one flow (research/rrv/rrv_attach.py):
# each port keeps a delegate per game, and the one that recognises the game
# borrows the port's PINE connection while it works.
# Gran Turismo 3 has no socket stack (it runs its own frame exchange on Sony's
# i.LINK driver), but its delegate keeps the same Slot interface, so it shares
# the discovery here and is served by its own router (research/gt3).
# Tekken 5 DR (cabinet and Live Monitor) is a LIBNET game, but its delegate and
# router (research/t5dr) follow the same interface, so it joins here too.
ILSOCK = {'rrv': rrv_native.REVISIONS, 'tc3': tc3_native.REVISIONS,
          **{game: table for game, (table, _, _) in tchome.GAMES.items()},
          'gt3': gt3_native.REVISIONS, 'ss2': ss2_native.REVISIONS, 't5dr': t5dr_native.REVISIONS}
ILSOCK_SERIALS = {'nm00001': 'rrv', tc3_native.SERIAL: 'tc3',
                  **{serial: game for game, (_, _, serial) in tchome.GAMES.items()},
                  gt3_native.SERIAL: 'gt3', ss2_native.SERIAL: 'ss2', t5dr_native.SERIAL: 't5dr'}
RUNNING_REVISION = {'gt3': gt3_native.running_revision, 't5dr': t5dr_native.running_revision}
SERVE = {'gt3': gt3.serve_slots, 't5dr': t5dr_attach.serve_slots}
REVISION_TYPES = (rrv_native.Revision, gt3_native.Revision, t5dr_native.Revision)

PROFILES = (EX, JP)
START = {EX.id: A+0x259a98, JP.id: A+0x259c18}
LOAD_GRACE = 2.0      # anchors present but code still loading
FAST, SLOW = .01, .5  # poll period while a game boots / while nothing is there

FAILED = 'PORT {port}: PINE.LINK CONNECT FAILED. CLOSE AND RESTART GAME TO TRY AGAIN. (CODE {code})'


def attach_backend():
    """PINE backend that reports the emulator's PID for a TCP port on Windows."""
    from platforms import get_backend
    backend = get_backend()
    if sys.platform != 'win32':
        return backend
    from platforms.windows_peer import observe_peer

    class AttachBackend(type(backend)):
        def peer_pid(self, connection):
            identity = observe_peer(connection)
            return None if identity is None else identity.pid
    return AttachBackend()


def label(endpoint):
    return endpoint if str(endpoint).isdecimal() else Path(endpoint).name


class Slot:
    """One PINE port and what is booting on it."""
    def __init__(self, endpoint, role, say, backend):
        self.endpoint, self.role, self.say, self.backend = str(endpoint), role, say, backend
        self.port = label(endpoint)
        self.client = None
        self.peer = None
        self.state = 'empty'       # empty, booting, loading, hooked, failed, stopped
        self.loading_since = None
        self.notice = None
        self.game = None
        kw = dict(pine=lambda endpoint: Pine(endpoint, backend=self.backend),
                  identity=getattr(backend, 'process_identity', None))
        # While one of them is being served, the others' games are refused.
        def others(game):
            return (EX.serial, tc4.SERIAL) + tuple(s for s, g in ILSOCK_SERIALS.items() if g != game)
        self.delegates = {'rrv': rrv.Slot(endpoint, role, say, **kw, excluded_serials=others('rrv')),
                          'tc3': tc3.Slot(endpoint, role, say, **kw, excluded_serials=others('tc3'))}
        for game in tchome.GAMES:
            self.delegates[game] = tchome.Slot(endpoint, role, say, **kw, game=game,
                                               excluded_serials=others(game))
        self.delegates['gt3'] = gt3.Slot(endpoint, role, say, **kw, excluded_serials=others('gt3'))
        self.delegates['ss2'] = ss2.Slot(endpoint, role, say, **kw, excluded_serials=others('ss2'))
        self.delegates['t5dr'] = t5dr_attach.Slot(endpoint, role, say, **kw, excluded_serials=others('t5dr'))
        self.rrv, self.tc3 = self.delegates['rrv'], self.delegates['tc3']

    def delegate(self, game):
        return self.delegates[game]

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
        self.client = self.peer = None
        for d in self.delegates.values():
            d.drop()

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
            self.client = Pine(self.endpoint, backend=self.backend)
        try:
            return self.client.info()
        except (OSError, EOFError, RuntimeError, ValueError):
            self.drop()
            return None

    def profile(self):
        """The Cobra revision whose code is in memory, if any."""
        for profile in PROFILES:
            words = self.client.words(tuple(A+a for a, _ in profile.signatures))
            if words == tuple(w for _, w in profile.signatures):
                return profile
        return None

    def step(self, shim_for, clock=time.monotonic, *, expected=None):
        """Advance this port; returns the poll period it wants next."""
        if self.state == 'hooked':
            return SLOW
        got = self.info()
        if got is None:
            if self.state not in ('empty', 'failed', 'stopped'):
                self.state = 'empty'
            self.tell('empty', f'PORT {self.port}: WAITING FOR EMULATOR')
            return SLOW
        (serial, _, _), status = got
        if not serial:
            for d in self.delegates.values():
                d.state, d.failed_generation = 'empty', None
                d.revision = d.loading_since = d.notice = None
            if self.game in ILSOCK:
                self.game, self.state, self.loading_since = None, 'empty', None
            if self.state in ('failed', 'stopped'):
                self.state = 'empty'   # the game was closed or reset
            self.tell('nogame', f'PORT {self.port}: EMULATOR FOUND, WAITING FOR GAME')
            return SLOW
        serial = serial.lower()
        expected_ilsock = getattr(expected, 'game', None) if isinstance(expected, REVISION_TYPES) else None
        if serial not in (EX.serial, tc4.SERIAL):
            # A loader may report a different serial. The game's own pinned
            # code, not the serial or a game file, is the actual admission check.
            game = ILSOCK_SERIALS.get(serial)
            if game is None and self.game in ILSOCK:
                game = self.game
            if game is None:
                try:
                    game = next((g for g, table in ILSOCK.items()
                                 if RUNNING_REVISION.get(g, rrv_native.running_revision)(self.client, table)[0]
                                 is not None), None)
                except (OSError, EOFError, RuntimeError, ValueError):
                    self.drop()
                    return SLOW
            if game is None and serial == 'boot.elf':
                # A loader that reports no game ID: wait for the game's code.
                self.tell('booting', f'PORT {self.port}: GAME BOOTING')
                return FAST
            if game is None:
                self.tell('unsupported', f'PORT {self.port}: UNSUPPORTED GAME OR VERSION.')
                return SLOW
            if expected is not None and expected_ilsock != game:
                self.tell('mismatch', f'PORT {self.port}: DIFFERENT GAME. CLOSE AND RESTART WITH THE SAME GAME.')
                return SLOW
            self.game = game
            d = self.delegate(game)
            d.client, self.client = self.client, None
            try:
                due = d.step(clock, expected=expected, observed=got)
                self.state = d.state
                return due
            finally:
                if d.state != 'hooked':
                    self.client, d.client = d.client, None
        game = 'cobra' if serial == EX.serial else 'tc4'
        if expected_ilsock or (expected is not None and (expected == 'tc4') != (game == 'tc4')):
            self.tell('mismatch', f'PORT {self.port}: DIFFERENT GAME. CLOSE AND RESTART WITH THE SAME GAME.')
            return SLOW
        if self.game in ILSOCK:
            # A different known game is loaded. Preserve the i.LINK delegate's
            # failure history, but use the normal cold checks for this game.
            self.state, self.loading_since, self.notice = 'empty', None, None
        self.game = game
        try:
            profile = self.profile() if self.game == 'cobra' else ('tc4' if tc4.loaded(self.client) else None)
        except (OSError, EOFError, RuntimeError, ValueError):
            self.drop()
            return SLOW
        if self.state in ('failed', 'stopped'):
            # Wait for the game to close and restart: its code leaves memory first.
            if profile is None:
                self.state = 'booting'
            return FAST
        if profile is None:
            self.state, self.loading_since = 'booting', None
            self.tell('booting', f'PORT {self.port}: {"COBRA" if self.game == "cobra" else "TIME CRISIS 4"} BOOTING')
            return FAST
        if self.game == 'cobra' and expected is not None and profile is not expected:
            self.tell('mismatch', f'PORT {self.port}: DIFFERENT COBRA REVISION. CLOSE AND RESTART WITH THE SAME REVISION.')
            return SLOW
        if status != 0:
            return FAST            # paused by hand; wait
        try:
            matches = tc4.original(self.client) if self.game == 'tc4' else (
                hashlib.sha256(self.client.block(START[profile.id], 624)).hexdigest() == ORIGINAL[profile.id])
        except (OSError, EOFError, RuntimeError, ValueError):
            self.drop()
            return SLOW
        if not matches:
            if self.loading_since is None:
                self.loading_since = clock()
            if clock()-self.loading_since < LOAD_GRACE:
                return FAST
            return self.fail(AttachFailed(2, 'game code is not the expected original'))
        if self.game == 'tc4':
            return self.hook_tc4(shim_for('tc4'))
        return self.hook(profile, shim_for(profile))

    def hook(self, profile, shim):
        snapshot = self.client.connection_snapshot()
        pid = None if snapshot is None else snapshot[1]
        if pid is None:
            return self.fail(AttachFailed(2, 'emulator process could not be identified'))
        cabinet = OwnedCabinet(self.client, pid, profile, self.role, lambda: None,
                               lambda: None, lambda: None)
        try:
            self.peer = Peer(cabinet, shim, attach=True)
            self.peer.install_running()
        except AttachFailed as exc:
            return self.fail(exc)
        except (OSError, EOFError, RuntimeError, ValueError) as exc:
            # A failed write may have partially reached the VM; never retry this boot.
            return self.fail(AttachFailed(2, str(exc)))
        self.state = 'hooked'
        self.tell('hooked', f'PORT {self.port}: PINE.LINK CONNECTED (PLAYER {self.role+1}, COBRA {"EX" if profile is EX else "JP"})')
        return SLOW

    def hook_tc4(self, shim):
        snapshot = self.client.connection_snapshot()
        pid = None if snapshot is None else snapshot[1]
        if pid is None:
            return self.fail(AttachFailed(2, 'emulator process could not be identified'))
        try:
            self.peer = tc4.install_running(self.client, pid, shim, self.role)
        except AttachFailed as exc:
            return self.fail(exc)
        except (OSError, EOFError, RuntimeError, ValueError) as exc:
            # Never retry a potentially partial write in the same boot.
            return self.fail(AttachFailed(2, str(exc)))
        self.state = 'hooked'
        self.tell('hooked', f'PORT {self.port}: PINE.LINK CONNECTED (PLAYER {self.role+1}, TIME CRISIS 4)')
        return SLOW

    def fail(self, exc):
        self.state = 'failed'
        self.tell(('failed', exc.code), FAILED.format(port=self.port, code=exc.code))
        self.say({'event': 'attach_failed', 'port': self.port, 'code': exc.code, 'detail': str(exc)})
        self.drop()            # a pinned connection is never reused
        return SLOW


def serve_ilsock(game, slots, emit, *, seconds, clock, sleep):
    """Lend the two PINE connections to the game's router, never open duplicates."""
    delegates = [slot.delegate(game) for slot in slots]
    for slot, d in zip(slots, delegates):
        if d.state != 'hooked':
            d.client, slot.client = slot.client, None
        d.due = 0.0
    try:
        SERVE.get(game, rrv.serve_slots)(delegates, emit, seconds=seconds,
                                         clock=clock, sleep=sleep, stop_when_empty=True)
    finally:
        for slot, d in zip(slots, delegates):
            # Restore discovery only after the router has stopped writing.
            if d.state != 'hooked':
                slot.client, d.client = d.client, None
                if d.revision is not None or slot.game == game:
                    slot.game, slot.state = game, d.state
            else:
                slot.game, slot.state = game, 'hooked'


def watch(endpoints, emit, *, seconds=None, readers=None, shim_for=None,
          clock=time.monotonic, sleep=time.sleep):
    """Hook both cabinets as they boot, then serve the link; repeat after a stop."""
    if shim_for is None:
        mode = completion_mode()
        from research.tc4.automatic_windows import qualified_shim
        shim_for = lambda profile: qualified_shim('nonblocking') if profile == 'tc4' else compiled(profile, mode)
    backend = attach_backend()
    slots = [Slot(e, i, emit, backend) for i, e in enumerate(endpoints)]
    emit('PINE.LINK READY. START BOTH EMULATORS AND THEIR GAMES. PORTS: '+', '.join(s.port for s in slots))
    try:
        _watch_slots(slots, emit, seconds, readers, shim_for, clock, sleep)
    finally:
        for slot in slots:
            slot.drop()


def _watch_slots(slots, emit, seconds, readers, shim_for, clock, sleep):
    def expected_profile(slot):
        if slot.game in ILSOCK:
            return slot.delegate(slot.game).revision
        return 'tc4' if slot.game == 'tc4' else slot.peer.profile

    started = clock()
    while seconds is None or clock()-started < seconds:
        due = SLOW
        for slot in slots:
            expected = next((expected_profile(s) for s in slots if s.state == 'hooked'), None)
            due = min(due, slot.step(shim_for, clock=clock, expected=expected))
        hooked = [s for s in slots if s.state == 'hooked']
        if hooked and hooked[0].game in ILSOCK:
            remaining = None if seconds is None else max(0, seconds-(clock()-started))
            serve_ilsock(hooked[0].game, slots, emit, seconds=remaining, clock=clock, sleep=sleep)
            # RRV and TC3 can recover either cabinet while the other stays live.
            # Return here only after all their cabinets leave or time expires.
            continue
        if hooked:
            # Serve the first hooked cabinet at once so it is not left frozen
            # waiting for networking; the other joins when it boots.
            served = {id(s) for s in hooked}
            next_step = [clock()]

            game = hooked[0].game

            def ready():
                if clock() < next_step[0]:
                    return []
                wait = min(s.step(shim_for, clock=clock, expected=expected_profile(hooked[0])) for s in slots if id(s) not in served) if len(served) < len(slots) else SLOW
                next_step[0] = clock()+wait
                new = []
                for s in slots:
                    if s.state == 'hooked' and id(s) not in served:
                        if s.game != game:
                            raise RuntimeError('the two ports run different games')
                        if game == 'cobra' and s.peer.profile.id != hooked[0].peer.profile.id:
                            raise RuntimeError('ports run different Cobra revisions (EX and JP); use the same on both')
                        served.add(id(s)); new.append(s)
                if new:
                    emit('LINK RUNNING. CTRL+C TO STOP.')
                return new

            if len(hooked) == len(slots):
                emit('LINK RUNNING. CTRL+C TO STOP.')
            remaining = None if seconds is None else max(1, seconds-(clock()-started))
            try:
                if game == 'cobra':
                    serve_attached([s.peer for s in hooked], remaining, emit,
                                   readers=readers() if readers else None,
                                   join=lambda: [s.peer for s in ready()])
                else:
                    from research.tc4.live_rpc_handoff import run as tc4_run
                    def tc4_emit(line, flush=True):
                        row = json.loads(line)
                        emit(row if 'samples' not in row else {'event': 'complete', **{k: v for k, v in row.items() if k != 'samples'}})
                    try:
                        tc4_run([s.peer if s.state == 'hooked' else None for s in slots], remaining, tc4_emit,
                                scope='attach flow (START_NATIVE)', rings_installed=True,
                                join=lambda: [(s.role, s.peer) for s in ready()])
                    finally:
                        for s in slots:
                            if s.state == 'hooked':
                                s.drop()
                return
            except (OSError, EOFError, RuntimeError, ValueError) as exc:
                emit({'event': 'link_stopped', 'detail': str(exc)})
                emit('LINK STOPPED: GAME CLOSED, RESET OR LINK/READER FAULT. RESTART BOTH GAMES TO RECONNECT.')
                for s in slots:
                    if s.state == 'hooked':
                        s.state = 'stopped'; s.peer = None; s.client = None
                    s.notice = None
        sleep(due)


READER_NOTICE = ('PiNE.READER is legacy: PCSX2x6 v0.3.0 and later read and print Cobra cards with their own built-in card reader. Use --readers only on older PCSX2x6, or set the emulator Card Reader setting to Disabled first, otherwise two readers answer the game.')

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--slots', nargs=2, default=['28011', '28012'],
                    help='PINE ports (or socket paths), player 1 first')
    ap.add_argument('--seconds', type=float, help='stop after this long (default: until Ctrl+C)')
    ap.add_argument('--log', type=Path, help='events file (default under ~/PiNE.LINK-native-runs)')
    # PCSX2x6 v0.3.0+ emulates the Cobra card reader and printer itself, so the
    # native link runs without PiNE.READER by default. --readers brings back the
    # old PINE-bridged readers for PCSX2x6 v0.2.x.
    ap.add_argument('--readers', action='store_true',
                    help='legacy: run PiNE.READER card readers (PCSX2x6 before v0.3.0 only)')
    ap.add_argument('--no-readers', action='store_true',
                    help='link only, no PiNE.READER (the default; kept for old launchers)')
    ap.add_argument('--reader-state-dir', type=Path)
    ap.add_argument('--reader-card', action='append', default=[], metavar='SLOT:CARD')
    ap.add_argument('--reader-font-source', choices=('auto', 'hardware', 'pack', 'fallback'))
    args = ap.parse_args(argv)
    if len(set(args.slots)) != 2:
        raise SystemExit('two different PINE ports required')
    from hub.reader_paths import default_reader_state_dir, parse_reader_card_selections
    try:
        selections = parse_reader_card_selections(args.reader_card, (1, 2))
    except ValueError as exc:
        ap.error(str(exc))
    if args.readers and args.no_readers:
        ap.error('use --readers or --no-readers, not both')
    if not args.readers and (selections or args.reader_state_dir or args.reader_font_source):
        ap.error('reader options require --readers')
    out = Path.home()/'PiNE.LINK-native-runs'/uuid.uuid4().hex
    out.mkdir(parents=True)
    log = (args.log or out/'events.jsonl').open('x', encoding='utf-8', buffering=1)

    def emit(row):
        if isinstance(row, str):
            print(row, flush=True)
            row = {'event': 'message', 'text': row}
        elif row.get('event') in ('attach_failed', 'link_stopped', 'complete', 'reader_starting', 'reader_model_ready', 'reader_handshake', 'reader_disposal'):
            print(json.dumps(row), flush=True)
        log.write(json.dumps(row)+'\n')

    readers = None
    if args.readers:
        state = args.reader_state_dir or default_reader_state_dir()
        def readers():
            from research.cobra_native_readers import AttachedReaderPair
            # Each linked Cobra boot gets a fresh model/secret namespace.
            session = out / ('cobra-readers-' + uuid.uuid4().hex)
            session.mkdir(mode=0o700)
            return AttachedReaderPair(session, state, selections=selections,
                                      font_source=args.reader_font_source, emit=emit)
    emit({'event': 'rpc_completion', 'mode': completion_mode()})
    print('Logs:', out, flush=True)
    try:
        if args.readers:
            print('Cobra readers and print capture: enabled (legacy PiNE.READER; back up saved cards before testing)', flush=True)
            print(READER_NOTICE, flush=True)
        else:
            print('Cobra card reader: left to the emulator (PCSX2x6 v0.3.0+ built-in reader). PiNE.LINK runs the link only.', flush=True)
        with (timer_period() if sys.platform == 'win32' else nullcontext()):
            watch(args.slots, emit, seconds=args.seconds, readers=readers)
    except KeyboardInterrupt:
        print('Stopped.', flush=True)
    finally:
        log.close()


if __name__ == '__main__':
    main()
