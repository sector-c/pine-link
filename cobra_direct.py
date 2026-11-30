"""DA01 read-only admission check for independently launched Cobra cabinets.

Linux Unix sockets only for this first experimental gate. Never launches,
terminates, initializes or writes to a VM. A successful check is an observation,
not authorization for later writes.
"""
import argparse
import os
from pathlib import Path
import sys


class ReadOnlyPeer:
    """One pinned connection and observed process generation, not ownership."""
    def __init__(self, client, backend):
        self.client, self.backend = client, backend
        self.endpoint = client.endpoint
        if not Path(self.endpoint).is_absolute():
            raise ValueError('absolute local Unix socket required')
        self.key = backend.socket_key(self.endpoint)
        client.info()
        snapshot = client.connection_snapshot()
        if snapshot is None or snapshot[1] is None:
            raise RuntimeError('peer PID unavailable')
        self.epoch, pid = snapshot
        self.identity = backend.process_identity(pid)
        if self.identity is None:
            raise RuntimeError('peer process generation unavailable')
        client.pin_connection(self.epoch)
        self.check()

    def check(self):
        if (self.backend.socket_key(self.endpoint) != self.key or
                self.client.connection_snapshot() != (self.epoch, self.identity.pid) or
                not self.client.connection_is_pinned(self.epoch) or
                self.backend.process_identity(self.identity.pid) != self.identity):
            raise RuntimeError('direct attachment peer or connection changed')

    def _read(self, operation, *args):
        self.check()
        result = operation(*args)
        self.check()
        return result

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


def check_pair(endpoints, timeout, *, backend, client_factory, startup_factory):
    names = tuple(map(str, endpoints))
    if (len(names) != 2 or any(not Path(n).is_absolute() for n in names) or
            len({os.path.realpath(n) for n in names}) != 2):
        raise ValueError('two distinct absolute local Unix sockets required')
    if type(timeout) is not int or not 1 <= timeout <= 300:
        raise ValueError('startup timeout must be 1-300 seconds')
    if not (backend.capabilities.unix_discovery and backend.capabilities.peer_identity
            and backend.capabilities.process_identity):
        raise ValueError('verified local Unix peer evidence required')
    clients = []
    try:
        for name in names:
            clients.append(client_factory(name, backend=backend))
        peers = tuple(ReadOnlyPeer(client, backend) for client in clients)
        if peers[0].identity == peers[1].identity or peers[0].key == peers[1].key:
            raise ValueError('distinct emulator processes and sockets required')

        def health():
            for peer in peers:
                peer.check()

        def reject_write():
            raise RuntimeError('direct check cannot initialize a VM')

        startup = startup_factory(peers)
        result = startup.initialize(timeout, check_only=True, health=health,
                                    before_write=reject_write)
        health()
        if result.get('check_only') is not True or startup.attempted:
            raise RuntimeError('unexpected readiness result')
        return result
    finally:
        # Connections are exclusively ours; processes are not. No disposal.
        for client in reversed(clients):
            client.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('endpoints', nargs=2, help='absolute local Unix socket paths')
    parser.add_argument('--startup-timeout', type=int, default=130)
    args = parser.parse_args(argv)
    from platforms import get_backend
    from pine_go import Pine
    from research.cobra_continuous_session import Startup
    try:
        result = check_pair(args.endpoints, args.startup_timeout, backend=get_backend(),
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
