"""Post-PFIS research plan and explicitly control-only native transition.

Retained guest lane headers are not consumption proof. A new topology ACK is
not a new race epoch: PFIS remains locked even after native acknowledgement.
The normal membership policy never uses this path.
"""
from dataclasses import dataclass
import json
from pathlib import Path
import math
import time

from engines.ee_rpc_relay import RpcBus, STATUS, PFIM, PFIS
from hub.gt3_menu import classify_menus, IDENTITY
from research.gt3 import managed_install as m
from research.gt3.lobby_transition import STATUS_BLOCK
from research.gt3.mailbox_host import MAGIC
from research.gt3.post_frame_faults import (PostFrameFault, classify_requests,
                                            classify_native_sample, report_faults)
from research.gt3.menu_observe import sample_menu
from research.gt3.resident_transition import observe_boundary, NodeObservation, _sample
from research.gt3.disposable_supervisor import DisposableGt3Supervisor
from research.gt3.session_key_announcements import SessionKeyAnnouncements


class PostFrameControlBus(RpcBus):
    """Only the new control epoch is permitted, never a new frame epoch.

    Deny all PFIS, even a fresh request ID, and unexpected native RESETs.
    MailboxHost abandons on this exception before publishing any batch reply.
    The constructor is the only place that schedules the replacement RESET.
    """
    def __init__(self, guids, generation):
        super().__init__(guids, control_policy=SessionKeyAnnouncements(refresh_seconds=1.0))
        self.generation = generation
        super()._reset(-1)
        self.control_generation = self.generation
        self.native_acknowledged = False
        self.first_faults = ()

    def _reject(self, faults):
        # Publish the *classified* first fault before disposal can hide it.
        # Keep the tuple for offline examination; never retry the request.
        if not self.first_faults:
            self.first_faults = tuple(faults)
            report_faults(self.first_faults, acknowledged=self.native_acknowledged)
        reason = self.first_faults[0].kind
        label = ('PFIS' if reason == 'fresh-PFIS-request' else
                 'unexpected RESET' if reason == 'native-RESET-request' else
                 'generation mismatch')
        self.abandon()
        raise RuntimeError(f'post-frame control epoch rejects {label}: '
                           f'first={self.first_faults[0]!r}, '
                           f'fault_count={len(self.first_faults)}')

    def preflight_requests(self, requests):
        """Deny all bad native requests in the SAME batch before submission."""
        faults = classify_requests(requests, self.generation, self.control_generation)
        if faults:
            self._reject(faults)

    def submit(self, i, request_id, service, value, payload=b''):
        # Enforce the guard for callers outside MailboxHost's batch preflight.
        self.preflight_requests(((i, int(service == PFIS), request_id >> 1, value),))
        return super().submit(i, request_id, service, value, payload)


@dataclass(frozen=True)
class RetiredPeer:
    guid: bytes
    old_index: int | None
    request_ids: tuple
    pfis_header: tuple
    native_sequence: int
    heartbeat: int
    status_count: int
    pfis_requests: int
    worker_thread: int
    pfim_header: tuple = (0,)*7
    pfim_publication: str = "unused"


@dataclass(frozen=True)
class AckSample:
    native: NodeObservation
    status: bytes
    status_count: int
    pfis_requests: int


