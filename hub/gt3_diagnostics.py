"""Bounded, observation-only GT3 startup and result progress diagnostics."""
from dataclasses import dataclass
import math


class LinkEntryTracker:
    """Recognize a quiet running pre-frame Arcade transition; never retry it."""
    def __init__(self):
        self.invalidate()

    def invalidate(self):
        self.key = self.since = None

    def observe(self, observation, rows, status, now):
        t, menu = observation.transport, observation.menu
        if (t.phase != 'control-only' or t.frame_history or menu.phase != 'transition'
                or not all(r['info'][1] == 0 and r['name'] == 'ar/top'
                           for r in rows)):
            self.invalidate()
            return None
        try:
            counts = tuple((p['pfim_requests'], p['pfim_completions_published'],
                            p['pfis_requests']) for p in status['traffic']['peers'])
            if (len(counts) != len(rows) or not all(type(v) is int and v >= 0
                    for p in counts for v in p) or
                    not all(a == b and a > 0 and c == 0 for a,b,c in counts)):
                raise ValueError('invalid or pending traffic')
        except (KeyError, TypeError, ValueError):
            self.invalidate()
            return None
        key = (t.generation, counts)
        if key != self.key or self.since is None or now < self.since:
            self.key, self.since = key, now
        if now-self.since >= 3.:
            return 'quiet-link-transition: verify Arcade screen and retry normal i.LINK entry if returned'
        return None


@dataclass(frozen=True)
class ResultProgress:
    state: str
    peers: tuple = ()
    completed: bool = False
    membership_locked: bool = True


def _result_state(r):
    if r.first_goal and r.result_started and r.board_running:
        if r.board_animation_done:
            if r.end_timer < 0 and (r.all_finished or r.wait_timer < 0):
                return 'end-timer-candidate'
            return 'board-ready-candidate'
        return 'board-running-candidate'
    if r.first_goal:
        return 'first-goal-candidate'
    return 'race-object-candidate'


class ResultMonitor:
    """Optional owner-thread reads, never a completion or membership gate.

    Quiet frame history is sampled only while the immediately preceding
    fresh frame-anchored object identity and native sequence remain valid.
    Unknown/menu/generation changes, gaps and sequence regression revoke it.
    """
    def __init__(self, provider, clock, *, interval=.5, max_age=1.):
        if not callable(provider) or not callable(clock) or not math.isfinite(interval) or not math.isfinite(max_age) or not 0 < interval <= max_age:
            raise ValueError('bounded result sampling required')
        self.provider, self.clock = provider, clock
        self.interval, self.max_age = interval, max_age
        self.invalidate()

    def invalidate(self):
        self.key = self.sequences = self.stamp = None
        self.next = -math.inf
        self.latest = None

    def snapshot(self):
        if self.stamp is None or not 0 <= self.clock()-self.stamp <= self.max_age:
            return None
        return self.latest

    def poll(self, clients, observation, rows):
        now = self.clock()
        t, menu = observation.transport, observation.menu
        if (t.phase not in ('frame-exchange', 'frame-history') or not t.frame_history
                or menu.phase != 'no-active-page' or len(rows) != len(clients)):
            self.invalidate()
            return None
        sequences = tuple(r['watches'][2] for r in rows)
        if not all(type(v) is int and v > 0 for v in sequences):
            self.invalidate()
            return None
        if (self.stamp is None or not 0 <= now-self.stamp <= self.max_age
                or self.key[0] != t.generation or any(a < b for a,b in
                    zip(sequences, self.sequences))):
            self.invalidate()
        if t.phase == 'frame-history' and self.key is None:
            return None
        if now < self.next:
            self.sequences = sequences
            return self.latest
        try:
            candidates = tuple(self.provider(p) for p in clients)
            key = (t.generation, tuple((r.organization, r.race) for r in candidates))
            states = tuple(_result_state(r) for r in candidates)
            end = self.clock()
            if (not 0 <= end-now <= self.max_age or
                    (t.phase == 'frame-history' and self.key != key)):
                raise ValueError('result observation lost continuity')
        except Exception:
            self.invalidate()
            return None
        self.key, self.sequences, self.stamp = key, sequences, now
        self.next = now+self.interval
        self.latest = ResultProgress(states[0] if len(set(states)) == 1 else 'mixed-candidates', states)
        return self.latest
