"""Experimental control-only native topology replacement, with live acknowledgement.

Only owned, pinned, continuously paused guests at an operator-confirmed native
settings boundary before any PFIS traffic. No guest slot reset or hot free.
The caller must poll the returned transition until acknowledged or dispose.
This is deliberately not public hub admission or lost-transport recovery.
"""
from dataclasses import dataclass
import json
from pathlib import Path
import time

from engines.ee_rpc_relay import RpcBus, STATUS
from research.gt3 import managed_install as m
from research.gt3.disposable_supervisor import DisposableGt3Supervisor
from research.gt3.mailbox_host import MAGIC
from research.gt3.resident_transition import observe_boundary, _sample
from research.gt3.session_key_announcements import SessionKeyAnnouncements

# Original USA 1.10 native status block, not the adapter mailbox.
STATUS_BLOCK = 0x004ab1f8


def _check_used(cohort):
    boundary = observe_boundary(cohort)
    h = cohort.host.host
    if not boundary.host_idle or boundary.generation <= 0:
        raise m.InstallRejected('drained native control host required')
    count = len(cohort.nodes)
    for i, n in enumerate(boundary.nodes):
        state, driver, sequence, nodes, mask = n.watches
        if (state != 0 or not driver or sequence or nodes != count or mask != (1 << count)-1
                or any(n.pfis) or n.event[0] != 0 or h._traffic[i]['pfis_requests']):
            raise m.InstallRejected('control-only native settings boundary required')
        magic, ready, heartbeat, stop, phase, thread, _ = n.proof
        if (magic != MAGIC or ready != 1 or heartbeat <= 0 or stop != 0 or phase != 1
                or thread <= 0 or not h.ready[id(h.peers[i])]):
            raise m.InstallRejected('native worker identity not ready')
        # The guest can retain a completed successful PFIM request. Never
        # clear it or replay it: its ID must equal the host retirement record.
        lane, rid, sel, size, reply_size, result, reply_id = n.pfim
        last = h.last.get((i, 0), 0)
        if (lane not in (0, 1) or not 0 < rid < 0x80000000 or rid != last
                or reply_id != rid or result != 0 or reply_size != 0
                or size != (8 if sel >> 30 == 0 else 0)):
            raise m.InstallRejected('unretired or unrecognized PFIM history')
        if cohort.nodes[i].peer.block(STATUS_BLOCK, 72) != h.bus.topology(i)[:72]:
            raise m.InstallRejected('old native topology not acknowledged')
    return boundary


@dataclass
class LobbyTransition:
    revision: int
    minimum_generation: int
    expected: tuple
    initial_status_counts: tuple
    initial_heartbeats: tuple
    deadline: float
    acknowledged: bool = False

    def pre_poll(self, cohort):
        """Guard every member before servicing any native work during migration."""
        if (cohort.state != 'resident' or getattr(cohort, '_lobby_transition', None) is not self
                or cohort.topology_revision != self.revision
                or cohort.host.host.bus.generation < self.minimum_generation
                or time.monotonic() >= self.deadline):
            raise m.InstallRejected('native transition ownership or acknowledgement timeout')
        for item in cohort.host.items:
            sample = _sample(item)
            if sample.watches[0] != 0 or sample.watches[2] or any(sample.pfis):
                raise m.InstallRejected('race activity during native transition')

    def check(self, cohort):
        """Confirm consumption of a fresh STATUS and actual new native topology."""
        if self.acknowledged:
            return (getattr(cohort, '_lobby_transition', None) is self
                    and cohort.state == 'resident')
        try:
            self.pre_poll(cohort)
            h = cohort.host.host
            if (cohort.state != 'resident' or cohort.topology_revision != self.revision
                    or h.bus.generation < self.minimum_generation or h.faulted):
                raise m.InstallRejected('transition ownership/generation lost')
            if time.monotonic() >= self.deadline:
                raise m.InstallRejected('native topology acknowledgement timeout')
            ready = True
            for i, item in enumerate(cohort.host.items):
                sample = _sample(item)
                if sample.watches[0] != 0 or sample.watches[2] or h._traffic[i]['pfis_requests']:
                    raise m.InstallRejected('race activity during native transition')
                if (not h.ready[id(item.io)] or sample.proof[0] != MAGIC or sample.proof[1] != 1
                        or sample.proof[2] <= self.initial_heartbeats[i] or sample.proof[3] != 0
                        or sample.proof[4] != 1 or sample.event[0] != 0
                        or h._callback_traffic[i][STATUS] <= self.initial_status_counts[i]
                        or item.pine.block(STATUS_BLOCK, 72) != self.expected[i]):
                    ready = False
            self.acknowledged = ready
            return ready
        except BaseException:
            cohort.dispose()
            raise


