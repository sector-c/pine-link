"""Paused, owned GT3 topology transition gate; never clears guest memory.

Used adapters are audited but cannot be rebound until native reset and
acknowledgement have been qualified. Fresh, unconsumed adapters can change
cohort before the first guest RPC; the original host ownership is retained.
"""
from dataclasses import dataclass
import json
from pathlib import Path

from engines.ee_rpc_relay import STATUS, RpcBus, FRAME, REPLY
from research.gt3 import managed_install as m
from research.gt3.disposable_supervisor import DisposableGt3Supervisor
from research.gt3.session_key_announcements import SessionKeyAnnouncements


@dataclass(frozen=True)
class NodeObservation:
    watches: tuple
    pfim: tuple
    pfis: tuple
    event: tuple
    proof: tuple


@dataclass(frozen=True)
class PeerDrainDetail:
    peer: int
    queued_frame_sequences: tuple
    pending_rpc: bool
    outstanding: int
    completions: int
    host_callbacks: int
    bus_callbacks: int
    active_lanes: tuple
    first_pfim_held: bool
    pfim_publication: str
    pfis_publication: str


@dataclass(frozen=True)
class Boundary:
    nodes: tuple
    generation: int
    host_idle: bool
    guest_drained: bool
    pristine: bool
    reasons: tuple
    details: tuple = ()


def _sample(item):
    p, mb = item.pine, item.arena.mailbox
    return NodeObservation(p.words(a for _, a in m.WATCHES),
                           p.words(mb + 4*j for j in range(7)),
                           p.words(mb + 0x500 + 4*j for j in range(7)),
                           p.words(mb + 0xa00 + 4*j for j in range(4)),
                           p.words(mb + 0xb00 + 4*j for j in range(7)))


def _publication(mb, i, lane, words):
    """Only compare native lane header with host publication history.

    A matched header is not proof of native consumption or frame delivery.
    """
    state, rid, sel, size, reply_size, result, reply_id = words
    key = (i, lane)
    p = mb.bus.peers[i]
    if not any(words) and key not in mb.last and key not in mb.active:
        return 'unused'
    if (state not in (0, 1) or not 0 < rid < 0x80000000
            or mb.last.get(key) != rid or reply_id != rid or result != 0
            or key in mb.active or ((rid << 1) | lane) in p.outstanding):
        return 'unverified'
    expected = (FRAME, REPLY) if lane else (8 if sel >> 30 == 0 else 0, 0)
    if (size, reply_size) != expected:
        return 'unverified'
    return 'published-state-clear' if state == 0 else 'published-state-retained'


def _drain_details(mb, nodes):
    return tuple(PeerDrainDetail(i, tuple((source, tuple(seq for seq, _ in q))
                      for source, q in sorted(p.queues.items())),
                      p.pending is not None, len(p.outstanding), len(p.completions),
                      len(mb.events[i]), len(p.callbacks),
                      tuple(lane for lane in (0,1) if (i,lane) in mb.active),
                      i in getattr(mb, '_first_pfim_held', {}),
                      _publication(mb,i,0,n.pfim), _publication(mb,i,1,n.pfis))
                 for i, (p,n) in enumerate(zip(mb.bus.peers, nodes)))


def observe_boundary(cohort):
    """Read actual owned paused adapter and host state; not a native reset ack."""
    if cohort.state != 'resident' or cohort.host.stage.value != 'active':
        raise m.InstallRejected('active owned resident cohort required')
    h = cohort.host
    for n in cohort.nodes:
        if n.state != 'bound':
            raise m.InstallRejected('bound node required')
        n._check()
    cohort.supervisor.check()
    h._verify(paused=True)
    first = tuple(_sample(x) for x in h.items)
    second = tuple(_sample(x) for x in h.items)
    if first != second:
        raise m.InstallRejected('paused boundary snapshot changed')
    for n in cohort.nodes:
        n._check()
    mb = h.host
    bus = mb.bus
    pending = (bool(mb.active) or any(p.pending is not None or p.outstanding or p.completions
                                    or any(p.queues.values()) for p in bus.peers))
    callbacks = [e for q in mb.events for e in q] + [e for p in bus.peers for e in p.callbacks]
    host_idle = not pending and not callbacks and not mb.faulted and not bus.closed
    # Completed successful PFIM nowait replies are still guest-owned. They
    # are reported as not drained; never clear their state from this gate.
    guest_drained = all(n.pfim[0] == n.pfis[0] == n.event[0] == 0 for n in first)
    reasons = []
    if not host_idle:
        reasons.append('host work or callbacks remain')
    if not guest_drained:
        reasons.append('guest-owned lane or event remains')
    if any(n.watches[3:] != (0, 0) for n in first):
        reasons.append('native topology still present')
    # Before any native activity only unpublished initial STATUS notices
    # may exist. They can be replaced, since no guest received them.
    pristine = (not pending and not mb.faulted and not bus.closed and bus.generation == 0
                and not (mb.submitted or mb.completed or mb.callbacks or mb.last)
                and all(e.selector == STATUS for e in callbacks)
                and not any(mb.seen_magic.values()) and not any(mb.ready.values())
                and all(n.watches[0] == 0 and n.watches[1] and n.watches[2:] == (0,0,0)
                        and not any(n.pfim+n.pfis+n.event+n.proof) for n in first))
    if not pristine:
        reasons.append('native-used adapter reattachment unqualified')
    return Boundary(first, bus.generation, host_idle, guest_drained, pristine, tuple(reasons),
                    _drain_details(mb, first))


