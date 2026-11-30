"""Explicit process-owned Cobra pair admission for the PH-04B hub.

The owner thread authorizes disposable processes and arms one pair. Discovery
does not arm or write. After admission, the existing Cobra worker is the only
PINE command owner. No hot recovery, dynamic membership or guest hooks.
"""
from dataclasses import dataclass
from pathlib import Path

from arcade_discovery import select_arcade_pair
from arcade_profiles import EX, JP
from pine_sol import Pine
from platforms import get_backend
from research.cobra_continuous_session import Startup
from research.cobra_managed import ManagedDriver, OwnedPair, socket_key
from .arbitration import ProtocolChoice
from .discovery import normalize_endpoint
from .node import process_identity

CHOICES = tuple(ProtocolChoice.from_arcade(p) for p in (EX, JP))


@dataclass(frozen=True)
class OwnedCabinet:
    endpoint: str
    process: object
    identity: object


@dataclass(frozen=True)
class AdmissionState:
    endpoint: str
    state: str
    detail: str = ''


def _transport_matches(client, token, backend):
    """Check the pinned epoch and the backend's required ownership evidence.

    TCP observations alone must never qualify as an owned Cobra lease.
    Linux retains the existing private-socket peer and generation checks.
    """
    if token.process is None or token.connection_epoch is None:
        return False
    if getattr(backend, 'observation_only', False) is True:
        return False
    if getattr(backend, 'full_process_evidence', False) is True:
        return (getattr(token, 'process_owned', False) is True and
                client.connection_process_snapshot() ==
                (token.connection_epoch, token.process, True))
    return client.connection_snapshot() == (token.connection_epoch, token.process.pid)


def _client_backend(client):
    backend = getattr(client, '_backend', None)
    return get_backend() if backend is None else backend


class _LeasedPine(Pine):
    """Existing PINE codec on an already pinned, process-owned connection."""
    def __init__(self, client, pair, token):
        backend = _client_backend(client)
        super().__init__(client.endpoint, backend=backend)
        self.client, self.pair, self.token = client, pair, token
        self.full_evidence = getattr(backend, 'full_process_evidence', False) is True
        self.key = None if self.full_evidence else socket_key(self.endpoint)
        self.armed = False

    def check(self):
        self.pair.check()
        if not self.full_evidence and socket_key(self.endpoint) != self.key:
            raise RuntimeError('leased Cobra socket replaced')
        if (not _transport_matches(self.client, self.token, self._backend) or
                not self.client.connection_is_pinned(self.token.connection_epoch)):
            raise RuntimeError('leased Cobra transport lost')

    def call(self, command):
        self.check()
        return self.client.call(command)


class _CobraDriver(ManagedDriver):
    """Only this driver may enter the hub's dedicated Cobra lease path."""
    def __init__(self, members, evidence, seconds, startup_timeout, identity_provider,
                 *, startup=Startup, relay=None, pair_factory=OwnedPair):
        self.members = tuple(members)
        self.identity_provider = identity_provider
        self.startup_factory = startup
        self.raw_clients = self.wrapped = None
        self.lease_error = ''
        kwargs = {} if relay is None else {'relay': relay}
        processes = tuple(n.process for n in self.members)
        pair = pair_factory(processes)
        if len(pair.processes) != 2 or any(a is not b for a, b in zip(pair.processes, processes)):
            raise ValueError('owned pair factory changed cabinet handles')
        super().__init__(pair, evidence, seconds, startup_timeout, **kwargs)

    def bind(self, names, clients, tokens, selected):
        if self.raw_clients is not None or self.worker is not None:
            raise ValueError('Cobra driver already bound')
        if (tuple(n.endpoint for n in self.members) != tuple(names) or
                len(clients) != 2 or len(tokens) != 2 or selected not in CHOICES):
            raise ValueError('Cobra admission cohort changed')
        for n, client, token in zip(self.members, clients, tokens):
            if (n.process.poll() is not None or token.process != n.identity or
                    self.identity_provider(n.process.pid) != n.identity or
                    not _transport_matches(client, token, _client_backend(client))):
                raise RuntimeError('owned Cobra process or connection changed')
        wrapped = tuple(_LeasedPine(c, self.pair, t) for c, t in zip(clients, tokens))
        info = tuple(c.info() for c in wrapped)
        if any(row[1] != 0 for row in info):
            raise RuntimeError('Cobra requires running cabinets')
        decision = select_arcade_pair(*wrapped, *info)
        if decision is None or decision.profile is None:
            raise RuntimeError(decision.message if decision else 'not a Cobra pair')
        if ProtocolChoice.from_arcade(decision.profile) != selected:
            raise RuntimeError('Cobra fingerprint changed before admission')
        for n, c in zip(self.members, wrapped):
            c.check()
            if self.identity_provider(n.process.pid) != n.identity:
                raise RuntimeError('owned Cobra process changed during preflight')

        def startup_factory(clients):
            startup = self.startup_factory(clients, profile=decision.profile)
            # Reject any native role reversal after the pinned preflight.
            startup.order = decision.order
            return startup

        self.startup = startup_factory
        self.raw_clients, self.wrapped = tuple(clients), wrapped
        self.expected_clients = wrapped

    def poll(self, clients):
        if (self.raw_clients is None or len(clients) != 2 or
                any(a is not b for a, b in zip(clients, self.raw_clients))):
            raise RuntimeError('Cobra lease client binding lost')
        return super().poll(self.wrapped)

    def note_fault(self, error):
        if not self.lease_error:
            self.lease_error = str(error)

    def close(self, clients):
        try:
            super().close(clients)
            if self.worker is None:
                self.state = 'cancelled'
        except BaseException as exc:
            self.note_fault(exc)
            raise

    @property
    def failure(self):
        return self.lease_error or (str(self.error) if self.error is not None else '')


