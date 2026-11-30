"""Explicit native Cobra qualification using the existing owned Windows cohort.

Default qualification is read-only. The relay path is development-only and
requires explicit confirmation; ordinary Windows hubs remain observation-only.
No alternate game engine, game file patches or external process attachment.
"""
import json
from pathlib import Path
import time

from pine_sol import Pine
from platforms.windows_cohort import CohortWindowsBackend, CobraQualificationBackend
from research.cobra_continuous_session import Startup
from research.cobra_managed import OwnedPair
from protocol_registry import scan
from .cobra_admission import CobraAdmission, CHOICES
from .manager import HubManager


class ReadOnlyOwnedPine(Pine):
    """Use only metadata and word reads on the pinned owned connection."""
    def __init__(self, process, backend):
        super().__init__(str(process.port), backend=backend)
        self.process = process
        self.epoch = None

    def open_verified(self):
        if self.epoch is not None:
            raise RuntimeError('read-only probe already connected')
        with self._lock:
            self._connect()
        try:
            observed = self.connection_process_snapshot()
            if observed is None or observed[1:] != (self.process.identity, True):
                raise RuntimeError('read-only probe peer not owned')
            self.pin_connection(observed[0])
            self.epoch = observed[0]
        except BaseException:
            self.close()
            raise

    def check(self):
        if (self.epoch is None or self.process.poll() is not None or
                self.connection_process_snapshot() != (self.epoch, self.process.identity, True) or
                not self.connection_is_pinned(self.epoch)):
            raise RuntimeError('read-only Cobra ownership or pin lost')

    def call(self, command):
        if not (command == bytes((12, 13, 14, 15)) or
                (command and len(command) % 5 == 0 and all(command[i] == 2 for i in range(0, len(command), 5)))):
            raise RuntimeError('read-only Cobra qualification refuses non-read command')
        self.check()
        return super().call(command)


def _cabinet_ports(cohort):
    if (cohort.state != 'running' or len(cohort.plans) != 2 or
            any(plan.data_root is None for plan in cohort.plans)):
        raise ValueError('two owned stock Cobra cabinet plans required')
    return tuple(plan.port for plan in cohort.plans)


def _evidence_directory(cohort, evidence):
    evidence = Path(evidence).resolve()
    if any(evidence == p.profile or p.profile in evidence.parents or
           evidence in p.profile.parents for p in cohort.plans):
        raise ValueError('evidence must be outside all cabinet profiles')
    evidence.mkdir(mode=0o700)
    return evidence


