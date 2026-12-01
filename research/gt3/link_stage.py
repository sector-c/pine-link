"""Read-only original GT3 USA 1.10 link-lifecycle observation.

The original game exposes link globals and registered SIF structures in EE
memory. They are evidence of progress, NOT a unique scene/menu state, safe
install point, reset epoch, or multiplayer activation authority. The IOP IRX
may be original or replaced; EE field values do not identify its provenance.

Only use a continuously pinned, non-owning PINE connection. No memory writes.
"""
from dataclasses import dataclass
import argparse
import json
import time
from pathlib import Path

from research.gt3.direct_attachment import _Pinned, DirectRejected
from research.gt3.native_boundary import _CONTEXT, _FIELDS, _PFWE, _ORIGINAL_PFWE, _QUEUE, _SERVER
from research.gt3.observe_stock import SIGNATURES, EXPECTED_IDENTITY
from platforms.linux import LinuxBackend
from pine_sol import Pine

# Original T473 link session fields, fixed from USA 1.10 binary/decomp.
LINK_FIELDS = (
    ('go_semaphore', 0x00352c98),
    ('done_semaphore', 0x00352c9c),
    ('session_state', 0x00352cb4),
    ('driver_pointer', 0x00352cb8),
    ('reset_nodes', 0x00352cbc),
    ('frame_sequence', 0x00352cc0),
    ('link_enabled', 0x00352cd8),
)
SIF_FIELDS = (
    ('magic0', _CONTEXT + _FIELDS['magic0']),
    ('recv_buffer', _CONTEXT + _FIELDS['recv_buffer']),
    ('send_buffer', _CONTEXT + _FIELDS['send_buffer']),
    ('queue_registered', _CONTEXT + _FIELDS['queue_registered']),
    ('server_id', _CONTEXT + _FIELDS['server_id']),
    ('server_handler', _CONTEXT + _FIELDS['server_handler']),
    ('server_buffer', _CONTEXT + _FIELDS['server_buffer']),
    ('server_queue', _CONTEXT + _FIELDS['server_queue']),
    ('control_server', _CONTEXT + _FIELDS['control_server']),
    ('frame_server', _CONTEXT + _FIELDS['frame_server']),
    ('magic1', _CONTEXT + _FIELDS['magic1']),
)
ADDRESSES = tuple(addr for _, addr in LINK_FIELDS + SIF_FIELDS)
# Dynamic frame counter and reset flags can legitimately change between reads.
STABLE_FIELDS = frozenset(('driver_pointer', 'link_enabled', 'magic0', 'magic1',
                           'recv_buffer', 'send_buffer', 'queue_registered',
                           'server_id', 'server_handler', 'server_buffer',
                           'server_queue', 'control_server', 'frame_server'))


@dataclass(frozen=True)
class LinkStage:
    label: str
    evidence: str
    vm_status: int
    session_state: int
    frame_sequence: int
    link_enabled: bool
    driver_pointer: int
    pfwe_registered: bool
    pfim_pfis_bound: bool
    sample_consistent: bool
    original_code_verified: bool = True
    installed_module_verified: bool = False
    menu_or_race_confirmed: bool = False
    safe_to_install: bool = False
    safe_to_reconnect: bool = False


def sample_link_stage(peer):
    """One bounded, non-atomic structural sample over a pinned PINE client.

    Caller retains ownership of socket and process generation. A matching
    sample is evidence only; it cannot install code or authorize callbacks.
    """
    connection = peer.connection_snapshot() if hasattr(peer, 'connection_snapshot') else None
    if connection is not None:
        if (len(connection) != 2 or not connection[1]
                or not peer.connection_is_pinned(connection[0])):
            raise DirectRejected('pinned original GT3 connection required')
    else:
        if not isinstance(peer, _Pinned):
            raise DirectRejected('strict pinned GT3 facade required')
        peer.verify()

    before = peer.info()
    if before[0] != EXPECTED_IDENTITY or before[1] not in (0, 1):
        raise DirectRejected('unsupported GT3 image or status')
    anchor_addrs, anchor_words = zip(*SIGNATURES)
    if peer.words(anchor_addrs) != anchor_words:
        raise DirectRejected('original GT3 executable does not match')
    first = peer.words(ADDRESSES)
    last = peer.words(ADDRESSES)
    if peer.words(anchor_addrs) != anchor_words or peer.info() != before:
        raise DirectRejected('game changed during observation')
    if connection is not None and (peer.connection_snapshot() != connection
                                   or not peer.connection_is_pinned(connection[0])):
        raise DirectRejected('guest IPC generation changed')
    values = dict(zip((k for k, _ in LINK_FIELDS + SIF_FIELDS), last))
    earlier = dict(zip((k for k, _ in LINK_FIELDS + SIF_FIELDS), first))
    consistent = all(values[name] == earlier[name] for name in STABLE_FIELDS)
    if not consistent:
        label, reason = 'changing', 'structural values changed during sampling'
        registered = bound = False
    else:
        initialized = (
            values['magic0'] == 0xac1dcafe and values['magic1'] == 0xdeadbeaf
            and values['recv_buffer'] == 0x004aaf40
            and values['send_buffer'] == 0x004aaf00)
        registered = (
            initialized and values['server_id'] == _PFWE
            and values['server_handler'] == _ORIGINAL_PFWE
            and values['server_buffer'] == values['recv_buffer']
            and values['server_queue'] == _QUEUE
            and values['queue_registered'] == _SERVER)
        bound = registered and bool(values['control_server'] and values['frame_server'])
        if not initialized:
            label, reason = 'before-or-after-iop-init', 'expected EE i.LINK SIF context absent'
        elif not registered:
            label, reason = 'ee-iop-initializing', 'EE SIF context exists; original PFWE not proven'
        elif not bound:
            label, reason = 'pfwe-registered', 'EE server available; PFIM/PFIS not both bound'
        elif values['driver_pointer'] == 0:
            label, reason = 'sif-clients-bound', 'original EE driver bound; link object not observed'
        elif values['link_enabled'] == 0:
            label, reason = 'link-object-created', 'link object exists but enable flag is zero'
        elif values['link_enabled'] == 1:
            label, reason = 'link-enabled', 'GT3 link-enable flag is one; exact screen unknown'
        else:
            label, reason = 'unknown', 'unrecognized link-enable value'
    if before[1] != 0:
        label, reason = 'paused', 'VM not executing; observed EE data may be stale'
    return LinkStage(label, reason, before[1], values['session_state'],
                     values['frame_sequence'], values['link_enabled'] == 1,
                     values['driver_pointer'], registered, bound, consistent)


