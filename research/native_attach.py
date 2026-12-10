"""Start PiNE.LINK first, then the emulators: hook Cobra as each game boots.

Watches the given PINE ports. When a Cobra game (EX or JP) boots on one, the
native link is installed in the moment between the game loading its code and
starting its networking (about 18 s at full speed), with no pause and no key
presses. Once two cabinets are hooked the link runs until Ctrl+C.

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
            if self.state in ('failed', 'stopped'):
                self.state = 'empty'   # the game was closed or reset
            self.tell('nogame', f'PORT {self.port}: EMULATOR FOUND, WAITING FOR GAME')
            return SLOW
        if serial.lower() != EX.serial:
            self.tell('unsupported', f'PORT {self.port}: UNSUPPORTED GAME OR VERSION.')
            return SLOW
        try:
            profile = self.profile()
        except (OSError, EOFError, RuntimeError, ValueError):
            self.drop()
            return SLOW
        if self.state in ('failed', 'stopped'):
            # Wait for the hard reset: the game's code leaves memory first.
            if profile is None:
                self.state = 'booting'
            return FAST
        if profile is None:
            self.state, self.loading_since = 'booting', None
            self.tell('booting', f'PORT {self.port}: COBRA BOOTING')
            return FAST
        if expected is not None and profile is not expected:
            self.tell('mismatch', f'PORT {self.port}: DIFFERENT COBRA REVISION. CLOSE AND RESTART WITH THE SAME REVISION.')
            return SLOW
        if status != 0:
            return FAST            # paused by hand; wait
        try:
            code = self.client.block(START[profile.id], 624)
        except (OSError, EOFError, RuntimeError, ValueError):
            self.drop()
            return SLOW
        if hashlib.sha256(code).hexdigest() != ORIGINAL[profile.id]:
            if self.loading_since is None:
                self.loading_since = clock()
            if clock()-self.loading_since < LOAD_GRACE:
                return FAST
            return self.fail(AttachFailed(2, 'game code is not the expected original'))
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

    def fail(self, exc):
        self.state = 'failed'
        self.tell(('failed', exc.code), FAILED.format(port=self.port, code=exc.code))
        self.say({'event': 'attach_failed', 'port': self.port, 'code': exc.code, 'detail': str(exc)})
        self.drop()            # a pinned connection is never reused
        return SLOW


def watch(endpoints, emit, *, seconds=None, readers=None, shim_for=None,
          clock=time.monotonic, sleep=time.sleep):
    """Hook both cabinets as they boot, then serve the link; repeat after a stop."""
    if shim_for is None:
        mode = completion_mode()
        shim_for = lambda profile: compiled(profile, mode)
    backend = attach_backend()
    slots = [Slot(e, i, emit, backend) for i, e in enumerate(endpoints)]
    emit('PINE.LINK READY. START BOTH EMULATORS AND THEIR GAMES. PORTS: '+', '.join(s.port for s in slots))
    started = clock()
    while seconds is None or clock()-started < seconds:
        due = SLOW
        for slot in slots:
            expected = next((s.peer.profile for s in slots if s.state == 'hooked'), None)
            due = min(due, slot.step(shim_for, expected=expected))
        hooked = [s for s in slots if s.state == 'hooked']
        if hooked:
            # Serve the first hooked cabinet at once so it is not left frozen
            # waiting for networking; the other joins when it boots.
            served = {id(s) for s in hooked}
            next_step = [clock()]

            def join():
                if clock() < next_step[0]:
                    return []
                wait = min(s.step(shim_for, expected=hooked[0].peer.profile) for s in slots if id(s) not in served) if len(served) < len(slots) else SLOW
                next_step[0] = clock()+wait
                new = []
                for s in slots:
                    if s.state == 'hooked' and id(s) not in served:
                        if s.peer.profile.id != hooked[0].peer.profile.id:
                            raise RuntimeError('ports run different Cobra revisions (EX and JP); use the same on both')
                        served.add(id(s)); new.append(s.peer)
                if new:
                    emit('LINK RUNNING. CTRL+C TO STOP.')
                return new

            if len(hooked) == len(slots):
                emit('LINK RUNNING. CTRL+C TO STOP.')
            try:
                serve_attached([s.peer for s in hooked],
                               None if seconds is None else max(1, seconds-(clock()-started)),
                               emit, readers=readers() if readers else None, join=join)
                return
            except (OSError, EOFError, RuntimeError, ValueError) as exc:
                emit({'event': 'link_stopped', 'detail': str(exc)})
                emit('LINK STOPPED: A GAME WAS RESET OR CLOSED. RESTART BOTH GAMES TO RECONNECT.')
                for s in slots:
                    if s.state == 'hooked':
                        s.state = 'stopped'; s.peer = None; s.client = None
                    s.notice = None
        sleep(due)

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--slots', nargs=2, default=['28011', '28012'],
                    help='PINE ports (or socket paths), player 1 first')
    ap.add_argument('--seconds', type=float, help='stop after this long (default: until Ctrl+C)')
    ap.add_argument('--log', type=Path, help='events file (default under ~/PiNE.LINK-native-runs)')
    args = ap.parse_args(argv)
    if len(set(args.slots)) != 2:
        raise SystemExit('two different PINE ports required')
    out = Path.home()/'PiNE.LINK-native-runs'/uuid.uuid4().hex
    out.mkdir(parents=True)
    log = (args.log or out/'events.jsonl').open('x', encoding='utf-8', buffering=1)

    def emit(row):
        if isinstance(row, str):
            print(row, flush=True)
            row = {'event': 'message', 'text': row}
        elif row.get('event') in ('attach_failed', 'link_stopped', 'complete'):
            print(json.dumps(row), flush=True)
        log.write(json.dumps(row)+'\n')

    # Card readers are not in the attach flow yet: the reader model expects to
    # meet each game from its first boot step, per cabinet. Use
    # beta-tests/TEST_COBRA_NATIVE*.cmd for readers and printing.
    readers = None
    emit({'event': 'rpc_completion', 'mode': completion_mode()})
    print('Logs:', out, flush=True)
    try:
        print('Card readers are off in this mode (use TEST_COBRA_NATIVE for readers).', flush=True)
        with (timer_period() if sys.platform == 'win32' else nullcontext()):
            watch(args.slots, emit, seconds=args.seconds, readers=readers)
    except KeyboardInterrupt:
        print('Stopped.', flush=True)
    finally:
        log.close()


if __name__ == '__main__':
    main()
