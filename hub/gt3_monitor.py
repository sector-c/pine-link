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
    stable_samples: int = 0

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
        self._stable_arcade = 0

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

    def invalidate(self, reason, *, reset_generation=True):
        self._latest = MenuSnapshot(None, None, reason)
        self._stable_arcade = 0
        if reset_generation:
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
        if (self._latest.sampled_at is not None and
                not 0 <= now - self._latest.sampled_at <= self.max_age):
            self._stable_arcade = 0
        try:
            rows = tuple(self.provider(client) for client in clients)
            observed = observe_native(self.tracker, status, rows)
            finished = self.clock()
            if not 0 <= finished - now <= self.max_age:
                self.invalidate('sampling exceeded freshness budget', reset_generation=False)
            elif observed.menu.phase == 'unknown':
                self.invalidate('invalid menu evidence', reset_generation=False)
            else:
                paused = all(row['info'][1] == 1 for row in rows)
                self._stable_arcade = (self._stable_arcade + 1
                                       if observed.menu.all_arcade and paused else 0)
                self._latest = MenuSnapshot(observed, now, 'sampled', self._stable_arcade)
        except Exception as exc:
            self.invalidate('sampling failed: ' + type(exc).__name__, reset_generation=False)
        return self.snapshot(status)

    def snapshot(self, status):
        if self._key(status) != self._generation:
            return MenuSnapshot(None, None, 'topology changed')
        stamp = self._latest.sampled_at
        if stamp is not None and not 0 <= self.clock() - stamp <= self.max_age:
            return MenuSnapshot(None, None, 'sample expired')
        return self._latest
