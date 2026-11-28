"""PH-06.01: read-only GT3 phase evidence, not a native admission gate.

One tracker per continuously observed cohort. Consume existing host status and
native watch snapshots; never mutate a guest, host, topology or lease.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class PhaseObservation:
    phase: str
    reason: str
    generation: int | None
    frame_history: bool
    stable_samples: int

    @property
    def membership_locked(self):
        # No automatic lobby or post-race boundary has yet been qualified.
        return True


def _uint(value):
    if type(value) is not int or value < 0:
        raise ValueError('expected nonnegative integer')
    return value


def _rows(status, watches):
    if status['stage'] != 'active':
        raise ValueError('host not active')
    generation = _uint(status['traffic']['topology_generation'])
    peers = tuple(status['traffic']['peers'])
    ready = tuple(status['native_workers_ready'])
    watches = tuple(watches)
    count = len(peers)
    if not 2 <= count <= 8 or len(ready) != count or len(watches) != count:
        raise ValueError('inconsistent cohort size')
    if any(type(v) is not bool for v in ready):
        raise ValueError('invalid worker readiness')
    if tuple(_uint(p['peer']) for p in peers) != tuple(range(count)):
        raise ValueError('invalid peer ordering')
    frames = tuple(_uint(p['pfis_requests']) for p in peers)
    control = tuple(_uint(p['pfim_requests']) for p in peers)
    failures = sum(_uint(p[k]) for p in peers for k in (
        'pfis_failure_replies', 'pfis_future_replies', 'pfis_cancelled_replies'))
    native = tuple(tuple(_uint(w[k]) for k in (
        'session_state', 'driver_pointer', 'sequence', 'node_count', 'node_mask'))
        for w in watches)
    return generation, frames, control, failures, ready, native


class PhaseTracker:
    """Describe telemetry conservatively. A quiet frame stream is not a lobby.

    Unknown samples clear continuity; frame history remains latched even when
    the native sequence resets. A new topology cannot clear that history.
    Caller must supply snapshots for the same cohort, in peer order, collected
    close together. Neither stability nor host counters prove an atomic state.
    """
    def __init__(self):
        self._previous = None
        self._history = False
        self._control_seen = False
        self._last = PhaseObservation('unknown', 'no observation', None, False, 0)

    def snapshot(self):
        return self._last

    def _result(self, phase, reason, generation):
        stable = (self._last.stable_samples + 1 if phase == self._last.phase
                  and generation == self._last.generation and phase != 'unknown' else
                  0 if phase == 'unknown' else 1)
        self._last = PhaseObservation(phase, reason, generation, self._history, stable)
        return self._last

    def observe(self, status, watches):
        try:
            generation, frames, control, failures, ready, native = _rows(status, watches)
        except (KeyError, TypeError, ValueError, IndexError):
            self._previous = None
            return self._result('unknown', 'invalid or incomplete telemetry', None)
        self._history |= any(frames) or any(row[2] for row in native)
        self._control_seen |= any(control) or any(ready)
        prior = self._previous
        count = len(frames)
        topology_ok = all(row[3:] == (count, (1 << count) - 1) for row in native)
        self._previous = (generation, frames, control, all(ready) and topology_ok)
        if prior is not None:
            old_generation, old_frames, old_control, _ = prior
            if generation < old_generation or (generation == old_generation and (
                    len(frames) != len(old_frames) or any(a < b for a, b in zip(frames, old_frames))
                    or any(a < b for a, b in zip(control, old_control)))):
                self._previous = None
                return self._result('unknown', 'counter or topology discontinuity', generation)
        if failures or any(not row[1] for row in native):
            self._previous = None
            return self._result('unknown', 'frame errors or uninitialized driver', generation)
        if self._history:
            if (prior is not None and prior[0] == generation and prior[3] and all(ready) and topology_ok
                    and all(a > b for a, b in zip(frames, prior[1]))
                    and all(row[2] > 0 for row in native)):
                return self._result('frame-exchange', 'all peers advancing frame requests', generation)
            return self._result('frame-history', 'race/selection/results boundary unresolved', generation)
        if (not self._control_seen
                and all(row[0] == 0 and row[2:] == (0, 0, 0) for row in native)):
            return self._result('pre-link-candidate', 'initialized, no observed link activity', generation)
        if all(ready) and topology_ok and all(control):
            return self._result('control-only', 'native control exchange; screen unknown', generation)
        self._previous = None
        return self._result('unknown', 'native topology or readiness not established', generation)


@dataclass(frozen=True)
class NativePhaseObservation:
    transport: PhaseObservation
    menu: object

    @property
    def membership_locked(self):
        return True


def observe_native(tracker, status, rows):
    """Combine supplied per-peer menu samples with the existing transport tracker.

    The menu label is diagnostic, even when transport evidence is unknown.
    No phase, including a post-race Arcade candidate, permits membership changes.
    """
    from .gt3_menu import classify_menus, MenuEvidence
    menu, watches = classify_menus(rows)
    try:
        count = len(status['traffic']['peers'])
        if count != len(watches) or status['stage'] != 'active':
            raise ValueError('cohort mismatch')
    except (KeyError, TypeError, ValueError):
        menu, watches = MenuEvidence('unknown', ()), ()
    return NativePhaseObservation(tracker.observe(status, watches), menu)