def read_only_check(cohort, shutdown, *, evidence, startup_timeout=130, notify=print):
    ports = _cabinet_ports(cohort)
    evidence = _evidence_directory(cohort, evidence)
    backend = CohortWindowsBackend(cohort, strict_discovery=True)
    processes = tuple(cohort.cabinet_process(port) for port in ports)
    clients = tuple(ReadOnlyOwnedPine(process, backend) for process in processes)

    def health():
        if shutdown.is_set():
            raise KeyboardInterrupt
        for client in clients:
            client.check()

    try:
        for client in clients:
            client.open_verified()
        report = Startup(clients).initialize(startup_timeout, check_only=True, health=health)
        report['processes'] = [{'port': p.port, 'pid': p.pid, 'start_ticks': p.identity.start_ticks}
                               for p in processes]
        (evidence/'readiness.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        notify(f"Read-only Cobra ready: {report['revision']} {report['cabinet_endpoints']}")
        return report
    finally:
        for client in clients:
            client.close()


def relay_check(cohort, shutdown, *, evidence, confirmed=False, seconds=180,
                startup_timeout=130, sessions=1, notify=print, hub_factory=HubManager,
                backend_factory=CobraQualificationBackend, startup=Startup, relay=None):
    """Explicit bounded test of the ordinary Cobra worker on one persistent hub.

    No automatic restart on fault; repeat only after confirmed normal disposal.
    The qualification backend is never available to ordinary hub discovery.
    """
    ports = _cabinet_ports(cohort)
    if confirmed is not True:
        raise ValueError('explicit experimental relay confirmation required')
    if (type(seconds) is not int or not 1 <= seconds <= 1800 or
            type(startup_timeout) is not int or not 1 <= startup_timeout <= 300 or
            type(sessions) is not int or not 1 <= sessions <= 5):
        raise ValueError('invalid qualification duration or session count')
    evidence = _evidence_directory(cohort, evidence)
    backend = backend_factory(cohort, confirmed=True)
    endpoints = tuple(str(port) for port in ports)
    protocol_dir = Path(__file__).resolve().parents[1]/'protocols'
    hub = hub_factory(endpoints, backend=backend, registry_provider=lambda: scan(protocol_dir), interval=.05)
    reports = []

    def tick():
        hub.tick()
        for event in hub.drain_events():
            notify(f'{event.kind.upper()} {event.endpoint} {event.detail}')
        if hub.cleanup_failed:
            raise RuntimeError('hub cleanup unconfirmed; no further admission')

    try:
        for index in range(sessions):
            if shutdown.is_set():
                break
            if index:
                tick()
                if any(n.info is not None or n.session or n.quarantined for n in hub.snapshot()):
                    raise RuntimeError('old cabinet cohort still present; no restart')
                for port in ports:
                    cohort.restart_instance(port, session_detached=True)
                for port in ports:
                    cohort.wait_ready(port, timeout=startup_timeout)
            processes = tuple(cohort.cabinet_process(port) for port in ports)
            admission = CobraAdmission(hub, identity_provider=backend.process_identity,
                startup=startup, relay=relay, process_validator=cohort.validates_cabinet,
                pair_factory=lambda members: OwnedPair(members, disposer=cohort.dispose_pair))
            for name, process in zip(endpoints, processes):
                admission.authorize(name, process, explicitly_disposable=True)
            deadline = time.monotonic() + startup_timeout
            try:
                sid = None
                while not shutdown.is_set() and time.monotonic() < deadline:
                    tick()
                    nodes = hub.snapshot()
                    observed = {n.observed_identity for n in nodes if n.observed_identity is not None}
                    if len(observed) > 1:
                        raise RuntimeError('mixed Cobra revisions; no writes')
                    selection = hub.protocol_snapshot()
                    if (selection.selected in CHOICES and not selection.blocked and
                            all(n.process_owned and n.process == p.identity and n.vm_state == 'running' and
                                n.protocol_relation == 'selected' for n, p in zip(nodes, processes))):
                        admission.arm(endpoints, evidence=evidence/f'session-{index+1}',
                                      seconds=seconds, startup_timeout=startup_timeout)
                        sid = admission.advance()
                        if sid is None:
                            raise RuntimeError('owned Cobra admission not ready')
                        break
                    shutdown.wait(.05)
                if shutdown.is_set():
                    break
                if sid is None:
                    raise RuntimeError('owned Cobra fingerprint discovery timeout')
                while not shutdown.is_set() and any(n.session == sid for n in hub.snapshot()):
                    tick()
                    shutdown.wait(.05)
            finally:
                admission.cancel()
            driver = admission.driver
            if shutdown.is_set():
                break
            if (driver is None or driver.failure or driver.state != 'finished' or driver.exit_codes is None or
                    hub.cleanup_failed or any(n.quarantined for n in hub.snapshot())):
                raise RuntimeError('Cobra qualification failed; no restart: ' +
                                   (driver.failure if driver is not None else 'no driver'))
            reports.append({'session': index+1, 'state': driver.state,
                            'exit_codes': driver.exit_codes,
                            'processes': [{'pid': p.pid, 'start_ticks': p.identity.start_ticks} for p in processes]})
            (evidence/'sessions.json').write_text(json.dumps(reports, indent=2), encoding='utf-8')
            notify(f'Cobra session {index+1} relay completed; inspect gameplay evidence separately')
        return reports
    finally:
        hub.close()
        if hub.cleanup_failed:
            raise RuntimeError('hub cleanup unconfirmed')
