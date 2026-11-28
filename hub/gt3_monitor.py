"""Owner-thread diagnostic monitoring for a resident, fixed GT3 cohort.

A trusted read-only observation provider supplies one record per client. The
monitor never grants admission or changes topology. Slow, failed and expired
samples cannot be presented as a current Arcade candidate.
"""
from dataclasses import dataclass
import math
import time

from .gt3_phase import observe_native


@dataclass(frozen=True)
class MenuSnapshot:
    observation: object
    sampled_at: float | None
    reason: str

    @property
    def membership_locked(self):
        return True


class MenuMonitor:
    def __init__(self, tracker, provider, *, interval=.25, max_age=1., clock=time.monotonic):
        if (not callable(provider) or not math.isfinite(interval) or
                not math.isfinite(max_age) or not 0 < interval <= max_age):
            raise ValueError('valid bounded diagnostic sampling settings required')
        self.tracker, self.provider, self.clock = tracker, provider, clock
        self.interval, self.max_age = interval, max_age
        self._next = -math.inf
        self._generation = None
        self._latest = MenuSnapshot(None, None, 'awaiting sample')

    @staticmethod
    def _key(status):
        try:
            generation = status['traffic']['topology_generation']
            count = len(status['traffic']['peers'])
            if status['stage'] == 'active' and type(generation) is int and generation >= 0 and 2 <= count <= 8:
                return generation, count
        except (KeyError, TypeError, ValueError):
            pass
        return None

    def invalidate(self, reason):
        self._latest = MenuSnapshot(None, None, reason)
        self._generation = None
        self._next = -math.inf

    def poll(self, clients, status):
        now = self.clock()
        key = self._key(status)
        if key is None or key[1] != len(clients):
            self.invalidate('invalid host status')
            return self._latest
        if key != self._generation:
            self.invalidate('topology changed')
            self._generation = key
        if now < self._next:
            return self.snapshot(status)
        self._next = now + self.interval
        try:
            rows = tuple(self.provider(client) for client in clients)
            observed = observe_native(self.tracker, status, rows)
            finished = self.clock()
            if not 0 <= finished - now <= self.max_age:
                self._latest = MenuSnapshot(None, None, 'sampling exceeded freshness budget')
            elif observed.menu.phase == 'unknown':
                self._latest = MenuSnapshot(None, None, 'invalid menu evidence')
            else:
                self._latest = MenuSnapshot(observed, now, 'sampled')
        except Exception as exc:
            self._latest = MenuSnapshot(None, None, 'sampling failed: ' + type(exc).__name__)
        return self.snapshot(status)

    def snapshot(self, status):
        if self._key(status) != self._generation:
            return MenuSnapshot(None, None, 'topology changed')
        stamp = self._latest.sampled_at
        if stamp is not None and not 0 <= self.clock() - stamp <= self.max_age:
            return MenuSnapshot(None, None, 'sample expired')
        return self._latest
