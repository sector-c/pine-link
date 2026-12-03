"""Explicit Windows EX qualification, never normal automatic admission.

Uses the existing non-owning pinned session and game-specific write contract.
Native timing and gameplay must still be qualified; default remains read-only.
"""
import argparse
from functools import partial
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import threading
import time
import passive_timing as timing
import uuid

from arcade_profiles import EX
from adapters.cobra.direct_session import Cancelled, DirectWriteContract, RestartRequired, run_pinned
from adapters.cobra.windows_direct import WindowsReadOnlyPeer, pinned_windows_pair
from pine_sol import Pine
from hub.console import ShutdownController
from platforms import get_backend
from platforms.windows_cohort import check_private_profile
from platforms.windows_paths import local_directory
from platforms.windows_profile import create_private_directory
from research.cobra_continuous_session import Startup
from research.cobra_continuous_ex_jp_candidate import run


FULL_CHECK_INTERVAL_MS = 1000


def _full_check_interval_ns():
    """Interval between full Windows ownership checks during the relay.

    Default 1000 ms. Linux tests with a simulated 17 ms Windows check stall
    linked quickly at 1 s and slowly at 250 ms; per-operation checks failed
    above about 0.03-0.05 ms each. PINE_COBRA_WINDOWS_FULL_CHECK_MS accepts
    50-1000 for diagnostics. PINE_COBRA_WINDOWS_FULL_CHECKS=1 restores the
    old full check on every operation as an A/B control.
    """
    if os.environ.get('PINE_COBRA_WINDOWS_FULL_CHECKS') == '1':
        return 0
    raw = os.environ.get('PINE_COBRA_WINDOWS_FULL_CHECK_MS', '')
    try:
        value = int(raw) if raw.strip() else FULL_CHECK_INTERVAL_MS
    except ValueError:
        value = FULL_CHECK_INTERVAL_MS
    return max(50, min(FULL_CHECK_INTERVAL_MS, value)) * 1_000_000


class WindowsDirectPeer(DirectWriteContract, WindowsReadOnlyPeer):
    """Windows EX peer: strict boundaries, timed ownership checks while relaying.

    Strict (full TCP-table corroboration plus process handle and pin) on every
    check before the relay is enabled: attach, pin, hub lease adoption, game
    detection, initialization, arm and the one-time initial write. Also strict
    for every metadata read (info), so a game or identity change is always
    caught by a full check, and whenever the cheap checks fail or the timer
    expires.

    While relaying, every read and every write (including the pair health
    check before a write) runs a cheap check: cancellation, the retained
    process handle has not exited, and the pinned connection epoch is
    unchanged. The full check runs at most once per interval per peer, inline
    in the relay thread and outside the PINE lock (see
    Pine.connection_process_snapshot). The two peers' timers are offset by
    half an interval so both full checks never land in the same relay pass.
    Native packet guards, the mismatch budget, the RX write contract and the
    process-generation markers are unchanged.
    """

    def __init__(self, *args, **kwargs):
        self.full_check_interval_ns = _full_check_interval_ns()
        self._last_full_check_ns = None
        self._role = 0
        self.fast_checks = 0
        self.fast_check_seconds = 0.0
        self.max_fast_check_seconds = 0.0
        super().__init__(*args, **kwargs)

    # Compatibility for older diagnostics and tests.
    @property
    def fast_reads(self):
        return self.full_check_interval_ns > 0

    def full_check(self):
        """Strict identity check; never cached across a failure."""
        self._last_full_check_ns = None
        start = time.monotonic_ns()
        super().check()
        self._last_full_check_ns = start

    def check(self):
        if not self.relay_enabled or not self.full_check_interval_ns:
            return self.full_check()
        return self._relay_check()

    def _relay_check(self):
        self.cancel()
        last = self._last_full_check_ns
        now = time.monotonic_ns()
        if last is None or not 0 <= now - last < self.full_check_interval_ns:
            return self.full_check()
        started_ns = timing.now()
        start = time.perf_counter()
        try:
            watch = self.watch
            alive = getattr(watch, 'alive', None) if watch is not None else None
            if (watch is None or not (alive() if callable(alive) else watch.current() == self.identity) or
                    not self.client.connection_is_pinned(self.epoch)):
                raise RuntimeError('Windows TCP peer or process generation changed')
        except BaseException:
            self._last_full_check_ns = None
            raise
        finally:
            elapsed = time.perf_counter() - start
            self.fast_checks += 1
            self.fast_check_seconds += elapsed
            self.max_fast_check_seconds = max(self.max_fast_check_seconds, elapsed)
            if timing.ENABLED:
                timing.record('peer_fast_check', endpoint=self.endpoint,
                              start_ns=started_ns, duration_ns=timing.now()-started_ns)

    def info(self):
        # Game and status metadata is an identity boundary: always strict.
        started_ns = timing.now()
        success = False
        try:
            self.full_check()
            result = self.client.info()
            self.full_check()
            success = True
            return result
        except BaseException:
            self._last_full_check_ns = None
            raise
        finally:
            if timing.ENABLED:
                timing.record('peer_operation', endpoint=self.endpoint,
                              operation='read', start_ns=started_ns,
                              duration_ns=timing.now()-started_ns, success=success)

    def _read(self, operation, *args):
        try:
            return super()._read(operation, *args)
        except BaseException:
            self._last_full_check_ns = None
            raise

    def call(self, command):
        try:
            return super().call(command)
        except BaseException:
            self._last_full_check_ns = None
            raise

    def arm(self, role, pair_health, *, profile=EX):
        if profile is not EX:
            raise ValueError('Windows qualification is EX only')
        result = super().arm(role, pair_health, profile=profile)
        self._role = role
        return result

    def enable_relay(self):
        super().enable_relay()
        # Stagger the two cabinets' full checks by half an interval.
        if self._last_full_check_ns is not None and self._role == 1:
            self._last_full_check_ns -= self.full_check_interval_ns // 2

    def timing(self):
        report = super().timing()
        report.update(read_verification_policy=(
                          f'timed-{self.full_check_interval_ns // 1_000_000}ms'
                          if self.full_check_interval_ns else 'full'),
                      fast_checks=self.fast_checks,
                      fast_mean_ms=1000*self.fast_check_seconds/max(1, self.fast_checks),
                      fast_max_ms=1000*self.max_fast_check_seconds)
        return report


