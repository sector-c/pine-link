"""DA01 read-only admission check for independently launched Cobra cabinets.

Linux Unix sockets or native Windows numeric loopback ports. Never launches,
terminates, initializes or writes to a VM. A successful check is an observation,
not authorization for later writes.
"""
import passive_timing as timing
import argparse
import os
from pathlib import Path
import sys
import time
import math
from contextlib import contextmanager


class AcquisitionPending(RuntimeError):
    """Transient pre-pin availability problem; retry with fresh connections."""


class ReadOnlyPeer:
    """One pinned connection and observed process generation, not ownership."""
    def __init__(self, client, backend, *, pin=True):
        self.client, self.backend = client, backend
        self.endpoint = client.endpoint
        if not Path(self.endpoint).is_absolute():
            raise ValueError('absolute local Unix socket required')
        try:
            self.key = backend.socket_key(self.endpoint)
            info = client.info()
        except (FileNotFoundError, ConnectionRefusedError, ConnectionResetError,
                BrokenPipeError, TimeoutError, EOFError) as exc:
            raise AcquisitionPending(str(exc)) from exc
        except RuntimeError as exc:
            if str(exc) != 'PINE rejected command':
                raise
            raise AcquisitionPending('game metadata not yet available') from exc
        identity, status = info
        if len(identity) != 3 or not identity[0] or status not in (0, 1):
            raise AcquisitionPending('waiting for loaded game metadata')
        snapshot = client.connection_snapshot()
        if snapshot is None or snapshot[1] is None:
            raise RuntimeError('peer PID unavailable')
        self.epoch, pid = snapshot
        self.identity = backend.process_identity(pid)
        if self.identity is None:
            raise RuntimeError('peer process generation unavailable')
        if pin:
            self.pin()

    def pin(self):
        # From the first pin attempt onward, any failure is terminal.
        if (self.backend.socket_key(self.endpoint) != self.key or
                self.client.connection_snapshot() != (self.epoch, self.identity.pid) or
                self.backend.process_identity(self.identity.pid) != self.identity):
            raise RuntimeError('direct attachment peer changed before pin')
        self.client.pin_connection(self.epoch)
        self.check()

    def check(self):
        started_ns = timing.now()
        try:
            if (self.backend.socket_key(self.endpoint) != self.key or
                    self.client.connection_snapshot() != (self.epoch, self.identity.pid) or
                    not self.client.connection_is_pinned(self.epoch) or
                    self.backend.process_identity(self.identity.pid) != self.identity):
                raise RuntimeError('direct attachment peer or connection changed')
        finally:
            if timing.ENABLED:
                timing.record('peer_check', endpoint=self.endpoint, start_ns=started_ns,
                              duration_ns=timing.now()-started_ns)

    def _read(self, operation, *args):
        started_ns = timing.now()
        success = False
        try:
            self.check()
            result = operation(*args)
            self.check()
            success = True
            return result
        finally:
            if timing.ENABLED:
                timing.record('peer_operation', endpoint=self.endpoint,
                              operation='read', start_ns=started_ns,
                              duration_ns=timing.now()-started_ns, success=success)

    def info(self):
        return self._read(self.client.info)

    def read(self, address):
        return self._read(self.client.read, address)

    def block(self, address, size):
        return self._read(self.client.block, address, size)

    def call(self, command):
        # Startup's batched observations consist exclusively of read32 records.
        # Reject anything else before it reaches the underlying connection.
        if (not isinstance(command, bytes) or not command or len(command) % 5 or
                any(command[i] != 2 for i in range(0, len(command), 5))):
            raise RuntimeError('direct check permits only read operations')
        return self._read(self.client.call, command)


@contextmanager
def pinned_pair(endpoints, timeout, *, backend, client_factory,
                peer_factory=ReadOnlyPeer, cancel=lambda: None,
                clock=time.monotonic, sleep=time.sleep):
    names = tuple(map(str, endpoints))
    if (len(names) != 2 or any(not Path(n).is_absolute() for n in names) or
            len({os.path.realpath(n) for n in names}) != 2):
        raise ValueError('two distinct absolute local Unix sockets required')
    if type(timeout) is not int or not 1 <= timeout <= 300:
        raise ValueError('startup timeout must be 1-300 seconds')
    if not (backend.capabilities.unix_discovery and backend.capabilities.peer_identity
            and backend.capabilities.process_identity):
        raise ValueError('verified local Unix peer evidence required')
    deadline = clock() + timeout
    clients = []
    reason = 'not yet available'
    try:
        while clock() < deadline:
            cancel()
            try:
                for name in names:
                    clients.append(client_factory(name, backend=backend))
                peers = tuple(peer_factory(client, backend, pin=False) for client in clients)
            except AcquisitionPending as exc:
                reason = str(exc)
                for client in reversed(clients):
                    client.close()
                clients.clear()
                sleep(min(.1, max(0, deadline - clock())))
                continue
            if peers[0].identity == peers[1].identity or peers[0].key == peers[1].key:
                raise ValueError('distinct emulator processes and sockets required')
            break
        else:
            raise RuntimeError(f'attachment acquisition timeout; no initialization attempted ({reason})')
        if clock() >= deadline:
            raise RuntimeError('attachment acquisition timeout; no initialization attempted')
        cancel()
        for peer in peers:
            peer.pin()

        def health():
            cancel()
            if clock() >= deadline:
                raise RuntimeError('attachment readiness timeout; no initialization attempted')
            for peer in peers:
                peer.check()

        yield peers, health, lambda: max(1, math.ceil(deadline - clock()))
    finally:
        # Connections are exclusively ours; processes are not. No disposal.
        for client in reversed(clients):
            client.close()


def check_pair(endpoints, timeout, *, backend, client_factory, startup_factory,
               clock=time.monotonic, sleep=time.sleep):
    with pinned_pair(endpoints, timeout, backend=backend,
                     client_factory=client_factory, clock=clock, sleep=sleep) as (peers, health, remaining):
        def reject_write():
            raise RuntimeError('direct check cannot initialize a VM')

        startup = startup_factory(peers)
        health()
        result = startup.initialize(remaining(), check_only=True, health=health,
                                    before_write=reject_write)
        health()
        if result.get('check_only') is not True or startup.attempted:
            raise RuntimeError('unexpected readiness result')
        return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('endpoints', nargs=2, help='absolute local Unix socket paths or Windows numeric localhost PINE ports')
    parser.add_argument('--startup-timeout', type=int, default=130)
    args = parser.parse_args(argv)
    from platforms import get_backend
    from pine_sol import Pine
    from research.cobra_continuous_session import Startup
    try:
        backend = get_backend()
        if sys.platform == 'win32':
            from adapters.cobra.windows_direct import check_windows_pair
            from arcade_profiles import EX
            result = check_windows_pair(args.endpoints, args.startup_timeout, backend=backend,
                                        client_factory=Pine, startup_factory=lambda peers: Startup(peers, profile=EX))
            for row in result['peer_check_timing']:
                print('Windows peer checks:', row, flush=True)
        else:
            result = check_pair(args.endpoints, args.startup_timeout, backend=backend,
                                client_factory=Pine, startup_factory=Startup)
        print('Cobra:', result['revision'], flush=True)
        print('Native PCB1 / PCB2:', *result['cabinet_endpoints'], flush=True)
        print('Cold readiness observed; no relay started, no VM writes. '
              'Emulators remain user-owned.', flush=True)
        return 0
    except KeyboardInterrupt:
        return 130
    except (OSError, EOFError, RuntimeError, ValueError) as exc:
        print('Cobra direct check rejected:', exc, file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
