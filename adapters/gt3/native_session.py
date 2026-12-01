"""Explicit, read-only DA02 research session lifecycle adapter.

A trusted research sampler supplies independently audited Evidence through a
read-only pinned word-reader. No default sampler, callback delivery, installation,
worker stop or automatic rejoin is provided. Hub owns IPC release only.
"""
from research.gt3.native_session_lifecycle import (
    GT3, LifecycleLost, NativeSessionContinuity,
)
from research.gt3.callback_retirement import CallbackLedger
from research.gt3.pfwe_ack_evidence import AckRejected


class NativeLifecycleDriver:
    def __init__(self, guard, sampler, *, track_callbacks=False, max_pending=5.0):
        if type(guard) is not NativeSessionContinuity or not callable(sampler):
            raise ValueError('explicit lifecycle guard and trusted sampler required')
        # A supplied independent native sampler may pin the same guard.
        # Observational evidence never grants callback publication authority.
        if getattr(sampler, 'guard', guard) is not guard:
            raise ValueError('native collector guard identity mismatch')
        if type(track_callbacks) is not bool:
            raise ValueError('explicit boolean callback tracking required')
        self.guard, self.sampler = guard, sampler
        self._callbacks = (CallbackLedger(guard.generation, max_pending=max_pending)
                           if track_callbacks else None)
        self._peer = None
        self._latest = None
        self.closed = False

    def bind(self, client, endpoint, backend, token, socket_key):
        if (self.closed or self._peer is not None or self.guard.failed
                or self.guard.phase != 'new'):
            raise ValueError('fresh native lifecycle monitor required')
        process = token.process
        if (token.process_owned or process is None or token.connection_epoch is None
                or (process.pid, process.start_ticks, socket_key[1]) !=
                   (self.guard.pid, self.guard.starttime, self.guard.inode)):
            raise ValueError('native monitor does not match pinned node evidence')
        # The hub pins the connection before the first poll, and releases it
        # after close. The sampler receives only the existing read-only word method.
        from research.gt3.direct_attachment import _Pinned
        peer = _Pinned.__new__(_Pinned)
        peer.client, peer.endpoint, peer.backend = client, endpoint, backend
        peer.epoch, peer.pid, peer.identity = token.connection_epoch, process.pid, process
        peer.key, peer.initial = socket_key, (GT3, 0)
        self._peer = peer

    def _invalidate(self):
        self._latest = None
        self.guard.failed = True
        if self._callbacks is not None:
            self._callbacks.invalidate()

    def _check(self):
        now = self.guard.check_deadline()
        if self._callbacks is not None:
            self._callbacks.check(now)
        return now

    @property
    def latest(self):
        if self.closed or self._latest is None:
            return None
        try:
            self._check()
        except (LifecycleLost, AckRejected):
            self._invalidate()
        return self._latest

    @property
    def callback_generation(self):
        return self.guard.generation if self._callbacks is not None else None

    @property
    def callback_scope(self):
        if self.latest is None or self._callbacks is None:
            return None
        return self._callbacks.scope

    @property
    def pending_callback(self):
        if self.latest is None or self._callbacks is None:
            return None
        return self._callbacks.pending

    @property
    def callback_receipt(self):
        if self.latest is None or self._callbacks is None:
            return None
        return self._callbacks.receipt

    @property
    def abandoned_callbacks(self):
        # Diagnostic count only; abandoned does not imply guest non-delivery.
        return self._callbacks.abandoned if self._callbacks is not None else 0

    def expect_callback(self, scope, sequence):
        """Record externally expected ACK, without granting publication authority."""
        if self.callback_scope is None:
            raise ValueError('no current callback observation scope')
        try:
            return self._callbacks.expect(scope, sequence, self._check())
        except (LifecycleLost, AckRejected):
            self._invalidate()
            raise

    def poll(self, clients):
        try:
            if (self.closed or self._peer is None or len(clients) != 1
                    or clients[0] is not self._peer.client):
                raise LifecycleLost('native monitor lease missing or changed')
            started = self._check()
            self._peer.info()
            sample = self.sampler(self._peer.words)
            self._peer.info()
            finished = self._check()
            if not 0 <= finished - started < self.guard.max_gap:
                raise LifecycleLost('native sample exceeded observation budget')
            row = self.guard.observe(sample)
            if self._callbacks is not None:
                self._callbacks.observe(sample, row, self.guard.last_observation)
            self._latest = row
            return True
        except Exception:
            self._invalidate()
            raise

    def close(self, clients):
        # No guest cleanup: this lease has never installed or published data.
        # Do not touch the native worker or close/kill the emulator. Hub releases
        # its own pinned IPC connection and requires a fresh discovery token.
        self.closed = True
        self._invalidate()
        self._peer = None
        self.sampler = None
