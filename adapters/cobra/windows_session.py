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
    """Qualification-only EX peer; retains the full Windows continuity checks."""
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
