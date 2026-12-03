"""DA05: read-only native Windows admission over explicit localhost TCP ports.

A successful result is observation, not write authorization. No ownership,
launch, termination, profile edits or automatic writable routing.
"""
import passive_timing
import math
import time
from contextlib import ExitStack, contextmanager

from adapters.cobra.direct import AcquisitionPending, ReadOnlyPeer
from platforms.windows import WindowsBackend
from virtual_nodes import endpoint_key


class WindowsReadOnlyPeer(ReadOnlyPeer):
    """Reuse read-only operations, but require a pinned TCP epoch and watch."""
    def __init__(self, client, backend):
        self.client, self.backend = client, backend
        self.endpoint = client.endpoint
        self.key = endpoint_key(self.endpoint)
        if self.key[0] != 'tcp':
            raise ValueError('explicit numeric localhost PINE port required')
        self.watch = None
        self.checks = 0
        self.check_seconds = 0.0
        self.max_check_seconds = 0.0
        try:
            identity, status = client.info()
        except (ConnectionRefusedError, ConnectionResetError, BrokenPipeError,
                TimeoutError, EOFError) as exc:
            raise AcquisitionPending(str(exc)) from exc
        except RuntimeError as exc:
            if str(exc) != 'PINE rejected command':
                raise
            raise AcquisitionPending('game metadata not yet available') from exc
        if len(identity) != 3 or not identity[0] or status not in (0, 1):
            raise AcquisitionPending('waiting for loaded game metadata')
        snapshot = client.connection_process_snapshot()
        if snapshot is None or snapshot[1] is None:
            raise AcquisitionPending('waiting for corroborated TCP peer generation')
        self.epoch, self.identity, owned = snapshot
        if owned is not False:
            raise RuntimeError('non-owning Windows peer required')

    def pin(self):
        if self.client.connection_process_snapshot() != (self.epoch, self.identity, False):
            raise RuntimeError('Windows TCP peer changed before pin')
        self.watch = self.backend.watch_process(self.identity.pid, expected=self.identity)
        if self.watch is None:
            raise RuntimeError('Windows process watch unavailable')
        self.client.pin_connection(self.epoch)
        self.check()

    def watch_existing_pin(self):
        """Adopt a hub-pinned connection without replacing its transport epoch."""
        if (self.watch is not None or not self.client.connection_is_pinned(self.epoch) or
                self.client.connection_process_snapshot() != (self.epoch, self.identity, False)):
            raise RuntimeError('Windows direct lease is not current')
        self.watch = self.backend.watch_process(self.identity.pid, expected=self.identity)
        if self.watch is None:
            raise RuntimeError('Windows process watch unavailable')
        self.check()

    def check(self):
        started_ns = passive_timing.now()
        start = time.perf_counter()
        try:
            if (self.watch is None or self.watch.current() != self.identity or
                    not self.client.connection_is_pinned(self.epoch) or
                    self.client.connection_process_snapshot() != (self.epoch, self.identity, False) or
                    self.watch.current() != self.identity):
                raise RuntimeError('Windows TCP peer or process generation changed')
        finally:
            elapsed = time.perf_counter() - start
            self.checks += 1
            self.check_seconds += elapsed
            self.max_check_seconds = max(self.max_check_seconds, elapsed)
            if passive_timing.ENABLED:
                passive_timing.record('peer_check', endpoint=self.endpoint,
                                      duration_ns=passive_timing.now()-started_ns)

    def close_watch(self):
        if self.watch is not None:
            self.watch.close()
            self.watch = None

    def timing(self):
        return {'endpoint': self.endpoint, 'checks': self.checks,
                'mean_ms': 1000 * self.check_seconds / max(1, self.checks),
                'max_ms': 1000 * self.max_check_seconds}


@contextmanager
def pinned_windows_pair(endpoints, timeout, *, backend, client_factory,
                        peer_factory=WindowsReadOnlyPeer, cancel=lambda: None,
                        clock=time.monotonic, sleep=time.sleep):
    """Bounded read-only check; retry only before either connection is pinned."""
    names = tuple(map(str, endpoints))
    if (len(names) != 2 or any(not n.isdecimal() for n in names) or
            len({endpoint_key(n) for n in names}) != 2):
        raise ValueError('two distinct numeric localhost PINE ports required')
    if type(timeout) is not int or not 1 <= timeout <= 300:
        raise ValueError('startup timeout must be 1-300 seconds')
    if (type(backend) is not WindowsBackend or not backend.observation_only or
            not backend.full_process_evidence or not backend.capabilities.process_identity):
        raise ValueError('native read-only Windows backend required')
    names = tuple(str(int(n)) for n in names)
    deadline = clock() + timeout
    reason = 'not yet available'
    while clock() < deadline:
        cancel()
        with ExitStack() as resources:
            try:
                clients = []
                for name in names:
                    client = client_factory(name, backend=backend)
                    resources.callback(client.close)
                    clients.append(client)
                peers = tuple(peer_factory(client, backend) for client in clients)
            except AcquisitionPending as exc:
                reason = str(exc)
            else:
                if peers[0].identity == peers[1].identity:
                    raise ValueError('distinct Windows emulator processes required')
                if clock() >= deadline:
                    break
                cancel()
                for peer in peers:
                    resources.callback(peer.close_watch)
                    peer.pin()

                def health():
                    cancel()
                    if clock() >= deadline:
                        raise RuntimeError('Windows attachment readiness timeout; no initialization attempted')
                    for peer in peers:
                        peer.check()

                yield peers, health, lambda: max(1, math.ceil(deadline - clock()))
                return
        sleep(min(.1, max(0, deadline - clock())))
    raise RuntimeError(f'Windows attachment acquisition timeout; no initialization attempted ({reason})')


def check_windows_pair(endpoints, timeout, *, backend, client_factory, startup_factory,
                       clock=time.monotonic, sleep=time.sleep):
    with pinned_windows_pair(endpoints, timeout, backend=backend,
                             client_factory=client_factory, clock=clock, sleep=sleep) as (peers, health, remaining):
        def reject_write():
            raise RuntimeError('Windows direct check cannot initialize a VM')

        startup = startup_factory(peers)
        health()
        result = startup.initialize(remaining(), check_only=True, health=health,
                                    before_write=reject_write)
        health()
        if result.get('check_only') is not True or startup.attempted:
            raise RuntimeError('unexpected Windows readiness result')
        return dict(result, peer_check_timing=[p.timing() for p in peers])
