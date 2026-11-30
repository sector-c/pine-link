"""Experimental read-only GT3 direct attachment; no VM ownership required.

A successful observation is not installation authorization. Linux Unix sockets
only. Never allocate, patch, pause, resume, launch or stop a guest here.
"""
import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path

from pine_sol import Pine
from platforms.linux import LinuxBackend
from research.gt3.observe_stock import EXPECTED_IDENTITY, SIGNATURES, WATCHES


class DirectRejected(RuntimeError):
    pass


@dataclass(frozen=True)
class Observation:
    endpoint: str
    pid: int
    vm_status: int
    state: str
    fields: dict
    installation_allowed: bool = False


class _Pinned:
    """Non-owning read-only facade over one observed transport generation."""

    def __init__(self, endpoint, backend, factory):
        self.endpoint = endpoint
        self.backend = backend
        self.key = backend.socket_key(endpoint)
        self.client = factory(endpoint, backend=backend)
        try:
            self.initial = self.client.info()
            if self.initial[0] != EXPECTED_IDENTITY or self.initial[1] not in (0, 1):
                raise DirectRejected('unsupported GT3 revision or VM status')
            evidence = self.client.connection_snapshot()
            if evidence is None or evidence[1] is None:
                raise DirectRejected('Unix peer PID unavailable')
            self.epoch, self.pid = evidence
            self.identity = backend.process_identity(self.pid)
            if self.identity is None:
                raise DirectRejected('peer process generation unavailable')
            self.client.pin_connection(self.epoch)
            self.verify()
        except BaseException:
            self.client.close()
            raise

    def verify(self):
        if (not self.client.connection_is_pinned(self.epoch)
                or self.client.connection_snapshot() != (self.epoch, self.pid)
                or self.backend.process_identity(self.pid) != self.identity
                or self.backend.socket_key(self.endpoint) != self.key):
            raise DirectRejected('pinned endpoint generation changed')

    def info(self):
        self.verify()
        result = self.client.info()
        self.verify()
        if result != self.initial:
            raise DirectRejected('game identity or VM status changed')
        return result

    def words(self, addresses):
        self.verify()
        addresses = tuple(addresses)
        values = tuple(self.client.words(addresses))
        self.verify()
        if len(values) != len(addresses) or any(
                type(v) is not int or not 0 <= v <= 0xffffffff for v in values):
            raise DirectRejected('invalid memory observation')
        return values

    def close(self):
        self.client.close()


def _observe(peer):
    peer.info()
    addresses, expected = zip(*SIGNATURES)
    if peer.words(addresses) != expected:
        raise DirectRejected('original GT3 executable anchors differ')
    names, watch_addresses = zip(*WATCHES)
    before = peer.words(watch_addresses)
    after = peer.words(watch_addresses)
    if peer.words(addresses) != expected:
        raise DirectRejected('original GT3 executable changed during observation')
    _, status = peer.info()
    if before != after:
        state = 'changing'
    elif after[0] == 0 and after[1] != 0 and after[2:] == (0, 0, 0):
        state = 'prelink-candidate'
    else:
        state = 'other-native-state'
    return Observation(peer.endpoint, peer.pid, status, state, dict(zip(names, after)))


def observe_discovered(client, endpoint, backend, *, epoch, process, socket_key):
    """Borrow a hub-owned IPC connection for one read-only observation.

    The hub owner thread retains the client. Pin/unpin only this observation;
    never close, launch, stop or adopt the emulator. Reject stale transport
    evidence before reading. This is not a writable session or pause lease.
    """
    if epoch is None or process is None or socket_key is None:
        raise DirectRejected('verified Unix peer generation required')
    if client.connection_snapshot() != (epoch, process.pid):
        raise DirectRejected('discovered transport changed')
    peer = _Pinned.__new__(_Pinned)
    peer.endpoint, peer.backend, peer.client = endpoint, backend, client
    peer.key, peer.epoch, peer.pid = socket_key, epoch, process.pid
    peer.identity = process
    client.pin_connection(epoch)
    try:
        peer.verify()
        peer.initial = client.info()
        peer.verify()
        if (peer.initial[0] != EXPECTED_IDENTITY or
                peer.initial[1] not in (0, 1)):
            raise DirectRejected('unsupported GT3 revision or VM status')
        return _observe(peer)
    finally:
        client.unpin_connection(epoch)


def check_endpoints(endpoints, *, backend=None, factory=Pine):
    """Observe 1..8 explicitly configured Unix endpoints; close only own clients.

    All observations remain read-only, including paused prelink candidates.
    Matching reads are not atomic snapshots or a proof of native quiescence.
    No reconnect is permitted once a transport is pinned.
    """
    backend = LinuxBackend() if backend is None else backend
    paths = tuple(Path(p) for p in endpoints)
    if not 1 <= len(paths) <= 8 or any(not p.is_absolute() for p in paths):
        raise DirectRejected('use 1..8 absolute local Unix socket paths')
    if any(p.is_symlink() for p in paths):
        raise DirectRejected('socket symlinks are not accepted')
    names = tuple(str(p.resolve()) for p in paths)
    if len(set(names)) != len(names):
        raise DirectRejected('duplicate endpoint')
    peers = []
    try:
        for name in names:
            peer = _Pinned(name, backend, factory)
            peers.append(peer)
            if any(p.pid == peer.pid or p.key == peer.key for p in peers[:-1]):
                raise DirectRejected('duplicate peer process or socket')
        observations = tuple(_observe(peer) for peer in peers)
        for peer in peers:
            peer.info()
        return observations
    finally:
        for peer in peers:
            peer.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('endpoints', nargs='+', help='absolute local Unix PINE socket paths')
    args = parser.parse_args(argv)
    try:
        rows = check_endpoints(args.endpoints)
    except (OSError, EOFError, RuntimeError, ValueError) as exc:
        print(json.dumps({'rejected': str(exc), 'installation_allowed': False}))
        return 2
    for row in rows:
        print(json.dumps(asdict(row), sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