@dataclass(frozen=True)
class PostFramePlan:
    source_generation: int
    target_generation: int
    peers: tuple
    retired_guids: tuple
    next_guid: int
    retired_peers: tuple = ()

    @property
    def membership_locked(self):
        return True

    def retired_request_ids(self):
        return {(i, lane): rid for i, p in enumerate(self.peers)
                for lane, rid in enumerate(p.request_ids) if rid}

    def detached_bus(self):
        """Host-only model, with no guest, process or transport references."""
        return PostFrameControlBus(tuple(p.guid for p in self.peers), self.source_generation)

    def check_ack(self, generation, samples):
        """Check rehearsal observations, never authorize live membership/PFIS.

        Reject a changed PFIS header, new frame counts, unexpected reset or
        worker identity change. An old retained sequence or zero is allowed
        only while the original frame lane remains unchanged and inactive.
        """
        samples = tuple(samples)
        if generation != self.target_generation or len(samples) != len(self.peers):
            raise m.InstallRejected('rehearsal generation or peer count changed')
        bus = self.detached_bus()
        ready = True
        for i, (p, row) in enumerate(zip(self.peers, samples)):
            n = row.native
            state, driver, seq, count, mask = n.watches
            if (state != 0 or not driver or seq not in (0, p.native_sequence)
                    or n.pfis != p.pfis_header or n.pfis[0] != 0
                    or row.pfis_requests != p.pfis_requests):
                raise m.InstallRejected('PFIS activity during post-frame acknowledgement')
            magic, worker_ready, heartbeat, stop, phase, thread, _ = n.proof
            if (stop or (p.worker_thread and (magic != MAGIC or thread != p.worker_thread))
                    or heartbeat < p.heartbeat or row.status_count < p.status_count
                    or row.status_count > p.status_count+1):
                raise m.InstallRejected('worker or publication history regressed')
            if (magic != MAGIC or worker_ready != 1 or heartbeat <= p.heartbeat
                    or phase != 1 or thread <= 0 or n.event[0] != 0
                    or row.status_count != p.status_count+1
                    or (count, mask) != (len(self.peers), (1 << len(self.peers))-1)
                    or row.status != bus.topology(i)[:72]):
                ready = False
        return ready


def _arcade_rows(cohort, provider):
    rows = tuple(provider(n.peer) for n in cohort.nodes)
    menu, _ = classify_menus(rows)
    if not menu.all_arcade or any(row['info'] != (IDENTITY, 1) for row in rows):
        raise m.InstallRejected('paused native Arcade evidence required')
    return rows


def _source(cohort, provider):
    rows = _arcade_rows(cohort, provider)
    boundary = observe_boundary(cohort)
    h = cohort.host.host
    generation = boundary.generation
    if (not boundary.host_idle or h.callback_generation != generation
            or h.last_native_reset_generation != generation
            or any(h.bus.timeouts) or h._first_pfim_held):
        raise m.InstallRejected('drained host after actual native reset required')
    if (len(h.last_pfis_generation) != len(cohort.nodes)
            or any(g is None or not 0 <= g < generation for g in h.last_pfis_generation)):
        raise m.InstallRejected('native reset after every peer last PFIS required')
    records = []
    for i, (node, n, row, detail) in enumerate(zip(cohort.nodes, boundary.nodes, rows, boundary.details)):
        state, driver, seq, count, mask = n.watches
        if (tuple(row['watches']) != n.watches or state != 0 or not driver
                or (count, mask) != (len(cohort.nodes), (1 << len(cohort.nodes))-1)
                or n.event[0] != 0 or n.pfis[0] != 0
                or detail.pfim_publication not in ('published-state-clear', 'published-state-retained')
                or detail.pfis_publication != 'published-state-clear'):
            raise m.InstallRejected('retired native lane or topology evidence incomplete')
        traffic = h._traffic[i]
        frames = traffic['pfis_requests']
        if (not frames or frames != traffic['pfis_completions_published']
                or frames != traffic['pfis_frames_submitted']
                or any(traffic[k] for k in ('pfis_failure_replies','pfis_future_replies','pfis_cancelled_replies'))):
            raise m.InstallRejected('unsuccessful or incomplete PFIS history')
        magic, ready, heartbeat, stop, phase, thread, _ = n.proof
        if (magic != MAGIC or ready != 1 or heartbeat <= 0 or stop or phase != 1
                or thread <= 0 or not h.ready[id(h.peers[i])]):
            raise m.InstallRejected('native worker identity unavailable')
        if node.peer.block(STATUS_BLOCK, 72) != h.bus.topology(i)[:72]:
            raise m.InstallRejected('source native status does not match old topology')
        records.append(RetiredPeer(h.bus.guids[i], i, (h.last[(i,0)], h.last[(i,1)]),
                                   n.pfis, seq, heartbeat, h._callback_traffic[i][STATUS], frames, thread,
                                   n.pfim, detail.pfim_publication))
    return boundary, rows, tuple(records)


