"""Shared staging sequence for the existing disposable GT3 installers.

This is a one-shot operation journal, not a VM pause lease, cache barrier,
or atomic PINE transaction. It neither owns processes nor decides recovery.
The managed callers still supply disposable containment. Never use a failed
journal or a memory readback to infer that a running guest is safe to undo.
"""
from dataclasses import dataclass
from enum import Enum

from research.gt3.adapter_preparation import InstallRejected


class Stage(str, Enum):
    NEW = 'new'
    PREFLIGHT = 'preflight'
    RESERVATION = 'reservation'
    CODE = 'code'
    MAILBOX = 'mailbox'
    HOOKS = 'hooks'
    VERIFY = 'verify'
    VERIFIED = 'verified'
    FAULTED = 'faulted'


@dataclass(frozen=True)
class Status:
    stage: Stage
    failed_stage: Stage | None
    writes_possible: bool


class StagingTransaction:
    """Execute the existing stage operations with a caller-provided guard.

    No process handles or cleanup callbacks are accepted. An attempted write
    may have partially succeeded even if the transport reports an error.
    A guard failure after an attempted write is therefore also uncertain.
    Only the managed research callers may currently invoke this sequence.
    """
    def __init__(self, plan):
        self.plan = plan
        self._stage = Stage.NEW
        self._failed_stage = None
        self._writes_possible = False

    @property
    def status(self):
        return Status(self._stage, self._failed_stage, self._writes_possible)

    def run(self, *, disposable_confirmed=False, guard, original, reserve, write_block):
        if disposable_confirmed is not True:
            raise InstallRejected('staging still requires disposable containment')
        if self._stage != Stage.NEW:
            raise InstallRejected('staging transaction is single use')
        x = self.plan
        p = x.pine
        try:
            self._stage = Stage.PREFLIGHT
            guard()
            original(p, x.hooks)
            self._stage = Stage.RESERVATION
            guard()
            self._writes_possible = True
            reserve(p, x.allocation, disposable_confirmed=True)
            for stage, address, data in (
                (Stage.CODE, x.allocation.base, x.code),
                (Stage.MAILBOX, x.allocation.base + 0x1000, bytes(0x7000)),
            ):
                self._stage = stage
                # Check the enclosing ownership/transport/pause guard between
                # chunks as well as inside the existing readback writer.
                for off in range(0, len(data), 512):
                    guard()
                    write_block(p, address + off, data[off:off + 512])
            self._stage = Stage.HOOKS
            guard()
            original(p, x.hooks)
            guard()
            p.write_words(tuple((a, new) for a, _, new in x.hooks))
            self._stage = Stage.VERIFY
            guard()
            addresses = tuple(a for a, _, _ in x.hooks)
            expected = tuple(new for _, _, new in x.hooks)
            if p.words(addresses) != expected or p.words(addresses) != expected:
                raise InstallRejected('fourteen-site readback failed')
            guard()
            self._stage = Stage.VERIFIED
            return self.status
        except BaseException:
            self._failed_stage = self._stage
            self._stage = Stage.FAULTED
            raise
