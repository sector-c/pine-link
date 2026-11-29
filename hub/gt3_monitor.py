"""Owner-thread diagnostic monitoring for a resident, fixed GT3 cohort.

A trusted read-only observation provider supplies one record per client. The
monitor never grants admission or changes topology. Slow, failed and expired
samples cannot be presented as a current Arcade candidate.
"""
from dataclasses import dataclass, replace
import math
import time

from .gt3_phase import observe_native
from .gt3_menu import IDENTITY
from .gt3_race import RaceLifecycle
from .gt3_diagnostics import LinkEntryTracker, ResultMonitor


@dataclass(frozen=True)
class MenuSnapshot:
    observation: object
    sampled_at: float | None
    reason: str
    stable_samples: int = 0
    stable_link_arming: int = 0
    race: object = None
    link_advisory: str | None = None
    result_progress: object = None
    result_rejections: tuple = ()

    @property
    def membership_locked(self):
        return True


class MenuMonitor:
    def __init__(self, tracker, provider, *, interval=.25, max_age=1., clock=time.monotonic, result_provider=None):
        if (not callable(provider) or not math.isfinite(interval) or
                not math.isfinite(max_age) or not 0 < interval <= max_age):
            raise ValueError('valid bounded diagnostic sampling settings required')
        self.tracker, self.provider, self.clock = tracker, provider, clock
        self.interval, self.max_age = interval, max_age
        self.race = RaceLifecycle()
        self.link_entry = LinkEntryTracker()
        self.results = (ResultMonitor(result_provider, clock, max_age=max_age,
                                      interval=min(.5, max_age))
                        if result_provider is not None else None)
        self._next = -math.inf
        self._generation = None
        self._latest = MenuSnapshot(None, None, 'awaiting sample')
        self._stable_arcade = 0
        self._stable_link_arming = 0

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
        self.race.invalidate()
        self.link_entry.invalidate()
        if self.results is not None:
            self.results.invalidate()
        self._latest = MenuSnapshot(None, None, reason)
        self._stable_arcade = 0
        self._stable_link_arming = 0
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
            self._stable_link_arming = 0
            self.race.invalidate()
            self.link_entry.invalidate()
            if self.results is not None:
                self.results.invalidate()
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
                # A separate, narrowly-qualified native control handoff state:
                # the game's ar/top is still installed but its menu decision
                # has been issued. Do not misclassify this as ordinary Arcade.
                # Only native-drained control-only transport may authorize it.
                arming = (paused and observed.transport.phase == 'control-only'
                          and not observed.transport.frame_history
                          and observed.menu.phase == 'transition'
                          and len(observed.menu.peers) == len(rows)
                          and all(row['info'][0] == IDENTITY
                                  and row['consistent'] is True
                                  and row['name'] == 'ar/top' and row['exited'] == 0
                                  and row['decided'] == 1 and row['layout']
                                  and row['owner'] for row in rows))
                self._stable_link_arming = self._stable_link_arming + 1 if arming else 0
                self._latest = MenuSnapshot(observed, now, 'sampled',
                                            self._stable_arcade, self._stable_link_arming,
                                            self.race.observe(observed),
                                            self.link_entry.observe(observed, rows, status, now),
                                            None if self.results is None else
                                            self.results.poll(clients, observed, rows))
        except Exception as exc:
            self.invalidate('sampling failed: ' + type(exc).__name__, reset_generation=False)
        return self.snapshot(status)

    def snapshot(self, status):
        if self._key(status) != self._generation:
            return MenuSnapshot(None, None, 'topology changed')
        stamp = self._latest.sampled_at
        if stamp is not None and not 0 <= self.clock() - stamp <= self.max_age:
            return MenuSnapshot(None, None, 'sample expired')
        if self.results is not None:
            return replace(self._latest, result_progress=self.results.snapshot(),
                           result_rejections=self.results.rejection_snapshot())
        return self._latest