def prepare_post_frame_plan(cohort, nodes, *, menu_provider=sample_menu):
    """Read only, in the current owner thread; this is not a resize preflight.

    The source can be cancellation or normal finish; it supplies no completion
    evidence. All old nodes must be paused, even those proposed for removal.
    No live host is constructed, replaced or closed and no new GUID is reserved.
    """
    old, nodes = tuple(cohort.nodes), tuple(nodes)
    if (nodes == old or not 2 <= len(nodes) <= 8 or not set(nodes).intersection(old)
            or len({id(n) for n in nodes}) != len(nodes)
            or len({n.identity for n in nodes}) != len(nodes)
            or len({id(n.peer) for n in nodes}) != len(nodes)):
        raise m.InstallRejected('changed cohort with distinct retained/new nodes required')
    previous = getattr(cohort, '_lobby_transition', None)
    if previous is not None and not previous.acknowledged:
        raise m.InstallRejected('earlier topology acknowledgement pending')
    before, menus, records = _source(cohort, menu_provider)
    serial = getattr(cohort, '_next_rebind_guid', 9)
    guids = {p.guid for p in records}
    target = []
    for n in nodes:
        if n in old:
            target.append(records[old.index(n)])
        else:
            # Read-only private verification avoids changing staged state on failure.
            if n.state != 'staged' or not n._verify_staged():
                raise m.InstallRejected('fresh staged addition required')
            guid = f'PINE{serial:04d}'.encode()
            if len(guid) != 8 or guid in guids:
                raise m.InstallRejected('new GUID unavailable')
            guids.add(guid)
            serial += 1
            target.append(RetiredPeer(guid, None, (0,0), (0,)*7, 0, 0, 0, 0, 0))
    if _source(cohort, menu_provider) != (before, menus, records):
        raise m.InstallRejected('post-frame boundary changed during rehearsal')
    for n in nodes:
        if n not in old and not n._verify_staged():
            raise m.InstallRejected('fresh addition changed during rehearsal')
    return PostFramePlan(before.generation, before.generation+1, tuple(target),
                         tuple(p.guid for n,p in zip(old,records) if n not in nodes), serial,
                         tuple(p for n,p in zip(old,records) if n not in nodes))


@dataclass
class PostFrameControlTransition:
    """Live native control acknowledgement only; frame permission is absent."""
    revision: int
    plan: PostFramePlan
    deadline: float
    acknowledged: bool = False
    control_only: bool = True
    ack_samples: tuple = ()

    @property
    def membership_locked(self):
        return True

    def pre_poll(self, cohort):
        h = cohort.host.host
        if (cohort.state != 'resident' or getattr(cohort, '_lobby_transition', None) is not self
                or cohort.topology_revision != self.revision or h.bus.closed or h.faulted
                or not isinstance(h.bus, PostFrameControlBus)
                or h.bus.generation != self.plan.target_generation
                or h.callback_generation != self.plan.target_generation
                or not math.isfinite(self.deadline)
                or (not self.acknowledged and time.monotonic() >= self.deadline)):
            reason = ('generation-mismatch' if h.bus.generation != self.plan.target_generation
                      else 'ack-timeout' if (not self.acknowledged and math.isfinite(self.deadline)
                                            and time.monotonic() >= self.deadline)
                      else 'transition-ownership-invalid')
            report_faults((PostFrameFault('transition-safety', reason, -1, h.bus.generation),),
                          acknowledged=self.acknowledged)
            raise m.InstallRejected('post-frame control ownership, generation or acknowledgement timeout')
        if (len(cohort.host.items) != len(self.plan.peers)
                or h.bus.guids != tuple(p.guid for p in self.plan.peers)):
            raise m.InstallRejected('post-frame control cohort changed')
        faults = []
        for i, (item, p) in enumerate(zip(cohort.host.items, self.plan.peers)):
            n = _sample(item)
            faults.extend(classify_native_sample(
                i, h.bus.generation, state=n.watches[0], sequence=n.watches[2],
                expected_sequence=p.native_sequence, header=n.pfis,
                expected_header=p.pfis_header, control_header=n.pfim,
                pfis_requests=h._traffic[i]['pfis_requests'],
                expected_requests=p.pfis_requests))
        if faults:
            report_faults(faults, acknowledged=self.acknowledged)
            raise m.InstallRejected('PFIS activity during post-frame control acknowledgement: '
                                    + ','.join(f.kind for f in faults))

    def check(self, cohort):
        """Require a new STATUS publication AND native consumption/readback."""
        try:
            if self.acknowledged:
                return (getattr(cohort, '_lobby_transition', None) is self
                        and cohort.state == 'resident' and not cohort.host.host.bus.closed)
            self.pre_poll(cohort)
            h = cohort.host.host
            samples = tuple(AckSample(_sample(item), item.pine.block(STATUS_BLOCK,72),
                                      h._callback_traffic[i][STATUS], h._traffic[i]['pfis_requests'])
                            for i,item in enumerate(cohort.host.items))
            self.acknowledged = self.plan.check_ack(h.bus.generation, samples)
            if self.acknowledged:
                self.ack_samples = samples
                h.bus.native_acknowledged = True
            return self.acknowledged
        except BaseException:
            cohort.dispose()
            raise


