"""PH-06.03 restricted discovery/staging of already owned GT3 process slots.

The manager already discovers protocol, peer and process generation. This
observer may turn a *specifically confirmed* launcher-owned slot into an
independent staged node once the same paused identity survives two polls.
It NEVER launches, pauses, acquires or adopts any unowned emulator, nor joins
an active native cohort. Each slot gets at most one installation attempt.
"""
from dataclasses import dataclass
import math
import time

from .discovery import normalize_endpoint
from .gt3_menu import IDENTITY


@dataclass(frozen=True)
class StageWatch:
    state: str = 'idle'
    reason: str = 'not armed'
    approved: tuple = ()
    staged: tuple = ()
    pending: tuple = ()
    failed: tuple = ()


class OwnedAutoStager:
    def __init__(self, staging, *, clock=time.monotonic, interval=.25, max_wait=600.):
        if (not callable(clock) or not all(type(v) in (float, int) and
                math.isfinite(v) and v > 0 for v in (interval, max_wait))
                or interval > max_wait):
            raise ValueError('bounded automatic staging observation settings required')
        self.staging, self.clock = staging, clock
        self.interval, self.max_wait = interval, max_wait
        self._approved = ()
        self._targets = ()
        self._issued = {}
        self._deadline = 0.
        self._next = 0.
        self._observed = {}  # endpoint: (token, owned identity, previous tick, count)
        self._failed = {}
        self._staged = set()
        self.status = StageWatch()

    def arm(self, endpoints, *, operator_confirmed=False):
        if operator_confirmed is not True:
            raise ValueError('explicit staging permission required')
        if self._approved:
            raise RuntimeError('automatic staging already armed')
        names = tuple(normalize_endpoint(e) for e in endpoints)
        slots = {s.endpoint for s in self.staging.hub.snapshot()}
        if not names or len(names) > 8 or len(set(names)) != len(names) or any(n not in slots for n in names):
            raise ValueError('1..8 distinct configured GT3 slots required')
        hub = self.staging.hub
        if (hub.closed or hub.cleanup_failed or hub._session_cleanup_uncertain
                or hub._reset_requested.is_set()):
            raise RuntimeError('healthy hub required')
        self._approved = names
        self._targets = names
        self._issued = {}
        self._deadline = self.clock() + self.max_wait
        self._next = 0.
        self._observed = {}
        self._failed = {}
        self._staged = set()
        return self._status('watching', 'waiting for specifically owned paused GT3 players')

    def _status(self, state, reason):
        self.status = StageWatch(state, reason, self._targets,
                                tuple(n for n in self._targets if n in self._staged),
                                tuple(n for n in self._targets
                                      if n not in self._staged and n not in self._failed),
                                tuple(n for n in self._targets if n in self._failed))
        return self.status

    def cancel(self, reason='cancelled by operator'):
        self._approved = ()
        self._observed.clear()
        self._issued.clear()
        # Existing independent stages remain owned by the hub. Cancelling a
        # staging watch must not terminate a process or dispose staged nodes.
        return self._status('cancelled', reason)

    def service(self):
        if not self._approved:
            return self.status
        now = self.clock()
        s, hub = self.staging, self.staging.hub
        if now >= self._deadline:
            self._approved = ()
            self._observed.clear()
            return self._status('expired', 'staging watch expired without all approved slots')
        if (hub.closed or hub.cleanup_failed or hub._session_cleanup_uncertain
                or hub._reset_requested.is_set() or s.admission._selected() is None):
            # Protocol selection can take time; never invalidate merely because
            # the first owned PS2 has not yet been identified.
            if hub.closed or hub.cleanup_failed or hub._session_cleanup_uncertain or hub._reset_requested.is_set():
                self._approved = ()
                return self._status('invalidated', 'hub ownership/reset changed')
            self._observed.clear()
            return self._status('watching', 'waiting for exact selected GT3 protocol')
        if now < self._next:
            return self.status
        self._next = now + self.interval
        s.reap()
        snapshots = {node.endpoint: node for node in hub.snapshot()}
        for name in self._approved:
            if name in self._staged or name in self._failed:
                continue
            issued = self._issued.get(name)
            if issued is not None:
                if s.stages.get(name) != issued:
                    self._failed[name] = 'owned installation lease was lost'
                elif issued[1].state == 'staged':
                    self._staged.add(name)
                elif issued[1].state != 'reserved':
                    self._failed[name] = 'native stage failed'
                continue
            if name in s.stages:
                # An externally/manual staged slot is observed, not adopted
                # by the auto-stager. Ownership remains the hub's.
                if s.stages[name][1].state == 'staged':
                    self._staged.add(name)
                continue
            node, owner = snapshots.get(name), s.owned.get(name)
            if node is None or owner is None:
                self._observed.pop(name, None)
                continue
            if (node.info is not None and node.info[0] != IDENTITY and
                    node.protocol_relation == 'selected'):
                self._failed[name] = 'wrong protocol'
                continue
            try:
                ready = s.admission._status(owner, node) == 'ready-for-preflight'
                if not ready:
                    # If a previously observed *owned* generation changed,
                    # it can never earn credit from the replacement process.
                    prior = self._observed.get(name)
                    if prior is not None and (owner.identity != prior[1] or node.token != prior[0]):
                        self._failed[name] = 'owned process/transport generation changed'
                    self._observed.pop(name, None)
                    continue
                prior = self._observed.get(name)
                identity = (node.token, owner.identity)
                if prior is not None and identity != prior[:2]:
                    self._failed[name] = 'owned process/transport generation changed'
                    self._observed.pop(name, None)
                    continue
                stable = (prior[3] + 1 if prior is not None and
                          0 < now - prior[2] <= 2.0 else 1)
                self._observed[name] = (identity[0], identity[1], now, stable)
                if stable >= 2:
                    # stage() repeats revision, ownership, pause and lease
                    # validation immediately before native installation.
                    sid = s.stage(name)
                    self._issued[name] = s.stages[name]
                    self._observed.pop(name, None)
            except Exception as exc:
                self._failed[name] = 'stage attempt failed: ' + type(exc).__name__
                self._observed.pop(name, None)
        if self._failed:
            self._approved = ()  # no surprise retry on same process generation
            return self._status('failed', 'one or more approved slots rejected; rearm explicitly')
        if len(self._staged) == len(self._approved):
            self._approved = ()
            return self._status('staged', 'all approved owned GT3 slots staged')
        return self._status('watching', 'waiting for repeated paused owned GT3 identification')
