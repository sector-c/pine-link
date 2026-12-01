"""Explicit, read-only DA02 research session lifecycle adapter.

A trusted research sampler supplies independently audited Evidence through a
read-only pinned word-reader. No default sampler, callback delivery, installation,
worker stop or automatic rejoin is provided. Hub owns IPC release only.
"""
from research.gt3.native_session_lifecycle import (
    GT3, LifecycleLost, NativeSessionContinuity,
)


class NativeLifecycleDriver:
    def __init__(self, guard, sampler):
        if type(guard) is not NativeSessionContinuity or not callable(sampler):
            raise ValueError('explicit lifecycle guard and trusted sampler required')
        from research.gt3.native_lifecycle_evidence import NativeEvidenceCollector
        if isinstance(sampler, NativeEvidenceCollector) and sampler.guard is not guard:
            raise ValueError('native collector must use the same pinned guard')
        self.guard, self.sampler = guard, sampler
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

    @property
    def latest(self):
        if self.closed or self._latest is None:
            return None
        try:
            self.guard.check_deadline()
        except LifecycleLost:
            self._latest = None
        return self._latest

    def poll(self, clients):
        try:
            if (self.closed or self._peer is None or len(clients) != 1
                    or clients[0] is not self._peer.client):
                raise LifecycleLost('native monitor lease missing or changed')
            started = self.guard.check_deadline()
            self._peer.info()
            sample = self.sampler(self._peer.words)
            self._peer.info()
            finished = self.guard.check_deadline()
            if not 0 <= finished - started < self.guard.max_gap:
                raise LifecycleLost('native sample exceeded observation budget')
            self._latest = self.guard.observe(sample)
            return True
        except Exception:
            self._latest = None
            self.guard.failed = True
            raise

    def close(self, clients):
        # No guest cleanup: this lease has never installed or published data.
        # Do not touch the native worker or close/kill the emulator. Hub releases
        # its own pinned IPC connection and requires a fresh discovery token.
        self.closed = True
        self._latest = None
        self.guard.failed = True
        self._peer = None
        self.sampler = None