def rebind_post_frame_control(cohort, nodes, *, operator_confirmed=False, timeout=90,
                              menu_provider=sample_menu, expected_plan=None):
    """Explicit research control-plane swap; NEVER grants PFIS permission.

    A verified paused Arcade/reset boundary is required. Old host work is
    retired, survivors keep their adapter and monotonic request IDs, removed
    processes are disposed and fresh members keep their own pinned leases.
    This proves replacement control topology only, not a new race epoch.
    """
    if operator_confirmed is not True or not math.isfinite(timeout) or not 0 < timeout <= 300:
        raise m.InstallRejected('explicit control-only confirmation and bounded deadline required')
    old, nodes = tuple(cohort.nodes), tuple(nodes)
    plan = prepare_post_frame_plan(cohort,nodes,menu_provider=menu_provider)
    if expected_plan is not None and plan != expected_plan:
        raise m.InstallRejected("post-frame preview changed before control swap")
    h, previous = cohort.host, cohort.host.host
    bus = plan.detached_bus()
    stock = json.loads(Path(m.__file__).with_name('native-patch-plan.json').read_text())
    candidate = m.FullResidentHost(tuple(n.peer for n in nodes),tuple(n.plan.elf for n in nodes),
                                   stock,bus=bus,explicitly_disposable=True,worker_entry='late-pfim')
    candidate.key_policy = bus.control_policy
    candidate._verify(paused=True)
    new = candidate.host
    new.submitted,new.completed,new.callbacks = previous.submitted,previous.completed,previous.callbacks
    new.stale_callbacks_discarded = previous.stale_callbacks_discarded
    new.last_native_reset_generation = previous.last_native_reset_generation
    new.last.update(plan.retired_request_ids())
    for i,p in enumerate(plan.peers):
        if p.old_index is None:
            continue
        j = p.old_index
        old_key,new_key = id(previous.peers[j]),id(new.peers[i])
        for field in ('seen_magic','ready','heartbeats'):
            getattr(new,field)[new_key] = getattr(previous,field)[old_key]
        new._traffic[i] = previous._traffic[j].copy()
        new._callback_traffic[i] = previous._callback_traffic[j].copy()
        new.last_pfis_generation[i] = previous.last_pfis_generation[j]
    if prepare_post_frame_plan(cohort,nodes,menu_provider=menu_provider) != plan:
        raise m.InstallRejected('post-frame control boundary changed before swap')
    supervisor = DisposableGt3Supervisor(h,tuple(n.process for n in nodes),stop_timeout=cohort.timeout,
                                        release_transport=h.release_transport_for_process_disposal)
    # No guest memory clear or replay. All old and new members are paused.
    # Once disposal or host replacement starts, no rollback/resume is legal.
    try:
        for n in old:
            if n not in nodes:
                n.state = 'staged'
                n.dispose()
        previous.bus.close()
        h.items,h.host,h.key_policy,h.control_guard = candidate.items,new,candidate.key_policy,candidate.control_guard
        cohort.nodes,cohort.supervisor = nodes,supervisor
        cohort._next_rebind_guid = plan.next_guid
        cohort._post_frame_history = getattr(cohort,'_post_frame_history',()) + (plan,)
        cohort.topology_revision = getattr(cohort,'topology_revision',0)+1
        for n in nodes:
            n.state = 'bound'
        transition = PostFrameControlTransition(cohort.topology_revision,plan,time.monotonic()+timeout)
        cohort._lobby_transition = transition
        return transition
    except BaseException:
        # Attempt every disposal even if the cohort's first cleanup fails.
        try:
            cohort.dispose()
        finally:
            for n in nodes:
                if n.state not in ('bound','disposed'):
                    try:
                        n.dispose()
                    except Exception:
                        n.state = 'faulted'
        raise