class CobraAdmission:
    """Trusted owner-thread coordinator; caller owns independent disposable VMs.

    authorize/arm are explicit. advance is called after hub.tick(). A selection
    generation change invalidates an armed pair. No retry after a lease attempt.
    """
    def __init__(self, hub, *, identity_provider=process_identity, startup=Startup, relay=None,
                 pair_factory=OwnedPair, process_validator=None):
        self.hub, self.identity_provider = hub, identity_provider
        self.startup, self.relay = startup, relay
        self.pair_factory, self.process_validator = pair_factory, process_validator
        self.owned = {}
        self.armed = None
        self.session = None
        self.driver = None
        self.detail = ''

    def authorize(self, endpoint, process, *, explicitly_disposable=False):
        name = normalize_endpoint(endpoint)
        if explicitly_disposable is not True:
            raise ValueError('explicit disposable process ownership required')
        slots = {s.endpoint: s for s in self.hub.snapshot()}
        if self.hub.closed or name not in slots or slots[name].session or slots[name].quarantined:
            raise ValueError('unavailable hub slot')
        valid = (all(callable(getattr(process, n, None)) for n in ('poll','terminate','wait','kill'))
                 if self.process_validator is None else self.process_validator(name, process) is True)
        if not valid:
            raise ValueError('owned process handle required')
        if name in self.owned and self.owned[name].process.poll() is None:
            raise ValueError('slot already has a live owned process')
        identity = self.identity_provider(getattr(process, 'pid', None))
        if identity is None or process.poll() is not None:
            raise ValueError('live owned process identity required')
        if any(n.identity == identity for n in self.owned.values()):
            raise ValueError('duplicate owned process')
        self.owned[name] = OwnedCabinet(name, process, identity)

    def _selected(self):
        state = self.hub.protocol_snapshot()
        return state if state is not None and not state.blocked and state.selected in CHOICES else None

    def _status(self, node, snapshot):
        if node.process.poll() is not None or self.identity_provider(node.process.pid) != node.identity:
            return 'exited'
        if snapshot.quarantined or snapshot.discovery_issue:
            return 'faulted'
        if snapshot.info is None:
            return 'waiting-discovery'
        if snapshot.process != node.identity or snapshot.connection_epoch is None:
            return 'ownership-unverified'
        if snapshot.protocol_relation != 'selected':
            return 'waiting-protocol'
        if snapshot.session:
            return 'leased'
        return 'ready-for-preflight' if snapshot.vm_state == 'running' else 'waiting-running'

    def snapshot(self):
        result = []
        for s in self.hub.snapshot():
            node = self.owned.get(s.endpoint)
            state, detail = ('unowned', '') if node is None else (self._status(node, s), '')
            if self.driver is not None and any(n is node for n in self.driver.members):
                detail = self.driver.failure
                state = 'faulted' if detail else self.driver.state
            result.append(AdmissionState(s.endpoint, state, detail))
        return tuple(result)

    def arm(self, endpoints, *, evidence, seconds=180, startup_timeout=130):
        names = tuple(normalize_endpoint(n) for n in endpoints)
        selection = self._selected()
        if self.hub.closed or selection is None:
            raise ValueError('selected Cobra fingerprint required')
        if self.armed is not None or self.session is not None or any(s.session for s in self.hub.snapshot()):
            raise ValueError('a cohort is already pending or active')
        if (not selection.selected.capabilities.supports_size(len(names))
                or len(set(names)) != len(names) or any(n not in self.owned for n in names)):
            raise ValueError('two distinct authorized cabinet slots required')
        if (type(seconds) is not int or not 1 <= seconds <= 1800 or
                type(startup_timeout) is not int or not 1 <= startup_timeout <= 300):
            raise ValueError('invalid bounded session duration')
        path = Path(evidence).absolute()
        if path.exists() or path.is_symlink():
            raise ValueError('new evidence directory required')
        self.driver = None
        self.armed = (selection.generation, tuple(self.owned[n] for n in names),
                      path, seconds, startup_timeout)
        self.detail = ''

    def cancel(self):
        self.armed = None
        if self.session is not None:
            sid = self.session
            self.session = None
            if any(s.session == sid for s in self.hub.snapshot()):
                return self.hub.stop_session(sid)
        return True

    def advance(self):
        if self.session is not None:
            if any(s.session == self.session for s in self.hub.snapshot()):
                return self.session
            self.session = None
        if self.armed is None:
            return None
        generation, nodes, evidence, seconds, timeout = self.armed
        selection = self._selected()
        if (self.hub.closed or selection is None or selection.generation != generation or
                any(self.owned.get(n.endpoint) is not n or n.process.poll() is not None or
                    self.identity_provider(n.process.pid) != n.identity for n in nodes)):
            self.armed = None
            self.detail = 'armed pair invalidated; explicit rearm required'
            return None
        snapshots = {s.endpoint: s for s in self.hub.snapshot()}
        if not all(self._status(n, snapshots[n.endpoint]) == 'ready-for-preflight' for n in nodes):
            return None
        tokens = tuple(snapshots[n.endpoint].token for n in nodes)
        self.armed = None
        try:
            evidence.mkdir(mode=0o700)
            driver = _CobraDriver(nodes, evidence, seconds, timeout, self.identity_provider,
                                  startup=self.startup, relay=self.relay, pair_factory=self.pair_factory)
            self.session = self.hub.start_cobra_session(tuple(n.endpoint for n in nodes),
                                                        driver, expected_tokens=tokens)
            self.driver = driver
            return self.session
        except Exception as exc:
            self.detail = str(exc)
            raise
