"""Offline PFWE runtime evidence gate, separate from all live relay paths.

A matching observation is not atomic or proof of callback execution. This
model deliberately has no publication or guest-write interface. The current
handoff candidate does not establish a nonzero allocation generation.
"""
from dataclasses import dataclass


class RuntimeFault(RuntimeError):
    pass


@dataclass(frozen=True)
class Sample:
    generation: int
    handoff: int
    ready: int
    heartbeat: int
    thread: int
    handler_matches: bool
    running: bool
    stopping: bool = False
    event_state: int = 0


class RuntimeGate:
    """Sticky fault gate for candidate observations; no real IO or authority.

    A future guest must establish the generation, and the caller must verify
    the exact adapter and transport independently. Readiness requires two
    observations with an advancing heartbeat. A mailbox transition records
    retirement only, not proof that the game's handler executed correctly.
    """
    def __init__(self, generation):
        if type(generation) is not int or not 0 < generation <= 0xffffffff:
            raise ValueError('nonzero allocation generation required')
        self.generation = generation
        self.thread = None
        self.heartbeat = None
        self.state = 'waiting'
        self.pending = None
        self.last_retired = 0

    def _fault(self, message):
        self.state = 'faulted'
        raise RuntimeFault(message)

    def observe(self, sample):
        if self.state == 'faulted':
            raise RuntimeFault('runtime evidence gate faulted')
        if not isinstance(sample, Sample):
            self._fault('invalid observation')
        numeric = (sample.generation, sample.handoff, sample.ready,
                   sample.heartbeat, sample.thread, sample.event_state)
        if (any(type(v) is not int or not 0 <= v <= 0xffffffff for v in numeric)
                or any(type(v) is not bool for v in
                       (sample.handler_matches, sample.running, sample.stopping))):
            self._fault('invalid observation fields')
        if sample.generation != self.generation:
            self._fault('allocation generation changed or absent')
        if sample.handoff not in (0, 1, 2) or sample.ready not in (0, 1, 2):
            self._fault('handoff or worker fault')
        if sample.event_state not in (0, 1):
            self._fault('unexpected callback mailbox state')
        if sample.stopping:
            self._fault('worker stopping')
        if self.thread is not None and (sample.thread != self.thread or
                sample.handoff != 1 or sample.ready != 1 or not sample.handler_matches):
            self._fault('resident ownership changed')
        if sample.ready != 1:
            if sample.event_state:
                self._fault('callback outstanding before worker readiness')
            return self.state
        if sample.handoff != 1 or not sample.handler_matches or not 0 < sample.thread < 256:
            self._fault('readiness without completed handoff')
        if self.heartbeat is not None and sample.heartbeat < self.heartbeat:
            self._fault('worker heartbeat regressed')
        advanced = self.heartbeat is not None and sample.heartbeat > self.heartbeat
        self.thread, self.heartbeat = sample.thread, sample.heartbeat
        if not sample.running:
            self.state = 'paused'
        elif advanced:
            self.state = 'observed-ready'
        else:
            self.state = 'waiting-heartbeat'
        if self.pending is not None:
            if sample.event_state == 0:
                self.last_retired = self.pending
                self.pending = None
        elif sample.event_state:
            self._fault('untracked callback in mailbox')
        return self.state

    def record_observed_publication(self, event_id, sample):
        """Record an externally observed occupied mailbox in the model only.

        No callback is sent. A publication that retires before being observed
        cannot be counted by this model. Never infer delivery from absence.
        """
        if self.state != 'observed-ready' or self.pending is not None:
            self._fault('callback observation not eligible')
        if type(event_id) is not int or not self.last_retired < event_id <= 0xffffffff:
            self._fault('stale callback identifier')
        if not isinstance(sample, Sample) or sample.event_state != 1:
            self._fault('occupied mailbox observation required')
        self.pending = event_id
        self.observe(sample)

    @property
    def publication_allowed(self):
        return False

    @property
    def native_delivery_proven(self):
        return False
