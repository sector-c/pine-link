"""Owner-thread staging and fresh-cohort handoff. No running-guest reattachment."""
from .gt3_admission import Gt3Admission
from .gt3_phase import PhaseTracker, observe_native
from .gt3_monitor import MenuMonitor, MenuSnapshot
from .gt3_membership import MembershipPolicy
from .gt3_auto import QueuedMembership
from .gt3_autostage import OwnedAutoStager
from .gt3_race_lifecycle import RaceCycleTracker, RaceCycleStatus
from .discovery import normalize_endpoint
from research.gt3.resident_nodes import ResidentNode, FreshResidentCohort
from research.gt3.lobby_transition import rebind_lobby


class StageDriver:
    def __init__(self, owner, factory, identity_provider):
        self.owner, self.factory = owner, factory
        self.identity_provider = identity_provider
        self.node = None
        self.state = 'reserved'

    def poll(self, clients):
        if self.node is None:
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
        self.phase_tracker = PhaseTracker()
        self.race_tracker = RaceCycleTracker()
        self.result_provider = result_provider
        kwargs = {} if menu_clock is None else {"clock": menu_clock}
        self.menu_monitor = (MenuMonitor(self.phase_tracker, menu_provider, **kwargs)
                             if menu_provider is not None else None)

    def poll(self, clients):
        if tuple(n.peer for n in self.nodes) != tuple(clients):
            raise RuntimeError('cohort transport mismatch')
        if self.state == 'reserved':
            self.status = self.cohort.attach()
            self.state = 'resident'
        else:
            self.status = self.cohort.poll()
        if self.menu_monitor is not None:
            snapshot = self.menu_monitor.poll(clients, self.status)
            results = None
            if self.result_provider is not None and snapshot.observation is not None and snapshot.observation.transport.frame_history:
                try:
                    results = tuple(self.result_provider(peer) for peer in clients)
                except Exception:
                    results = None  # no result claim on missing/corrupt source
            self.race_tracker.update(snapshot, self.status, result_rows=results)
        return True

    def close(self, clients):
        if self.menu_monitor is not None:
            self.menu_monitor.invalidate("cohort ending")
        self.race_tracker.invalidate("cohort ending")
        self.cohort.dispose()
        if self.cohort.state != 'closed' or any(n.process.poll() is None for n in self.nodes):
            raise RuntimeError('cohort disposal unconfirmed')
        self.state = 'disposed'


class Gt3Staging:
    """Explicit per-slot staging leases with one fresh fixed native cohort."""
    def __init__(self, hub, *, node_factory=ResidentNode, cohort_factory=FreshResidentCohort,
                 menu_provider=None, menu_clock=None, result_provider=None,
                 native_rebind=rebind_lobby, **kwargs):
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
        self.queued = QueuedMembership(self, clock=menu_clock) if menu_clock is not None else QueuedMembership(self)
        self.autostage = OwnedAutoStager(self, clock=menu_clock) if menu_clock is not None else OwnedAutoStager(self)

    def authorize(self, *args, **kwargs):
        return self.admission.authorize(*args, **kwargs)

    def _live(self, sid):
        return any(s.session == sid for s in self.hub.snapshot())

    def reap(self):
        self.stages = {n: row for n, row in self.stages.items() if self._live(row[0])}
        if self.active is not None and not self._live(self.active[0]):
            self.active = None

    def stage(self, endpoint):
        self.reap()
        name = normalize_endpoint(endpoint)
        owner = self.owned.get(name)
        s = next((s for s in self.hub.snapshot() if s.endpoint == name), None)
        if self.admission._selected() is None or owner is None or s is None or self.admission._status(owner, s) != 'ready-for-preflight':
            raise ValueError('authorized, identified, paused GT3 node required')
        driver = StageDriver(owner, self.node_factory, self.identity_provider)
        sid = self.hub.start_session((name,), driver, expected_tokens=(s.token,))
        self.stages[name] = (sid, driver)
        return sid

    def connect(self, endpoints):
        self.reap()
        names = tuple(normalize_endpoint(n) for n in endpoints)
        selected = self.admission._selected()
        if self.active is not None or selected is None:
            raise ValueError('fresh cohort only; active host cannot be resized')
        if not 2 <= len(names) <= selected.selected.nodes or len(set(names)) != len(names):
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

    def race_snapshot(self, session):
        """Diagnostics for next race in the SAME cohort; never topology admission."""
        if self.active is None or self.active[0] != session:
            return RaceCycleStatus('unknown', 'no current cohort')
        current = self.menu_snapshot(session)
        if current.observation is None:
            return RaceCycleStatus('unknown', 'current menu/lease evidence expired')
        return self.active[1].race_tracker.status

    def arm_auto_staging(self, endpoints, *, operator_confirmed=False):
        return self.autostage.arm(endpoints, operator_confirmed=operator_confirmed)

    def service_auto_staging(self):
        """Owner-thread, after hub.tick; never launches unknown processes."""
        return self.autostage.service()

    def cancel_auto_staging(self):
        return self.autostage.cancel()

    @property
    def auto_stage_status(self):
        return self.autostage.status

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
            driver.status = driver.cohort.host.status()
            driver.phase_tracker = PhaseTracker()
            driver.race_tracker = RaceCycleTracker()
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
        self.autostage.cancel('staging stopped')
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
