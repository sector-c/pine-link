"""Offline evidence contract for the opt-in STATUS acknowledgement ABI.

The generation is a fresh build/session label, not an authenticated reset
counter. Samples do not establish exclusive execution or authorize writes.
An acknowledgement means the guest reported handler return; check native
side effects independently. No live relay imports this module.
"""
from dataclasses import dataclass


class AckRejected(RuntimeError):
    pass


@dataclass(frozen=True)
class AckSample:
    generation: int
    returned_id: int
    returned_generation: int
    fault: int
    event_state: int


class AckEvidence:
    def __init__(self, generation):
        if type(generation) is not int or not 0 < generation <= 0xffffffff:
            raise ValueError('nonzero u32 generation required')
        self.generation = generation
        self.retired = 0
        self.pending = None
        self.faulted = False

    def _reject(self, reason):
        self.faulted = True
        raise AckRejected(reason)

    def expect(self, sequence):
        """Record an expected external event, not a publication operation."""
        if self.faulted:
            raise AckRejected('acknowledgement evidence faulted')
        if (self.pending is not None or type(sequence) is not int or
                sequence != self.retired + 1 or sequence > 0xffffffff):
            self._reject('unexpected or exhausted event sequence')
        self.pending = sequence

    def observe(self, sample):
        if self.faulted:
            raise AckRejected('acknowledgement evidence faulted')
        if (not isinstance(sample, AckSample) or any(type(v) is not int or
                not 0 <= v <= 0xffffffff for v in vars(sample).values())):
            self._reject('invalid acknowledgement sample')
        if sample.generation != self.generation or sample.fault or sample.event_state not in (0, 1):
            self._reject('generation lost or guest fault observed')
        if sample.returned_id < self.retired:
            self._reject('acknowledgement regressed')
        # The guest publishes returned_generation before returned_id and clears
        # event_state last. A partially observed publication is not completion.
        if sample.returned_generation not in (0, self.generation):
            self._reject('foreign acknowledgement generation')
        if sample.returned_id and sample.returned_generation != self.generation:
            self._reject('acknowledgement identity missing')
        if self.pending is None:
            if sample.returned_id != self.retired or sample.event_state:
                self._reject('untracked callback evidence')
            return False
        if sample.returned_id not in (self.retired, self.pending):
            self._reject('unexpected acknowledgement sequence')
        if sample.returned_id == self.pending and sample.event_state == 0:
            self.retired, self.pending = self.pending, None
            return True
        return False