def rebind_lobby(cohort, nodes, *, operator_confirmed=False, timeout=90):
    """Replace host bus at a paused, drained, control-only settings boundary.

    All survivors retain their original transport, adapter, request IDs and
    worker history. Removed used processes are disposed, never left running
    without an RPC host. New nodes must be independently freshly staged.
    Native RESET/STATUS are delivered by the ordinary mailbox worker after
    resume. The caller must keep everyone in settings until check() succeeds.
    """
    if operator_confirmed is not True or not 0 < timeout <= 300:
        raise m.InstallRejected('explicit settings boundary and bounded acknowledgement required')
    pending = getattr(cohort, '_lobby_transition', None)
    if pending is not None and not pending.acknowledged:
        raise m.InstallRejected('previous native topology acknowledgement pending')
    nodes, old = tuple(nodes), tuple(cohort.nodes)
    if (nodes == old or not 2 <= len(nodes) <= 8 or not set(nodes).intersection(old)
            or len({id(n) for n in nodes}) != len(nodes)
            or len({n.identity for n in nodes}) != len(nodes)
            or len({id(n.peer) for n in nodes}) != len(nodes)):
        raise m.InstallRejected('changed cohort with distinct retained/new nodes required')
    before = _check_used(cohort)
    for n in nodes:
        if n not in old:
            n.verify_staged()
    h, previous = cohort.host, cohort.host.host
    serial = getattr(cohort, '_next_rebind_guid', 9)
    known = dict(zip(old, previous.bus.guids))
    guids = []
    for n in nodes:
        if n in known:
            guids.append(known[n])
        else:
            guid = f'PINE{serial:04d}'.encode()
            if len(guid) != 8:
                raise m.InstallRejected('GUID space exhausted')
            serial += 1
            guids.append(guid)
    policy = SessionKeyAnnouncements(refresh_seconds=1.0)
    bus = RpcBus(guids, control_policy=policy)
    bus.generation = previous.bus.generation
    bus._reset(-1)  # ordinary model RESET then STATUS, no guest lane clearing
    stock = json.loads(Path(m.__file__).with_name('native-patch-plan.json').read_text())
    candidate = m.FullResidentHost(tuple(n.peer for n in nodes), tuple(n.plan.elf for n in nodes),
                                   stock, bus=bus, explicitly_disposable=True, worker_entry='late-pfim')
    candidate._verify(paused=True)
    new = candidate.host
    # Preserve lifetime statistics and peer-specific request/worker history.
    new.submitted, new.completed, new.callbacks = previous.submitted, previous.completed, previous.callbacks
    new.stale_callbacks_discarded = previous.stale_callbacks_discarded
    for i, n in enumerate(nodes):
        if n not in old:
            n.verify_staged()
            continue
        j = old.index(n)
        old_key, new_key = id(previous.peers[j]), id(new.peers[i])
        for field in ('seen_magic', 'ready', 'heartbeats'):
            getattr(new, field)[new_key] = getattr(previous, field)[old_key]
        for lane in (0, 1):
            if (j, lane) in previous.last:
                new.last[(i, lane)] = previous.last[(j, lane)]
        new._traffic[i] = previous._traffic[j].copy()
        new._callback_traffic[i] = previous._callback_traffic[j].copy()
    if _check_used(cohort) != before:
        raise m.InstallRejected('native boundary changed during validation')
    supervisor = DisposableGt3Supervisor(h, tuple(n.process for n in nodes), stop_timeout=cohort.timeout,
                                        release_transport=h.release_transport_for_process_disposal)
    # After this point failure must dispose the old cohort and any fresh nodes.
    try:
        for n in old:
            if n not in nodes:
                n.state = 'staged'  # private disposal-only transition; never readmit
                n.dispose()
        previous.bus.close()
        h.items, h.host, h.key_policy, h.control_guard = candidate.items, new, policy, candidate.control_guard
        cohort.nodes, cohort.supervisor = nodes, supervisor
        cohort._next_rebind_guid = serial
        cohort.topology_revision = getattr(cohort, 'topology_revision', 0) + 1
        for n in nodes:
            n.state = 'bound'
        transition = LobbyTransition(cohort.topology_revision, bus.generation,
                               tuple(bus.topology(i)[:72] for i in range(len(nodes))),
                               tuple(c[STATUS] for c in new._callback_traffic),
                               tuple(new.heartbeats[id(p)] for p in new.peers),
                               time.monotonic() + timeout)
        cohort._lobby_transition = transition
        return transition
    except BaseException:
        cohort.dispose()
        for n in nodes:
            if n.state not in ('bound', 'disposed'):
                n.dispose()
        raise
