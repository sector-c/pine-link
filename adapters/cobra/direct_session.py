"""Explicit experimental Cobra relay for independently launched Linux test cabinets.
No process launch/disposal or emulator-file edits. Cold restart after any arm.
"""
import passive_timing as timing
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import stat
import struct
import sys
import threading

from arcade_profiles import EX, JP, ee_address as A
from adapters.cobra.direct import ReadOnlyPeer, pinned_pair
from pine_sol import Pine, W
from platforms import get_backend
from research.cobra_continuous_session import Startup
from research.cobra_continuous_ex_jp_candidate import run
from research.cobra_live_profile import LiveMap


class Cancelled(Exception):
    pass


class RestartRequired(RuntimeError):
    pass


def claim_generations(peers, root=None, *, reserve=True):
    """Record attempted arm before first write; never clear on disconnect.

    Local cooperative interlock, not a tamper-proof lock or storage validator.
    A new process generation has a different key. Partial claims fail closed.
    """
    root = Path('/tmp') / f'pine-link-cobra-direct-{os.getuid()}' if root is None else Path(root)
    try:
        root.mkdir(mode=0o700)
    except FileExistsError:
        pass
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        st = os.fstat(fd)
        if st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o700:
            raise RuntimeError('private Cobra restart interlock required')
        names = []
        for peer in peers:
            ident = peer.identity
            key = f'{ident.boot_id}:{ident.pid}:{ident.start_ticks}'
            names.append(hashlib.sha256(key.encode()).hexdigest())
        # Precheck reduces unnecessary partial claims. Exclusive create closes
        # the race between cooperating sessions; never remove existing claims.
        for name in names:
            try:
                os.stat(name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            raise RestartRequired('previous direct arm; fully restart both emulators')
        if not reserve:
            return
        for name in sorted(names):
            try:
                marker = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                                 0o600, dir_fd=fd)
            except FileExistsError as exc:
                raise RestartRequired('previous direct arm; fully restart both emulators') from exc
            try:
                os.fsync(marker)
            finally:
                os.close(marker)
        os.fsync(fd)
    finally:
        os.close(fd)


class DirectWriteContract:
    """Read-only until explicitly armed; only the selected built-in Cobra write contract."""
    def __init__(self, *args, **kwargs):
        self.initial_plan = None
        self.write_map = None
        self.initial_sent = False
        self.relay_enabled = False
        self.cancel = lambda: None
        self.pair_health = lambda: None
        super().__init__(*args, **kwargs)

    def check(self):
        self.cancel()
        super().check()

    def arm(self, role, pair_health, *, profile=EX):
        if role not in (0, 1) or self.initial_plan is not None:
            raise RuntimeError('invalid or repeated direct arm')
        m = LiveMap(profile)
        self.write_map = m
        self.initial_plan = W(A(m.mirror), role) + W(A(m.flags), 0x61 + 8 * role)
        self.pair_health = pair_health

    def enable_relay(self):
        if not self.initial_sent:
            raise RuntimeError('initialization not attempted')
        self.relay_enabled = True

    def call(self, command):
        if not isinstance(command, bytes) or not command or command[0] != 6:
            return super().call(command)
        started_ns = timing.now()
        success = False
        try:
            self.pair_health()
            self.check()
            if not self.relay_enabled:
                if self.initial_plan is None or self.initial_sent or command != self.initial_plan:
                    raise RuntimeError('unapproved direct initialization batch')
                # Latch before sending; an uncertain response is never replayed.
                self.initial_sent = True
            else:
                # Existing engine publishes contiguous RX body words, header last.
                if len(command) % 9 or not 18 <= len(command) <= 512 * 9:
                    raise RuntimeError('invalid Cobra RX batch length')
                records = tuple(struct.iter_unpack('<BII', command))
                base = A(self.write_map.rx)
                expected = tuple(range(base + 4, base + 4 * len(records), 4)) + (base,)
                if any(op != 6 for op, _, _ in records) or tuple(a for _, a, _ in records) != expected:
                    raise RuntimeError('invalid Cobra RX write contract')
            result = self.client.call(command)
            self.check()
            if result:
                raise RuntimeError('unexpected direct write reply')
            success = True
            return result
        finally:
            if timing.ENABLED:
                timing.record('peer_operation', endpoint=self.endpoint,
                              operation='write', start_ns=started_ns,
                              duration_ns=timing.now()-started_ns, success=success)


class DirectPeer(DirectWriteContract, ReadOnlyPeer):
    """Linux direct peer using the selected built-in write contract."""


