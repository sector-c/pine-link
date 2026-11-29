"""Owner-thread staging and fresh-cohort handoff. No running-guest reattachment."""
from dataclasses import dataclass

from .gt3_admission import Gt3Admission
from .gt3_menu import IDENTITY
from .gt3_phase import PhaseTracker, observe_native
from .gt3_monitor import MenuMonitor, MenuSnapshot
from .gt3_membership import MembershipPolicy
from .gt3_auto import QueuedMembership
from .gt3_autostage import AutoStaging, FreshStageGate
from .discovery import normalize_endpoint
from research.gt3.resident_nodes import ResidentNode, FreshResidentCohort
from research.gt3.lobby_transition import rebind_lobby


@dataclass(frozen=True)
class ResumeStatus:
    """Fresh attachment handoff, not native worker readiness or admission."""
    state: str
    session: int | None = None
    endpoints: tuple = ()
    detail: str = ''

    @property
    def ready(self):
        return self.state == 'ready-to-resume'


@dataclass(frozen=True)
class PostFrameAudit:
    """Paused drain evidence, not proof of race completion or permission."""
    session: int
    generation: int
    menu_peers: tuple
    host_idle: bool
    guest_drained: bool
    native_sequences: tuple
    native_topologies: tuple
    lane_states: tuple
    reasons: tuple
    membership_locked: bool = True
    drain_details: tuple = ()


class StageDriver:
    def __init__(self, owner, factory, identity_provider, *, gate=None):
        self.owner, self.factory = owner, factory
        self.identity_provider = identity_provider
        self.node = None
        self.gate = gate
        self.state = 'reserved'

    def poll(self, clients):
        if self.node is None:
            if self.gate is not None:
                if (self.owner.process.poll() is not None or
                        self.identity_provider(self.owner.process.pid) != self.owner.identity):
                    raise RuntimeError('automatic staging owner changed')
                if not self.gate.ready(clients[0]):
                    return True
            self.node = self.factory(clients[0], self.owner.process,
                                     explicitly_disposable=True,
                                     identity_provider=self.identity_provider)
            if self.node.identity != self.owner.identity:
                raise RuntimeError('authorized process identity changed')
            self.node.prepare().stage()
            self.state = 'staged'
        else:
            self.node.verify_staged()
        return True

    def close(self, clients):
        if self.state == 'transferred':
            raise RuntimeError('transferred lease is no longer owned')
        if self.node is not None:
            self.node.dispose()
            if self.owner.process.poll() is None:
                raise RuntimeError('staged process disposal unconfirmed')
        self.state = 'disposed'