class LinkStageHistory:
    """Scope to ONE pinned socket/process generation; no reset epoch proof."""

    def __init__(self):
        self._prev = None

    def observe(self, stage):
        if type(stage) is not LinkStage:
            raise ValueError('exact read-only link sample required')
        if stage.label in ('changing', 'unknown', 'paused') or not stage.sample_consistent:
            self._prev = None
            return stage
        previous = self._prev
        self._prev = stage
        if (previous is not None and stage.label == 'link-enabled'
                and previous.label in ('link-enabled', 'frame-sequence-advanced')
                and previous.frame_sequence > 0
                and stage.frame_sequence > previous.frame_sequence):
            return LinkStage('frame-sequence-advanced',
                             'two read-only samples increased original sequence; not race proof',
                             **{k: getattr(stage, k) for k in (
                                 'vm_status', 'session_state', 'frame_sequence', 'link_enabled',
                                 'driver_pointer', 'pfwe_registered', 'pfim_pfis_bound',
                                 'sample_consistent')})
        if previous is not None and stage.frame_sequence < previous.frame_sequence:
            self._prev = None
            return LinkStage('unknown', 'GT3 frame counter went backwards; continuity lost',
                             **{k: getattr(stage, k) for k in (
                                 'vm_status', 'session_state', 'frame_sequence', 'link_enabled',
                                 'driver_pointer', 'pfwe_registered', 'pfim_pfis_bound',
                                 'sample_consistent')})
        return stage


def observe_discovered_stage(client, endpoint, backend, *, epoch, process, socket_key):
    """Borrow hub-owned PINE connection for one strictly non-owning sample."""
    if epoch is None or process is None or socket_key is None:
        raise DirectRejected('verified local Unix peer required')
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
        if (peer.initial[0] != EXPECTED_IDENTITY or peer.initial[1] not in (0, 1)):
            raise DirectRejected('unsupported original GT3 instance')
        return sample_link_stage(peer)
    finally:
        client.unpin_connection(epoch)


def check_endpoint(endpoint, *, samples=8, interval=0.35, backend=None, factory=Pine):
    """Observe one independent original GT3 process then close only our client."""
    if (type(samples) is not int or not 1 <= samples <= 100
            or type(interval) not in (float, int) or not .05 <= interval <= 30):
        raise ValueError('bounded sample count/interval required')
    endpoint = Path(endpoint)
    if not endpoint.is_absolute() or endpoint.is_symlink():
        raise ValueError('absolute non-symlink local Unix socket required')
    backend = LinuxBackend() if backend is None else backend
    peer = _Pinned(str(endpoint.resolve()), backend, factory)
    tracker = LinkStageHistory()
    try:
        result = []
        for step in range(samples):
            result.append(tracker.observe(sample_link_stage(peer)))
            if step + 1 < samples:
                time.sleep(interval)
        return tuple(result)
    finally:
        peer.close()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('endpoint', help='absolute stock PCSX2 Unix PINE socket')
    p.add_argument('--samples', type=int, default=8)
    p.add_argument('--interval', type=float, default=.35)
    args = p.parse_args(argv)
    try:
        from dataclasses import asdict
        rows = check_endpoint(args.endpoint, samples=args.samples, interval=args.interval)
    except (OSError, EOFError, RuntimeError, ValueError) as exc:
        print(json.dumps({'rejected': str(exc), 'safe_to_install': False}))
        return 2
    for row in rows:
        print(json.dumps(asdict(row), sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