def rebind_fresh(cohort, nodes):
    """Resize a still-pristine cohort, retaining its host object and guest code.

    Trusted research owner must retain every pinned connection and continuous
    pause through transition. Removed nodes return to independent staging and
    remain owned/paused. Not wired into hub leases or public CLI. No used
    adapter migration, native reset, or transport reconnection is allowed.
    """
    nodes = tuple(nodes)
    old = tuple(cohort.nodes)
    if (not 2 <= len(nodes) <= 8 or len({id(n) for n in nodes}) != len(nodes)
            or len({n.identity for n in nodes}) != len(nodes)
            or len({id(n.peer) for n in nodes}) != len(nodes)):
        raise m.InstallRejected('2..8 distinct resident nodes required')
    before = observe_boundary(cohort)
    if not before.pristine:
        raise m.InstallRejected('fresh pre-RPC boundary required: ' + '; '.join(before.reasons))
    # Validate the entire membership, including full mailbox bytes and code
    # on survivors. No caller-supplied memory address or new code is accepted.
    for n in old:
        n._verify_staged()
    for n in nodes:
        if n in old:
            if n.state != 'bound':
                raise m.InstallRejected('survivor not bound')
        else:
            n.verify_staged()
    if nodes == old:
        return cohort.host.status()
    h = cohort.host
    # Stable GUIDs across this research host lifetime. No reused departed GUID.
    serial = getattr(cohort, '_next_rebind_guid', 9)
    known = dict(zip(old, h.host.bus.guids))
    guids = []
    for n in nodes:
        guid = known.get(n)
        if guid is None:
            guid = f'PINE{serial:04d}'.encode()
            if len(guid) != 8:
                raise m.InstallRejected('GUID space exhausted')
            serial += 1
        guids.append(guid)
    stock = json.loads(Path(m.__file__).with_name('native-patch-plan.json').read_text())
    policy = SessionKeyAnnouncements(refresh_seconds=1.0)
    bus = RpcBus(guids, control_policy=policy)
    candidate = m.FullResidentHost(tuple(n.peer for n in nodes), tuple(n.plan.elf for n in nodes),
                                   stock, bus=bus, explicitly_disposable=True, worker_entry='late-pfim')
    candidate.key_policy = policy
    candidate.attach_while_paused()
    supervisor = DisposableGt3Supervisor(h, tuple(n.process for n in nodes), stop_timeout=cohort.timeout,
                                        release_transport=h.release_transport_for_process_disposal)
    if observe_boundary(cohort) != before:
        raise m.InstallRejected('boundary changed during candidate validation')
    for n in nodes:
        n._verify_staged()
    # No IO after this point. Retire only unpublished host work and retain
    # the original host object, not a second writer to the same guest.
    h.host.bus.close()
    h.items, h.host, h.key_policy, h.control_guard = candidate.items, candidate.host, candidate.key_policy, candidate.control_guard
    cohort.nodes, cohort.supervisor = nodes, supervisor
    cohort._next_rebind_guid = serial
    cohort.topology_revision = getattr(cohort, 'topology_revision', 0) + 1
    for n in old:
        if n not in nodes:
            n.state = 'staged'
    for n in nodes:
        n.state = 'bound'
    return h.status()
