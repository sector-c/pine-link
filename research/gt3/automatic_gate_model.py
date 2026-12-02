"""Offline reference model for GT3's proposed permanent CORE gate.

This models the admission and one-shot guest transaction, not MIPS execution.
No emulator access, patch bytes, memory addresses, or live installer backend.
A simulated visibility observation does not prove EE cache/JIT coherence.
"""
from dataclasses import dataclass
from enum import Enum


class GateRejected(RuntimeError):
    pass


class Phase(Enum):
    COLD = 'cold'
    STAGED = 'staged'
    ARMED = 'armed'
    INSTALLING = 'installing'
    INSTALLED = 'installed'
    FAILED = 'failed'


@dataclass(frozen=True)
class Admission:
    revision_verified: bool
    ownership_verified: bool
    reservation_verified: bool
    gate_verified: bool
    driver_idle: bool
    early_binding_original: bool
    payload_verified: bool

    def accepted(self):
        return all(v is True for v in vars(self).values())


class GateModel:
    """Single disposable guest, fixed boot epoch, symbolic thirteen-site plan.

    The model's host_attached latch represents a proposed ordering constraint,
    not an identified word or signal in the historical guest executable.
    """
    SITE_COUNT = 13

    def __init__(self, epoch):
        if type(epoch) is not int or epoch < 0:
            raise ValueError('invalid boot epoch')
        self.epoch = epoch
        self.phase = Phase.COLD
        self.inventory = ('original',) * self.SITE_COUNT
        self.host_attached = False
        self.stock_entry_seen = False
        self.applied = 0
        self.reason = None

    @property
    def status(self):
        # None means fault in the model; historical fault encoding is unknown.
        if self.phase is Phase.FAILED:
            return None
        return {Phase.INSTALLING: 1, Phase.INSTALLED: 2}.get(self.phase, 0)

    @property
    def can_publish_mailbox(self):
        return (self.phase is Phase.INSTALLED and self.host_attached
                and self.inventory == ('proposed',) * self.SITE_COUNT)

    def reject(self, reason):
        self.phase = Phase.FAILED
        self.reason = reason
        raise GateRejected(reason)

    def verify(self, epoch, facts, *, require_payload=True):
        if type(epoch) is not int or epoch != self.epoch:
            self.reject('boot epoch changed')
        if not isinstance(facts, Admission):
            self.reject('admission evidence missing or changed')
        required = {k: v for k, v in vars(facts).items()
                    if require_payload or k != 'payload_verified'}
        if not all(v is True for v in required.values()):
            self.reject('admission evidence missing or changed')

    def stage(self, epoch, facts):
        if self.phase is not Phase.COLD or self.stock_entry_seen:
            self.reject('requires fresh unentered guest')
        self.verify(epoch, facts)
        if self.inventory != ('original',) * self.SITE_COUNT:
            self.reject('original inventory changed')
        self.phase = Phase.STAGED

    def arm(self, epoch, facts):
        if self.phase is not Phase.STAGED or self.stock_entry_seen:
            self.reject('arm requires staged readback before stock entry')
        self.verify(epoch, facts)
        if self.inventory != ('original',) * self.SITE_COUNT:
            self.reject('original inventory changed')
        self.phase = Phase.ARMED

    def attach(self, epoch, facts):
        if self.phase is not Phase.ARMED or self.host_attached:
            self.reject('host must attach once before installation')
        self.verify(epoch, facts)
        if self.inventory != ('original',) * self.SITE_COUNT:
            self.reject('original inventory changed')
        self.host_attached = True

    def dispatch(self, epoch, facts):
        """Return a symbolic disposition; never invoke guest code."""
        if self.phase is Phase.FAILED:
            raise GateRejected('failed guest requires disposal')
        self.verify(epoch, facts, require_payload=self.phase not in (Phase.COLD, Phase.STAGED))
        if self.phase in (Phase.COLD, Phase.STAGED):
            if self.inventory != ('original',) * self.SITE_COUNT:
                self.reject('unsafe stock fallback')
            self.stock_entry_seen = True
            return 'stock-fallback'
        if self.phase is Phase.ARMED:
            if not self.host_attached:
                self.reject('entry before host attachment')
            if self.inventory != ('original',) * self.SITE_COUNT:
                self.reject('original inventory changed')
            self.phase = Phase.INSTALLING
            return 'begin-transaction'
        if self.phase is Phase.INSTALLING:
            self.reject('reentrant entry during partial transaction')
        if not self.can_publish_mailbox:
            self.reject('installed inventory lost')
        return 'already-installed'

    def observe_progress(self, applied, *, readback_ok):
        """Simulate observation of a transaction; no actual writes occur."""
        if self.phase is not Phase.INSTALLING:
            self.reject('transaction not active')
        if (type(applied) is not int or applied < self.applied
                or applied > self.SITE_COUNT or readback_ok is not True):
            self.reject('invalid or failed transaction observation')
        self.applied = applied
        self.inventory = (('proposed',) * applied
                          + ('original',) * (self.SITE_COUNT - applied))

    def finish(self, epoch, facts, *, visibility_verified):
        if self.phase is not Phase.INSTALLING:
            self.reject('transaction not active')
        self.verify(epoch, facts)
        if (self.applied != self.SITE_COUNT
                or self.inventory != ('proposed',) * self.SITE_COUNT
                or visibility_verified is not True):
            self.reject('incomplete inventory or unverified execution visibility')
        self.phase = Phase.INSTALLED

    def interrupt(self):
        self.reject('interrupted transaction; dispose owned guest')