class CohortDriver:
    def __init__(self, nodes, factory, *, menu_provider=None, menu_clock=None, result_provider=None):
        self.nodes = tuple(nodes)
        self.cohort = factory(self.nodes)
        self.state = 'reserved'
        self.status = None
        self.resume_phase = 'initializing'
        self.resume_generation = None
        self.phase_tracker = PhaseTracker()
        kwargs = {} if menu_clock is None else {"clock": menu_clock}
        self.menu_monitor = (MenuMonitor(self.phase_tracker, menu_provider, result_provider=result_provider, **kwargs)
                             if menu_provider is not None else None)

    def poll(self, clients):
        if tuple(n.peer for n in self.nodes) != tuple(clients):
            raise RuntimeError('cohort transport mismatch')
        if self.state == 'reserved':
            self.status = self.cohort.attach()
            self.state = 'resident'
            # Capture the initial host generation only after attach succeeded.
            self.resume_generation = self._resume_generation()
        else:
            self.status = self.cohort.poll()
        self.observe_resume()
        if self.menu_monitor is not None:
            self.menu_monitor.poll(clients, self.status)
        return True

    def _resume_generation(self):
        try:
            generation = self.status['traffic']['topology_generation']
            if (self.status['stage'] == 'active' and type(generation) is int
                    and generation >= 0 and len(self.status['traffic']['peers']) == len(self.nodes)):
                return generation
        except (KeyError, TypeError, AttributeError):
            pass
        return None

    def observe_resume(self):
        """Observe the one-time initial handoff; never pause or resume a VM."""
        if self.state != 'resident' or self.cohort.state != 'resident':
            return self.resume_phase
        if self.resume_phase not in ('initializing', 'ready-to-resume', 'resume-started'):
            return self.resume_phase
        if self.resume_generation is None or self._resume_generation() != self.resume_generation:
            self.resume_phase = 'unavailable'
            return self.resume_phase
        try:
            # Leased endpoint metadata is intentionally not refreshed by discovery.
            # Read the actual pinned clients instead of cached EndpointState.info.
            rows = tuple(n.peer.info() for n in self.nodes)
            if any(row not in ((IDENTITY, 0), (IDENTITY, 1)) for row in rows):
                raise ValueError('invalid VM identity/status')
        except Exception:
            self.resume_phase = 'unavailable'
            return self.resume_phase
        if all(row[1] == 0 for row in rows):
            self.resume_phase = 'resumed'
        elif any(row[1] == 0 for row in rows):
            self.resume_phase = 'resume-started'
        elif self.resume_phase == 'initializing':
            self.resume_phase = 'ready-to-resume'
        # Once any resume has been observed, a subsequent pause never re-arms.
        return self.resume_phase

    def close(self, clients):
        self.resume_phase = 'unavailable'
        if self.menu_monitor is not None:
            self.menu_monitor.invalidate("cohort ending")
        self.cohort.dispose()
        if self.cohort.state != 'closed' or any(n.process.poll() is None for n in self.nodes):
            raise RuntimeError('cohort disposal unconfirmed')
        self.state = 'disposed'


