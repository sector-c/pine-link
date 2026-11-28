"""Opt-in one-shot staging of an explicitly authorized fresh GT3 process.

Never starts or pauses an emulator, connects a cohort, or changes membership.
Only the hub owner thread services pending requests.
"""
from dataclasses import dataclass
import time

from .discovery import normalize_endpoint
from .gt3_menu import IDENTITY, _checked


@dataclass(frozen=True)
class StageRequest:
    owner: object
    deadline: float
    generation: int | None


class AutoStaging:
    def __init__(self, staging, *, clock=time.monotonic):
        self.staging, self.clock = staging, clock
        self.pending = {}
        self.inflight = {}
        self.status = {}

    def arm(self, endpoint, *, operator_confirmed=False):
        s = self.staging
        name = normalize_endpoint(endpoint)
        owner = s.owned.get(name)
        if operator_confirmed is not True or owner is None:
            raise ValueError('explicit approval of a launcher-owned slot required')
        if s.menu_provider is None:
            raise ValueError('native menu observation provider required')
        s.reap()
        slot = next((x for x in s.hub.snapshot() if x.endpoint == name), None)
        if (slot is None or slot.session or slot.quarantined or
                owner.process.poll() is not None or name in self.pending):
            raise ValueError('live unleased owned slot required')
        selected = s.admission._selected()
        self.pending[name] = StageRequest(owner, self.clock()+120.,
                                          None if selected is None else selected.generation)
        self.status[name] = 'waiting for owned paused VM'

    def cancel(self, endpoint=None):
        names = tuple(self.pending) if endpoint is None else (normalize_endpoint(endpoint),)
        for name in names:
            if self.pending.pop(name, None) is not None:
                self.status[name] = 'cancelled'

    def service(self):
        s, h = self.staging, self.staging.hub
        s.reap()
        for name, sid in tuple(self.inflight.items()):
            stage = s.stages.get(name)
            if stage is None or stage[0] != sid:
                self.status[name] = 'reservation ended before staging'
                del self.inflight[name]
            elif stage[1].state == 'staged':
                self.status[name] = 'staged'
                del self.inflight[name]
        if h.closed or h.cleanup_failed or h._session_cleanup_uncertain or h._reset_requested.is_set():
            self.cancel()
            return
        selected = s.admission._selected()
        slots = {x.endpoint: x for x in h.snapshot()}
        for name, request in tuple(self.pending.items()):
            owner, slot = request.owner, slots.get(name)
            if (slot is None or s.owned.get(name) is not owner or
                    owner.process.poll() is not None or
                    s.identity_provider(owner.process.pid) != owner.identity or
                    slot.session or slot.quarantined or self.clock() >= request.deadline or
                    (request.generation is not None and
                     (selected is None or selected.generation != request.generation))):
                del self.pending[name]
                self.status[name] = 'invalidated or expired'
                continue
            if selected is None:
                continue
            if request.generation is None:
                request = StageRequest(owner, request.deadline, selected.generation)
                self.pending[name] = request
            if s.admission._status(owner, slot) != 'ready-for-preflight':
                continue
            # Consume before reservation; uncertain writes are never retried.
            del self.pending[name]
            try:
                sid = s.stage(name, automatic=True)
            except (ValueError, RuntimeError, OSError) as exc:
                self.status[name] = 'reservation rejected: ' + type(exc).__name__
            else:
                self.inflight[name] = sid
                self.status[name] = 'reserved; awaiting fresh pinned Arcade evidence'


class FreshStageGate:
    """Two distinct bounded pinned observations; no guest mutation."""
    def __init__(self, provider, *, clock=time.monotonic):
        self.provider, self.clock = provider, clock
        self.deadline = clock()+30.
        self.previous = None

    def ready(self, peer):
        now = self.clock()
        if now >= self.deadline:
            raise RuntimeError('automatic staging evidence timed out')
        if self.previous is not None and now-self.previous < .15:
            return False
        try:
            row = self.provider(peer)
            phase, watch = _checked(row)
            valid = (phase == 'arcade' and row['info'] == (IDENTITY, 1)
                     and watch['session_state'] == 0 and watch['driver_pointer'] > 0
                     and not any(watch[k] for k in ('sequence', 'node_count', 'node_mask')))
        except (KeyError, TypeError, ValueError, OSError, RuntimeError):
            valid = False
        end = self.clock()
        if not valid or not 0 <= end-now <= .5 or end >= self.deadline:
            self.previous = None
            return False
        ready = self.previous is not None and .15 <= now-self.previous <= 1.
        self.previous = now
        return ready
