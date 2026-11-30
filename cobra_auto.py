"""Opt-in automatic EX routing for the ordinary two-endpoint supervisor.

Only verified local Unix peer generations. Does not own or launch emulators.
A direct handoff is terminal for this supervisor invocation; restart both VMs
before a new writable session. Not a production release qualification.
"""
import math
from pathlib import Path
import struct
import tempfile
import time
from functools import partial

from platforms import get_backend
from cobra_direct_session import session
from research.cobra_continuous_ex_jp_candidate import run


def eligible(a, b, *, backend=None):
    backend = get_backend() if backend is None else backend
    c = backend.capabilities
    return (c.unix_discovery and c.peer_identity and c.process_identity
            and c.private_file_permissions
            and all(Path(p.endpoint).is_absolute() for p in (a, b)))


class StopAtDeadline:
    def __init__(self, stop, deadline):
        self.stop, self.deadline = stop, deadline

    def is_set(self):
        return self.stop.is_set() or time.monotonic() >= self.deadline


def connect_pair(a, b, shutdown, deadline, *, backend=None, session_factory=session):
    backend = get_backend() if backend is None else backend
    if not eligible(a, b, backend=backend):
        raise ValueError('automatic Cobra EX requires verified local Unix sockets')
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
        root = Path(tempfile.mkdtemp(prefix='pine-link-cobra-auto-'))
        print('COBRA EX AUTO: experimental direct session; evidence:', root / 'session', flush=True)
        result = session_factory((a.endpoint, b.endpoint), timeout, 1800, root / 'session',
                                 backend=backend, stop=stop,
                                 relay=partial(run, phase89_policy='budgeted'))
        if result == 130 and stop.is_set():
            return 0
        return result
    except (OSError, EOFError, RuntimeError, ValueError, struct.error) as exc:
        print('COBRA EX AUTO STOPPED:', exc, '; no automatic retry', flush=True)
        return 1
