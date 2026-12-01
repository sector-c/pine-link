"""Read-only native SIF lifecycle audit for GT3 USA 1.10.

The field interpretation follows the 1.00 reference decompilation and is
corroborated by 1.10 original-code anchors and live observations. This is
not a synchronization mechanism, a write plan, or an installation permit.
"""
from dataclasses import asdict, dataclass
import argparse
import json
from pathlib import Path
import struct

from pine_sol import Pine
from platforms.linux import LinuxBackend
from research.gt3.direct_attachment import _Pinned, _observe, DirectRejected

_CONTEXT = 0x004ab140
_QUEUE = _CONTEXT + 0x0c
_SERVER = _CONTEXT + 0x24
_ORIGINAL_PFWE = 0x0026e5c0
_PFWE = 0x45574650
# Fixed fields only. No guest-controlled pointer is dereferenced.
_FIELDS = {
    'magic0': 0x000, 'recv_buffer': 0x004, 'send_buffer': 0x008,
    'queue_thread': 0x00c, 'queue_active': 0x010,
    'queue_registered': 0x014, 'queue_pending': 0x018,
    'server_id': 0x024, 'server_handler': 0x028,
    'server_buffer': 0x02c, 'server_queue': 0x064,
    'control_packet': 0x068, 'control_semaphore': 0x070,
    'control_server': 0x08c, 'frame_packet': 0x090,
    'frame_semaphore': 0x098, 'frame_server': 0x0b4,
    'wait_thread': 0x114, 'mutex': 0x11c, 'magic1': 0x120,
}


@dataclass(frozen=True)
class BoundaryReport:
    endpoint: str
    pid: int
    vm_status: int
    native_state: str
    sif_state: str
    original_pfwe_registered: bool
    native_clients_bound: bool
    rpc_activity_observed: bool
    sample_consistent: bool
    fields: dict
    execution_boundary_proven: bool = False
    installation_allowed: bool = False


def observe_boundary(peer):
    before = _observe(peer)
    addresses = tuple(_CONTEXT + offset for offset in _FIELDS.values())
    first = peer.words(addresses)
    last = peer.words(addresses)
    after = _observe(peer)
    consistent = before == after and first == last
    f = dict(zip(_FIELDS, last))
    initialized = (f['magic0'] == 0xac1dcafe and f['magic1'] == 0xdeadbeaf
                   and f['recv_buffer'] == 0x004aaf40
                   and f['send_buffer'] == 0x004aaf00)
    registered = (initialized and f['server_id'] == _PFWE
                  and f['server_handler'] == _ORIGINAL_PFWE
                  and f['server_buffer'] == f['recv_buffer']
                  and f['server_queue'] == _QUEUE
                  and f['queue_registered'] == _SERVER)
    bound = bool(initialized and f['control_server'] and f['frame_server'])
    activity = bool(f['queue_active'] or f['queue_pending'] or
                    f['control_packet'] or f['frame_packet'])
    if not consistent:
        state = 'changing'
    elif not initialized:
        state = 'uninitialized-or-unrecognized'
    elif registered and bound:
        state = 'native-sif-registered-and-bound'
    elif registered:
        state = 'native-pfwe-registered'
    else:
        state = 'registration-unverified'
    return BoundaryReport(peer.endpoint, peer.pid, after.vm_status, after.state,
                          state, registered and consistent, bound and consistent,
                          activity, consistent, f)


def check_endpoint(endpoint, *, backend=None, factory=Pine):
    path = Path(endpoint)
    if not path.is_absolute() or path.is_symlink():
        raise DirectRejected('absolute local Unix socket required')
    backend = LinuxBackend() if backend is None else backend
    peer = _Pinned(str(path.resolve()), backend, factory)
    try:
        return observe_boundary(peer)
    finally:
        peer.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('endpoint', help='absolute local Unix PINE socket path')
    args = parser.parse_args(argv)
    try:
        result = check_endpoint(args.endpoint)
    except (OSError, EOFError, RuntimeError, ValueError, struct.error) as exc:
        print(json.dumps({'rejected': str(exc), 'installation_allowed': False}))
        return 2
    print(json.dumps(asdict(result), sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
