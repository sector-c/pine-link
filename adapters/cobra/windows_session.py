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


class WindowsDirectPeer(DirectWriteContract, WindowsReadOnlyPeer):
    """Qualification-only EX peer with optional, bounded read-side experiment.

    Full ownership checks remain mandatory for admission, metadata, writes,
    pair health and explicit check() calls. Only active relay data reads may
    use the recent corroboration plus the retained process handle and pin.
    """
    READ_VERIFY_INTERVAL_NS = 8_000_000

    def __init__(self, *args, **kwargs):
        self.fast_reads = os.environ.get('PINE_COBRA_WINDOWS_FAST_READS') == '1'
        self._last_full_check_ns = None
        self.fast_checks = 0
        self.fast_check_seconds = 0.0
        self.max_fast_check_seconds = 0.0
        super().__init__(*args, **kwargs)

    def check(self):
        # Invalidate before checking: a failure cannot leave reusable evidence.
        self._last_full_check_ns = None
        start = time.monotonic_ns() if self.fast_reads else None
        super().check()
        self._last_full_check_ns = start

    def _check_read(self):
        self.cancel()
        last = self._last_full_check_ns
        now = time.monotonic_ns()
        if last is None or not 0 <= now - last < self.READ_VERIFY_INTERVAL_NS:
            return self.check()
        started_ns = timing.now()
        start = time.perf_counter()
        try:
            if (self.watch is None or self.watch.current() != self.identity or
                    not self.client.connection_is_pinned(self.epoch) or
                    self.watch.current() != self.identity):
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
        # The lock wait or process query may itself have consumed the interval.
        # Measure a fallback full check separately, without nesting timing spans.
        if not 0 <= time.monotonic_ns() - last < self.READ_VERIFY_INTERVAL_NS:
            return self.check()

    def _read(self, operation, *args):
        if not self.fast_reads or not self.relay_enabled or operation == self.client.info:
            return super()._read(operation, *args)
        started_ns = timing.now()
        success = False
        try:
            self._check_read()
            result = operation(*args)
            self._check_read()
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

    def timing(self):
        report = super().timing()
        report.update(read_verification_policy=('bounded-8ms' if self.fast_reads else 'full'),
                      fast_checks=self.fast_checks,
                      fast_mean_ms=1000*self.fast_check_seconds/max(1, self.fast_checks),
                      fast_max_ms=1000*self.max_fast_check_seconds)
        return report

    def arm(self, role, pair_health, *, profile=EX):
        if profile is not EX:
            raise ValueError('Windows qualification is EX only')
        return super().arm(role, pair_health, profile=profile)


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