def run_pinned(peers, readiness_health, remaining, seconds, evidence, *, stop,
               startup_factory=Startup, relay=run, claim=claim_generations,
               on_arm=lambda: None, expected_order=None, profile=EX):
    """Run on exclusively leased pinned peers; caller owns connection cleanup."""
    def cancel():
        if stop.is_set():
            raise Cancelled('direct session cancelled')

    for peer in peers:
        peer.cancel = cancel

    def health():
        cancel()
        for peer in peers:
            peer.check()

    claim(peers, reserve=False)
    if profile is not EX and profile is not JP:
        raise ValueError('built-in Cobra revision required')
    startup = startup_factory(peers, profile=profile)
    if expected_order is not None:
        startup.order = expected_order

    attempted = False

    def arm():
        nonlocal attempted
        readiness_health()
        if startup.detected_profile is not profile or set(startup.order or ()) != {0, 1}:
            raise RuntimeError(f'{profile.id.split(".")[1].upper()} native role admission required')
        claim(peers, reserve=True)
        attempted = True
        on_arm()
        for i, peer in enumerate(startup.clients):
            peer.arm(i, health, profile=profile)
        health()

    try:
        result = startup.initialize(remaining(), health=readiness_health, before_write=arm)
    finally:
        # Record admission evidence even when the relay never starts. Do not
        # let diagnostic persistence mask the original session outcome.
        try:
            report = getattr(startup, 'readiness_evidence', None)
            if callable(report):
                (evidence / 'readiness.json').write_text(json.dumps(report(), indent=2), encoding='utf-8')
        except Exception as exc:
            print('COBRA readiness evidence unavailable:', type(exc).__name__, file=sys.stderr)
    if not attempted or not startup.attempted or result.get('revision') != profile.id:
        raise RuntimeError('unexpected direct initialization result')
    health()
    for peer in peers:
        peer.enable_relay()
    (evidence / 'initialization.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(f'Experimental {profile.id} direct relay active; restart both VMs after stop.', flush=True)
    relay(startup.clients, evidence, seconds, profile=profile, cold=True)
    health()
    return 0


def session(endpoints, timeout, seconds, evidence, *, backend, stop,
            client_factory=Pine, startup_factory=Startup, relay=run,
            claim=claim_generations, expected_generations=None, profile=EX):
    if not (seconds is None and expected_generations is not None) and (
            type(seconds) is not int or not 1 <= seconds <= 1800):
        raise ValueError('relay duration must be 1-1800 seconds')
    if not backend.capabilities.private_file_permissions:
        raise ValueError('verified private evidence permissions required')
    evidence = Path(evidence)
    evidence.mkdir(mode=0o700)
    attempted = False

    def cancel():
        if stop.is_set():
            raise Cancelled('direct session cancelled')

    try:
        with pinned_pair(endpoints, timeout, backend=backend,
                         client_factory=client_factory, peer_factory=DirectPeer,
                         cancel=cancel) as (peers, readiness_health, remaining):
            if expected_generations is not None and tuple(p.identity for p in peers) != tuple(expected_generations):
                raise RuntimeError('automatic discovery generations changed before pin')
            def on_arm():
                nonlocal attempted
                attempted = True
            return run_pinned(peers, readiness_health, remaining, seconds, evidence,
                              stop=stop, startup_factory=startup_factory, relay=relay,
                              claim=claim, on_arm=on_arm, profile=profile)
    except Cancelled:
        return 130
    finally:
        # No restoration claim: native state may contain pending traffic.
        print('Direct connections closed; emulators remain user-owned.' +
              (' Fully restart both emulators before another session.' if attempted else ''), flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('endpoints', nargs=2, help='absolute local Unix socket paths')
    parser.add_argument('--startup-timeout', type=int, default=130)
    parser.add_argument('--revision', choices=('ex', 'jp'), default='ex', help='assert expected native revision')
    parser.add_argument('--seconds', type=int, default=180)
    parser.add_argument('--evidence', required=True, type=Path, help='new private directory outside cabinet data')
    parser.add_argument('--confirm-disposable', action='store_true', required=True,
                        help='independent matching Cobra test cabinets, no reset/save-state, fully restart after session')
    args = parser.parse_args(argv)
    stop = threading.Event()
    previous = {}
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            previous[sig] = signal.signal(sig, lambda *_: stop.set())
        return session(args.endpoints, args.startup_timeout, args.seconds, args.evidence,
                       backend=get_backend(), stop=stop, profile={'ex': EX, 'jp': JP}[args.revision])
    except (OSError, EOFError, RuntimeError, ValueError, struct.error) as exc:
        print('Cobra direct session rejected/stopped:', exc, file=sys.stderr, flush=True)
        return 1
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


if __name__ == '__main__':
    raise SystemExit(main())