class WindowsStore:
    """Cooperative restart markers and private evidence beneath trusted LocalAppData.

    No administrator or hostile same-account protection is claimed. The caller's
    LocalAppData parent must be trusted. Existing roots must pass the same ACL
    check as newly created roots; never repair or adopt a permissive directory.
    """
    def __init__(self, parent, *, create=create_private_directory, verify=check_private_profile):
        self.parent = local_directory(parent)
        self.root = self.parent / 'PiNE-LINK-Cobra-Direct'
        self.create, self.verify = create, verify
        try:
            create(self.parent, self.root.name)
        except OSError as exc:
            if not isinstance(exc, FileExistsError) and getattr(exc, 'winerror', None) != 183:
                raise
        self.check()

    def check(self):
        if local_directory(self.root) != self.root:
            raise ValueError('unexpected Windows Cobra storage root')
        self.verify(self.root)

    def claim(self, peers, *, reserve=True):
        self.check()
        names = []
        for peer in peers:
            i = peer.identity
            if i.boot_id != 'windows-filetime' or i.pid <= 0 or i.start_ticks <= 0:
                raise ValueError('Windows process generation required')
            names.append('arm-' + hashlib.sha256(f'{i.boot_id}:{i.pid}:{i.start_ticks}'.encode()).hexdigest())
        if len(names) != 2 or len(set(names)) != 2:
            raise ValueError('two distinct Windows generations required')
        for name in names:
            try:
                (self.root / name).lstat()
            except FileNotFoundError:
                continue
            raise RestartRequired('previous Windows direct arm; fully restart both emulators')
        if reserve:
            for name in sorted(names):
                try:
                    # Exclusive create refuses every existing object, including links.
                    with (self.root / name).open('xb') as f:
                        f.flush()
                        os.fsync(f.fileno())
                except FileExistsError as exc:
                    raise RestartRequired('previous Windows direct arm; fully restart both emulators') from exc

    def new_evidence(self):
        self.check()
        path = self.create(self.root, 'session-' + uuid.uuid4().hex)
        self.verify(local_directory(path))
        return path


def qualify(endpoints, timeout, seconds, *, backend, stop, store,
            client_factory=Pine, startup_factory=Startup, relay=None):
    """Bounded explicitly authorized session; no automatic routing or replay."""
    if type(seconds) is not int or not 1 <= seconds <= 1800:
        raise ValueError('qualification duration must be 1-1800 seconds')
    if relay is None:
        relay = partial(run, phase89_policy='budgeted', bounded_trace=True)

    def cancel():
        if stop.is_set():
            raise Cancelled('Windows direct session cancelled')

    try:
        cancel()
        with pinned_windows_pair(endpoints, timeout, backend=backend, client_factory=client_factory,
                                 peer_factory=WindowsDirectPeer, cancel=cancel) as (peers, health, remaining):
            evidence = store.new_evidence()
            print('Windows EX qualification evidence:', evidence, flush=True)
            try:
                return run_pinned(peers, health, remaining, seconds, evidence, stop=stop,
                                  startup_factory=startup_factory, relay=relay, claim=store.claim)
            finally:
                (evidence / 'peer-timing.json').write_text(
                    json.dumps([p.timing() for p in peers], indent=2), encoding='utf-8')
    except Cancelled:
        return 130
    finally:
        print('Windows qualification ended; emulators remain user-owned. Restart both before another writable session.', flush=True)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('endpoints', nargs=2, help='two explicit numeric localhost PINE ports')
    p.add_argument('--startup-timeout', type=int, default=130)
    p.add_argument('--seconds', type=int, default=180)
    p.add_argument('--confirm-disposable', action='store_true', required=True,
                   help='independent EX test cabinets, no other PINE clients, reset or save-state load; restart after stop')
    args = p.parse_args(argv)
    if sys.platform != 'win32':
        print('Windows EX qualification requires native Windows.', file=sys.stderr)
        return 2
    stop = threading.Event()
    try:
        store = WindowsStore(Path(os.environ['LOCALAPPDATA']))
        with ShutdownController(stop):
            return qualify(args.endpoints, args.startup_timeout, args.seconds, backend=get_backend(), stop=stop, store=store)
    except (OSError, EOFError, RuntimeError, ValueError, KeyError, struct.error) as exc:
        print('Windows EX qualification rejected/stopped:', exc, file=sys.stderr)
        return 1