class Gt3Staging:
    """Explicit per-slot staging leases with one fresh fixed native cohort."""
    def __init__(self, hub, *, node_factory=ResidentNode, cohort_factory=FreshResidentCohort,
                 menu_provider=None, menu_clock=None, result_provider=None, native_rebind=rebind_lobby,
                 experimental_post_frame_control=False, **kwargs):
        self.admission = Gt3Admission(hub, **kwargs)
        self.hub = hub
        self.owned = self.admission.owned
        self.identity_provider = self.admission.identity_provider
        self.node_factory, self.cohort_factory = node_factory, cohort_factory
        self.menu_provider, self.menu_clock = menu_provider, menu_clock
        self.result_provider = result_provider
        self.stages = {}
        self.active = None
        self.membership_policy = MembershipPolicy(self)
        self.native_rebind = native_rebind
        if type(experimental_post_frame_control) is not bool:
            raise ValueError("explicit boolean post-frame control flag required")
        self.experimental_post_frame_control = experimental_post_frame_control
        self.queued = QueuedMembership(self, clock=menu_clock) if menu_clock is not None else QueuedMembership(self)
        self.autostaging = AutoStaging(self, **({} if menu_clock is None else {'clock': menu_clock}))

    def authorize(self, *args, **kwargs):
        return self.admission.authorize(*args, **kwargs)

    def _live(self, sid):
        return any(s.session == sid for s in self.hub.snapshot())

    def reap(self):
        self.stages = {n: row for n, row in self.stages.items() if self._live(row[0])}
        if self.active is not None and not self._live(self.active[0]):
            self.active = None

    def stage(self, endpoint, *, automatic=False):
        self.reap()
        name = normalize_endpoint(endpoint)
        owner = self.owned.get(name)
        s = next((s for s in self.hub.snapshot() if s.endpoint == name), None)
        if self.admission._selected() is None or owner is None or s is None or self.admission._status(owner, s) != 'ready-for-preflight':
            raise ValueError('authorized, identified, paused GT3 node required')
        if automatic and self.menu_provider is None:
            raise ValueError('native menu observation provider required')
        gate = (FreshStageGate(self.menu_provider, **({} if self.menu_clock is None else {'clock': self.menu_clock}))
                if automatic else None)
        driver = StageDriver(owner, self.node_factory, self.identity_provider, gate=gate)
        sid = self.hub.start_session((name,), driver, expected_tokens=(s.token,))
        self.stages[name] = (sid, driver)
        return sid

    def connect(self, endpoints):
        self.reap()
        names = tuple(normalize_endpoint(n) for n in endpoints)
        selected = self.admission._selected()
        if self.active is not None or selected is None:
            raise ValueError('fresh cohort only; active host cannot be resized')
        if not selected.selected.capabilities.supports_size(len(names)) or len(set(names)) != len(names):
            raise ValueError('2..capacity distinct staged nodes required')
        if any(n not in self.stages or self.stages[n][1].state != 'staged' for n in names):
            raise ValueError('all nodes must be freshly staged')
        sources = tuple(self.stages[n] for n in names)
        for _, d in sources:
            d.node.verify_staged()
        driver = CohortDriver(tuple(d.node for _, d in sources), self.cohort_factory,
                              menu_provider=self.menu_provider, menu_clock=self.menu_clock,
                              result_provider=self.result_provider)
        sid = self.hub.transfer_sessions(sources, driver)
        for n, (_, old) in zip(names, sources):
            old.state = 'transferred'
            del self.stages[n]
        self.active = (sid, driver)
        return sid

    def resume_status(self):
        """Current initial-resume handoff for the active lease, owner thread only.

        No controller input, guest writes or membership permission. An external
        resume before attachment can still fault the existing native guard.
        """
        self.reap()
        if self.active is None:
            return ResumeStatus('no-cohort')
        sid, driver = self.active
        session = self.hub._sessions.get(sid)
        names = () if session is None else session.endpoints
        def unavailable(detail):
            driver.resume_phase = 'unavailable'
            return ResumeStatus('unavailable', sid, names, detail)
        if (self.hub.closed or self.hub.cleanup_failed or self.hub._reset_requested.is_set()
                or self.admission._selected() is None or session is None
                or session.driver is not driver or len(names) != len(driver.nodes)):
            return unavailable('current owned GT3 lease required')
        try:
            def current():
                return (all(self.hub.lease_current(sid, t) for t in session.tokens)
                        and tuple(n.peer for n in driver.nodes) == self.hub._clients(session)
                        and all(n.process.poll() is None and
                                self.identity_provider(n.process.pid) == n.identity
                                for n in driver.nodes))
            if not current():
                return unavailable('cohort ownership changed')
            if driver.state == 'reserved' and driver.resume_phase == 'initializing':
                return ResumeStatus('initializing', sid, names, 'Keep all VMs paused')
            if driver.state != 'resident' or driver.cohort.state != 'resident':
                return unavailable('resident attachment not confirmed')
            phase = driver.observe_resume()
            if not current():
                return unavailable('cohort ownership changed during observation')
        except Exception:
            return unavailable('cohort status unavailable')
        detail = {
            'ready-to-resume': 'Resident host attached; resume all VMs normally',
            'resume-started': 'Initial resume observed; finish resuming remaining VMs',
            'resumed': 'Initial resume observed on all VMs',
            'not-applicable': 'Initial attachment handoff ended by topology change',
            'unavailable': 'Resume readiness not confirmed',
        }.get(phase, 'Keep all VMs paused')
        return ResumeStatus(phase, sid, names, detail)

    def observe_menu(self, session, rows):
        """Classify caller-supplied current samples for the active cohort only.

        Trusted owner-thread diagnostic API. No sampling, caching, or admission.
        Caller must preserve peer order and collect rows with current host status.
        """
        self.reap()
        if self.active is None or self.active[0] != session:
            raise ValueError('current active cohort required')
        sid, driver = self.active
        leased = tuple(s for s in self.hub.snapshot() if s.session == sid)
        if (driver.state != 'resident' or len(leased) != len(driver.nodes)
                or not all(self.hub.lease_current(sid, s.token) for s in leased)):
            raise ValueError('current resident lease required')
        return observe_native(driver.phase_tracker, driver.status, rows)

    def menu_snapshot(self, session):
        """Return only current lease-scoped monitor evidence, never admission."""
        self.reap()
        if self.active is None or self.active[0] != session:
            return MenuSnapshot(None, None, 'no current cohort')
        sid, driver = self.active
        leased = tuple(s for s in self.hub.snapshot() if s.session == sid)
        if (driver.state != 'resident' or len(leased) != len(driver.nodes)
                or not all(self.hub.lease_current(sid, s.token) for s in leased)):
            return MenuSnapshot(None, None, 'lease unavailable')
        if driver.menu_monitor is None:
            return MenuSnapshot(None, None, 'monitor not configured')
        return driver.menu_monitor.snapshot(driver.status)

    def result_candidates(self, session):
        """One-shot diagnostic, current resident frame exchange only.

        Results never authorize membership or signal a completed race.
        """
        from research.gt3.result_observe import sample_result_candidate
        from .gt3_diagnostics import sample_peer_results
        snapshot = self.menu_snapshot(session)
        obs = snapshot.observation
        if (obs is None or obs.transport.phase != 'frame-exchange' or
                obs.menu.phase != 'no-active-page'):
            raise ValueError('fresh resident frame exchange required for result probe')
        sid, driver = self.active
        leased = self.hub._sessions.get(sid)
        if (sid != session or leased is None or leased.driver is not driver or
                not all(self.hub.lease_current(sid, t) for t in leased.tokens)):
            raise ValueError('current resident lease required for result probe')
        rows = sample_peer_results((n.peer for n in driver.nodes), sample_result_candidate)
        if (not all(self.hub.lease_current(sid, t) for t in leased.tokens) or
                self.menu_snapshot(sid).observation is not obs):
            raise ValueError('result probe exceeded current lease or freshness')
        return rows

    def post_frame_audit(self, session):
        """Explicit paused, read-only investigation after PFIS history.

        Native result events and migration are still unqualified. A quiet
        host and drained guest are necessary evidence, not an authorization.
        """
        from research.gt3.resident_transition import observe_boundary
        hub = self.hub
        if hub.closed or hub.cleanup_failed or hub._session_cleanup_uncertain or hub._reset_requested.is_set():
            raise ValueError('hub reset, shutdown or cleanup uncertainty')
        snapshot = self.menu_snapshot(session)
        obs = snapshot.observation
        if (obs is None or obs.transport.phase != 'frame-history'
                or not obs.transport.frame_history or obs.menu.phase == 'unknown'):
            raise ValueError('fresh quiet post-frame observation required')
        sid, driver = self.active
        leased = hub._sessions.get(sid)
        if (sid != session or leased is None or leased.driver is not driver
                or not all(hub.lease_current(sid, t) for t in leased.tokens)):
            raise ValueError('current resident lease required for post-frame audit')
        # The native boundary routine verifies ownership, actual pause,
        # original adapter integrity and two identical native samples.
        boundary = observe_boundary(driver.cohort)
        if (boundary.generation != obs.transport.generation
                or len(boundary.nodes) != len(leased.tokens)
                or hub._reset_requested.is_set() or hub.cleanup_failed or hub._session_cleanup_uncertain
                or not all(hub.lease_current(sid, t) for t in leased.tokens)
                or self.menu_snapshot(sid).observation is not obs):
            raise ValueError('post-frame audit lost lease, generation or freshness')
        return PostFrameAudit(sid, boundary.generation, obs.menu.peers,
                              boundary.host_idle, boundary.guest_drained,
                              tuple(n.watches[2] for n in boundary.nodes),
                              tuple(n.watches[3:] for n in boundary.nodes),
                              tuple((n.pfim[0], n.pfis[0], n.event[0]) for n in boundary.nodes),
                              boundary.reasons, drain_details=boundary.details)

    def post_frame_preview(self, endpoints):
        """Read-only detached candidate; never transfer a lease or swap a host."""
        from research.gt3.post_frame_transition import prepare_post_frame_plan
        if self.active is None:
            raise ValueError('active GT3 session required')
        sid, driver = self.active
        audit = self.post_frame_audit(sid)
        hub = self.hub
        selected = self.admission._selected()
        snapshot = self.menu_snapshot(sid)
        if (selected is None or selected.selected.identity != IDENTITY
                or snapshot.observation is None or not snapshot.observation.menu.all_arcade
                or snapshot.stable_samples < 2 or not audit.host_idle):
            raise ValueError('stable paused Arcade and idle post-frame host required')
        session = hub._sessions[sid]
        existing = dict(zip(session.endpoints, driver.nodes))
        desired = tuple(normalize_endpoint(n) for n in endpoints)
        if (not 2 <= len(desired) <= selected.selected.nodes or len(set(desired)) != len(desired)
                or not set(desired).intersection(existing)
                or desired == tuple(existing)):
            raise ValueError('changed distinct cohort with retained members required')
        tokens = [(sid, t) for t in session.tokens]
        nodes = []
        for name in desired:
            if name in existing:
                nodes.append(existing[name])
                continue
            if name not in self.stages:
                raise ValueError('fresh staged addition required')
            added_sid, stage = self.stages[name]
            lease = hub._sessions.get(added_sid)
            if (stage.state != 'staged' or stage.node is None or lease is None
                    or lease.driver is not stage or lease.endpoints != (name,)
                    or len(lease.tokens) != 1):
                raise ValueError('staged addition lease invalid')
            tokens.append((added_sid, lease.tokens[0]))
            nodes.append(stage.node)
        def current():
            return (not hub.closed and not hub.cleanup_failed and not hub._session_cleanup_uncertain
                    and not hub._reset_requested.is_set()
                    and self.admission._selected() == selected
                    and self.menu_snapshot(sid).observation is snapshot.observation
                    and all(hub.lease_current(s,t) for s,t in tokens))
        if not current():
            raise ValueError('post-frame preview lease changed')
        plan = prepare_post_frame_plan(driver.cohort, nodes)
        if not current() or plan.source_generation != audit.generation:
            raise ValueError('post-frame preview lost lease, freshness or generation')
        return plan

    def post_frame_control(self, endpoints, *, operator_confirmed=False):
        """Separate opt-in native control-plane trial, not a playable resize."""
        from research.gt3.post_frame_transition import rebind_post_frame_control
        if not self.experimental_post_frame_control or operator_confirmed is not True:
            raise ValueError('explicit experimental post-frame control flag and confirmation required')
        desired = tuple(normalize_endpoint(n) for n in endpoints)
        plan = self.post_frame_preview(desired)
        sid, driver = self.active
        session = self.hub._sessions[sid]
        old = dict(zip(session.endpoints, driver.nodes))
        additions = tuple(n for n in desired if n not in old)
        sources = tuple(self.stages[n] for n in additions)
        nodes = tuple(old[n] if n in old else self.stages[n][1].node for n in desired)
        tokens = session.tokens + tuple(self.hub._sessions[s].tokens[0] for s,_ in sources)
        retired = {n: old[n].process for n in old if n not in desired}
        self.queued.abandon('explicit post-frame control trial superseded queue')
        try:
            transition = rebind_post_frame_control(driver.cohort,nodes,operator_confirmed=True,
                                                   expected_plan=plan)
            if tuple(driver.cohort.nodes) != nodes:
                raise RuntimeError('post-frame control host membership mismatch')
            self.hub.commit_cohort_resize(sid,driver,desired,sources,
                                          expected_tokens=tokens,retired_processes=retired)
            driver.nodes = nodes
            driver.resume_phase = 'not-applicable'
            driver.status = driver.cohort.host.status()
            driver.phase_tracker = PhaseTracker()
            if driver.menu_monitor is not None:
                driver.menu_monitor.tracker = driver.phase_tracker
                driver.menu_monitor.invalidate('post-frame control topology replaced; PFIS locked')
            for name,(_,stage) in zip(additions,sources):
                stage.state = 'transferred'
                del self.stages[name]
            return transition
        except BaseException:
            self.stop()
            raise

    def check_membership(self, endpoints, *, operator_confirmed=False):
        """Explicit read-only preflight, never an admission/resize operation."""
        return self.membership_policy.check(endpoints, operator_confirmed=operator_confirmed)

    def queue_resize(self, endpoints, *, operator_confirmed=False):
        """Arm exactly one time-bound, fail-closed member change."""
        return self.queued.arm(endpoints, operator_confirmed=operator_confirmed)

    def service_queue(self):
        """Called after HubManager.tick() by its owner-thread launcher."""
        return self.queued.service()

    def cancel_queue(self):
        return self.queued.cancel()

    @property
    def queue_status(self):
        return self.queued.status

    def resize(self, endpoints, *, operator_confirmed=False):
        """Experimental paused pre-PFIS native resize with one-owner leases.

        A failed native or lease transfer disposes every owned active/staged
        process. This must not be invoked after frame traffic or lost IPC.
        """
        decision = self.check_membership(endpoints, operator_confirmed=operator_confirmed)
        if not decision.eligible:
            raise ValueError('GT3 resize rejected: ' + decision.reason)
        if self.queued._plan is not None:
            self.queued.abandon('manual native resize superseded queue')
        sid, driver = self.active
        old = self.hub._sessions[sid].endpoints
        old_nodes = dict(zip(old, driver.nodes))
        additions = tuple(n for n in decision.desired if n not in old)
        sources = tuple(self.stages[n] for n in additions)
        nodes = tuple(old_nodes[n] if n in old_nodes else self.stages[n][1].node
                      for n in decision.desired)
        retired = {n: old_nodes[n].process for n in old if n not in decision.desired}
        try:
            # Rebind independently checks the native pause, guest mailbox,
            # control history, status block and all fresh staged additions.
            transition = self.native_rebind(driver.cohort, nodes, operator_confirmed=True)
            if tuple(driver.cohort.nodes) != nodes:
                raise RuntimeError('native host did not adopt target members')
            self.hub.commit_cohort_resize(sid, driver, decision.desired, sources,
                                          expected_tokens=decision.tokens,
                                          retired_processes=retired)
            driver.nodes = nodes
            driver.resume_phase = 'not-applicable'
            driver.status = driver.cohort.host.status()
            driver.phase_tracker = PhaseTracker()
            if driver.menu_monitor is not None:
                driver.menu_monitor.tracker = driver.phase_tracker
                driver.menu_monitor.invalidate('native topology replaced')
            for name, (_, stage) in zip(additions, sources):
                stage.state = 'transferred'
                del self.stages[name]
            return transition
        except BaseException:
            # Never continue an uncertain native host or leave a fresh staged
            # guest alive after a partially committed membership operation.
            self.stop()
            raise

    def end_cohort(self):
        """Dispose only the active cohort; retain independently staged nodes."""
        self.queued.abandon('active cohort ended')
        self.reap()
        if self.active is not None:
            if not self.hub.stop_session(self.active[0]):
                self.reap()
                raise RuntimeError('cohort cleanup unconfirmed')
        self.reap()

    def stop(self, endpoint=None):
        self.autostaging.cancel(endpoint)
        self.queued.abandon('staging stopped')
        self.reap()
        if endpoint is None:
            if self.active is not None:
                self.hub.stop_session(self.active[0])
            for sid, _ in tuple(self.stages.values()):
                self.hub.stop_session(sid)
        else:
            name = normalize_endpoint(endpoint)
            if name not in self.stages:
                raise ValueError('only an independent staged node may be stopped alone')
            self.hub.stop_session(self.stages[name][0])
        self.reap()
