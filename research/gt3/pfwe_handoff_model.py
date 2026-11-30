"""Offline reference model of GT3's PFWE ownership handoff.

Models a native scheduler/dispatch exclusion boundary, not PINE polling.
Each transition is indivisible in this model ONLY. No VM, memory, IPC,
thread-control or real publication interface exists here. A future guest
implementation must prove that its critical section realizes these semantics.
"""
from dataclasses import dataclass, replace
from enum import Enum


class Rejected(ValueError):
    """Transition is not currently allowed; model state is unchanged."""


class Phase(str, Enum):
    ORIGINAL = 'original'
    RESIDENT = 'resident'
    DRAINING = 'draining'
    DORMANT = 'dormant'
    FAULTED = 'faulted'


@dataclass(frozen=True)
class Handoff:
    # Model generation, not an observed stock-PCXS2 reset identifier.
    generation: int
    phase: Phase = Phase.ORIGINAL
    suppressed: bool = False
    queue_active: bool = False
    pending: tuple = ()
    current: tuple | None = None  # (native event ID, dispatch route)
    worker_ready: bool = False
    published: int | None = None
    last_publication: int = 0
    original_deliveries: tuple = ()
    suppressed_deliveries: tuple = ()
    resident_deliveries: tuple = ()

    def __post_init__(self):
        if type(self.generation) is not int or self.generation <= 0:
            raise Rejected('positive model generation required')

    def native_arrival(self, event):
        # Native ingress can still occur after the transfer. Its registered
        # handler, not the host, decides which path will receive that work.
        return replace(self, pending=self.pending + (event,))

    def native_poll(self):
        """SIF queue pop: active remains set until a later empty poll."""
        if self.current is not None:
            raise Rejected('native dispatch has not completed')
        if not self.pending:
            return replace(self, queue_active=False)
        route = 'suppressed' if self.suppressed else 'original'
        return replace(self, queue_active=True, pending=self.pending[1:],
                       current=(self.pending[0], route))

    def native_finish(self):
        if self.current is None or not self.queue_active:
            raise Rejected('no active native dispatch')
        event, route = self.current
        if route == 'original':
            return replace(self, current=None,
                           original_deliveries=self.original_deliveries + (event,))
        return replace(self, current=None,
                       suppressed_deliveries=self.suppressed_deliveries + (event,))

    def guest_transfer(self):
        """MODEL critical section: verify idle queue and change owner together.

        This is deliberately not callable on real observations. The native
        queue pop/dispatch and the transfer must be serialized in the guest.
        Busy work is deferred rather than abandoned. Physical requests that
        arrive after transfer complete via the suppression route, not via
        the game handler. This does not claim physical/virtual equivalence.
        """
        if self.phase is not Phase.ORIGINAL or self.suppressed:
            raise Rejected('handoff is single use')
        if self.queue_active or self.pending or self.current is not None:
            raise Rejected('native queue has not drained')
        return replace(self, phase=Phase.RESIDENT, suppressed=True)

    def _generation(self, generation):
        if type(generation) is not int or generation != self.generation:
            raise Rejected('stale handoff generation')

    def worker_started(self, generation):
        self._generation(generation)
        if self.phase is not Phase.RESIDENT or not self.suppressed or self.worker_ready:
            raise Rejected('no new resident worker admission')
        return replace(self, worker_ready=True)

    def publish(self, generation, event):
        self._generation(generation)
        if (self.phase is not Phase.RESIDENT or not self.suppressed
                or not self.worker_ready or self.published is not None):
            raise Rejected('resident publication gate closed')
        if type(event) is not int or event <= self.last_publication:
            raise Rejected('stale or invalid publication ID')
        return replace(self, published=event, last_publication=event)

    def worker_consume(self, generation):
        self._generation(generation)
        if (self.phase not in (Phase.RESIDENT, Phase.DRAINING)
                or not self.suppressed or not self.worker_ready or self.published is None):
            raise Rejected('no owned resident event to consume')
        return replace(self, published=None,
                       resident_deliveries=self.resident_deliveries + (self.published,))

    def stop(self, generation):
        self._generation(generation)
        if self.phase is not Phase.RESIDENT:
            raise Rejected('no resident admission to close')
        return replace(self, phase=Phase.DRAINING)

    def worker_exited(self, generation):
        """Model exit acknowledgement, not a real kernel thread-status proof."""
        self._generation(generation)
        if self.phase is not Phase.DRAINING or self.published is not None:
            raise Rejected('resident work has not drained')
        # Do not silently restore native ownership or free resident storage.
        return replace(self, phase=Phase.DORMANT, worker_ready=False)

    def fault(self):
        # No replay, discard, restoration or forced VM exit is implied.
        return replace(self, phase=Phase.FAULTED)

    def invariants(self):
        """Assertions for the offline scheduler model and bounded exploration."""
        if self.phase in (Phase.RESIDENT, Phase.DRAINING, Phase.DORMANT):
            assert self.suppressed
        if self.current is not None:
            assert self.queue_active
            assert self.current[1] == ('suppressed' if self.suppressed else 'original')
        if self.worker_ready or self.published is not None or self.resident_deliveries:
            assert self.suppressed
        if self.phase is Phase.DORMANT:
            assert not self.worker_ready and self.published is None
        assert tuple(sorted(set(self.resident_deliveries))) == self.resident_deliveries
        if self.resident_deliveries:
            assert self.resident_deliveries[-1] <= self.last_publication
        if self.published is not None:
            assert self.published == self.last_publication
            assert self.published not in self.resident_deliveries
