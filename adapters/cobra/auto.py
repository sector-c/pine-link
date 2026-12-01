"""Opt-in automatic Cobra routing for the ordinary two-endpoint supervisor.

Only verified local Unix peer generations. Does not own or launch emulators.
After handoff, the supervisor requires two fresh process generations
before a new writable session. Not a production release qualification.
"""
import math
from pathlib import Path
import struct
import shutil
from collections import deque
import tempfile
import time
from functools import partial

from arcade_profiles import EX, JP
from platforms import get_backend
from adapters.cobra.direct import ReadOnlyPeer
from adapters.cobra.direct_session import session
from research.cobra_continuous_ex_jp_candidate import run


def eligible(a, b, *, backend=None):
    backend = get_backend() if backend is None else backend
    c = backend.capabilities
    return (c.unix_discovery and c.peer_identity and c.process_identity
            and c.private_file_permissions
            and all(Path(p.endpoint).is_absolute() for p in (a, b)))


def observed_generations(a, b, *, backend=None):
    """Observe two distinct process generations without pinning discovery clients."""
    backend = get_backend() if backend is None else backend
    try:
        peers = tuple(ReadOnlyPeer(p, backend, pin=False) for p in (a, b))
        if peers[0].key == peers[1].key or peers[0].identity == peers[1].identity:
            return None
        return tuple(p.identity for p in peers)
    except (OSError, EOFError, RuntimeError, ValueError, struct.error):
        return None


class EvidenceRetention:
    """Keep the last three attempts made by this supervisor, never other runs."""
    def __init__(self):
        self.roots = deque()

    def new(self):
        root = Path(tempfile.mkdtemp(prefix='pine-link-cobra-auto-'))
        self.roots.append(root)
        while len(self.roots) > 3:
            shutil.rmtree(self.roots[0])
            self.roots.popleft()
        return root / 'session'


class StopAtDeadline:
    def __init__(self, stop, deadline):
        self.stop, self.deadline = stop, deadline

    def is_set(self):
        return self.stop.is_set() or time.monotonic() >= self.deadline


def connect_pair(a, b, shutdown, deadline, *, generations, retention,
                 backend=None, session_factory=session, profile=EX):
    if profile is not EX and profile is not JP:
        raise ValueError('built-in Cobra revision required')
    backend = get_backend() if backend is None else backend
    if not eligible(a, b, backend=backend):
        raise ValueError('automatic Cobra requires verified local Unix sockets')
    stop = StopAtDeadline(shutdown, deadline)
    if stop.is_set():
        return 0
    try:
        # PCSX2x6 serves one active PINE connection. Close both discovery
        # connections before acquiring fresh, pinned connections; Startup
        # must independently re-identify and validate the native roles.
        a.close()
        b.close()
        if stop.is_set():
            return 0
        left = deadline - time.monotonic()
        timeout = 130 if math.isinf(left) else max(1, min(130, math.ceil(left)))
        if stop.is_set():
            return 0
        evidence = retention.new()
        print('COBRA AUTO:', profile.id, 'experimental direct session; evidence:', evidence, flush=True)
        result = session_factory((a.endpoint, b.endpoint), timeout, None, evidence,
                                 backend=backend, stop=stop, expected_generations=generations, profile=profile,
                                 relay=partial(run, phase89_policy='budgeted' if profile is EX else None, bounded_trace=True))
        if result == 130 and stop.is_set():
            return 0
        return result
    except (OSError, EOFError, RuntimeError, ValueError, struct.error) as exc:
        print('COBRA AUTO STOPPED:', exc, '; waiting for fresh emulator processes', flush=True)
        return 1
