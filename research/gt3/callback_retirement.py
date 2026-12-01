"""Host-only callback expectation ledger for one native research lease.

No payloads, guest publication, cancellation writes or retry are performed.
An abandoned expectation may already have executed in the guest. The opaque
scope is process-local ownership, not a trusted emulator reset epoch.
"""
from dataclasses import dataclass
import math

from research.gt3.pfwe_ack_evidence import AckEvidence, AckRejected, AckSample


@dataclass(frozen=True)
class CallbackTicket:
    scope: object
    generation: int
    sequence: int


class CallbackLedger:
    def __init__(self, generation, *, max_pending=5.0):
        if (type(max_pending) not in (int, float) or
                not math.isfinite(max_pending) or max_pending <= 0):
            raise ValueError('positive finite callback deadline required')
        self._ack = AckEvidence(generation)
        self._scope = object()
        self._max_pending = max_pending
        self._deadline = None
        self._last_now = None
        self._pending = None
        self._receipt = None
        self._armed = False
        self.abandoned = 0
        self.closed = False

    @property
    def scope(self):
        return self._scope if self._armed and not self.closed else None

    @property
    def pending(self):
        return self._pending

    @property
    def receipt(self):
        return self._receipt

    def invalidate(self):
        if self.closed:
            return
        self.abandoned += int(self._pending is not None)
        self.closed = True
        self._armed = False
        self._pending = self._receipt = self._deadline = None
        self._ack = self._scope = None

    def check(self, now):
        if self.closed:
            raise AckRejected('callback scope retired')
        if (type(now) not in (int, float) or not math.isfinite(now) or now < 0 or
                (self._last_now is not None and now < self._last_now)):
            self.invalidate()
            raise AckRejected('invalid or regressing callback clock')
        self._last_now = now
        if self._deadline is not None and now >= self._deadline:
            self.invalidate()
            raise AckRejected('pending callback deadline exceeded; outcome unknown')

    def expect(self, scope, sequence, now):
        """Track an external expectation, never submit or resend a callback."""
        self.check(now)
        if self.scope is None or scope is not self.scope:
            raise ValueError('stale or inactive callback scope')
        try:
            self._ack.expect(sequence)
        except AckRejected:
            self.invalidate()
            raise
        self._receipt = None
        self._pending = CallbackTicket(scope, self._ack.generation, sequence)
        self._deadline = now + self._max_pending
        return self._pending

    def observe(self, sample, continuity, now):
        self.check(now)
        try:
            if continuity.phase == 'installed-prelink':
                if sample.returned_id or sample.returned_generation or sample.event_state:
                    raise AckRejected('residual callback state before worker startup')
                return
            if continuity.phase != 'active':
                raise AckRejected('callback observation outside active worker')
            if not sample.returned_id and not sample.event_state and sample.returned_generation:
                raise AckRejected('untracked idle acknowledgement generation')
            if self._ack.observe(AckSample(sample.generation, sample.returned_id,
                    sample.returned_generation, sample.fault, sample.event_state)):
                self._receipt = self._pending
                self._pending = self._deadline = None
            self._armed = self._armed or continuity.heartbeat_advanced
        except AckRejected:
            self.invalidate()
            raise
