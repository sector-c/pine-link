"""PH-05: explicit owned GT3 cohort admission; no native hot-plug.

All calls on the hub owner thread. The caller launches the disposable
processes and guarantees continuous emulator pause during installation.
"""
from dataclasses import dataclass

from .discovery import normalize_endpoint
from .node import process_identity
from research.gt3.managed_install import ManagedGt3Installation
from research.gt3.hook_transaction import IDENTITY

ENGINE = 'gt3-managed-v1'


@dataclass(frozen=True)
class OwnedNode:
    endpoint: str
    process: object
    identity: object


@dataclass(frozen=True)
class AdmissionState:
    endpoint: str
    state: str
    detail: str = ''


class _Driver:
    def __init__(self, nodes, tokens, factory, identity_provider):
        self.nodes, self.tokens = nodes, tokens
        self.factory, self.identity_provider = factory, identity_provider
        self.installation = None
        self.state = 'reserved'
        self.ready = (False,) * len(nodes)
        self.detail = ''

    def poll(self, clients):
        try:
            if self.installation is None:
                for client, node, token in zip(clients, self.nodes, self.tokens):
                    if (node.process.poll() is not None or
                            self.identity_provider(node.process.pid) != node.identity or
                            client.connection_snapshot() != (token.connection_epoch, node.process.pid) or
                            client.info() != (IDENTITY, 1)):
                        raise RuntimeError('owned paused GT3 preflight changed')
                self.state = 'installing'
                self.installation = self.factory(clients, tuple(n.process for n in self.nodes),
                                                 explicitly_disposable=True)
                status = self.installation.install()
                self.state = 'resident'
            else:
                status = self.installation.poll()
            ready = tuple(status['native_workers_ready'])
            if len(ready) != len(self.nodes) or any(type(v) is not bool for v in ready):
                raise RuntimeError('invalid native worker readiness report')
            self.ready = ready
            return True
        except BaseException as exc:
            self.state = 'faulted'
            self.detail = str(exc)
            raise

    def close(self, clients):
        if self.installation is None:
            if self.state != 'faulted':
                self.state = 'cancelled'
            return
        try:
            self.installation.dispose()
            if (self.installation.state != 'closed' or
                    any(n.process.poll() is None for n in self.nodes)):
                raise RuntimeError('GT3 disposal not confirmed')
        except BaseException as exc:
            self.state = 'faulted'
            self.detail = str(exc)
            raise
        self.state = 'disposed'


class Gt3Admission:
    """Bridge hub selection/leases to the existing managed installer.

    Explicitly arm one fixed cohort. Other nodes may be discovered or
    authorized during a race but are not attached to its resident host.
    """
    def __init__(self, hub, *, factory=ManagedGt3Installation, identity_provider=process_identity):
        self.hub = hub
        self.factory = factory
        self.identity_provider = identity_provider
        self.owned = {}
        self.armed = None
        self.driver = None
        self.session = None
        self.detail = ''

    def authorize(self, endpoint, process, *, explicitly_disposable=False):
        name = normalize_endpoint(endpoint)
        if explicitly_disposable is not True:
            raise ValueError('explicit disposable process ownership required')
        if self.hub.closed or name not in {s.endpoint for s in self.hub.snapshot()}:
            raise ValueError('unknown or closed hub slot')
        if name in self.owned and self.owned[name].process.poll() is None:
            raise ValueError('slot already has a live owned process')
        if not all(callable(getattr(process, n, None)) for n in ('poll', 'terminate', 'wait', 'kill')):
            raise ValueError('owned process handle required')
        identity = self.identity_provider(getattr(process, 'pid', None))
        if identity is None or process.poll() is not None:
            raise ValueError('live owned process identity required')
        if any(n.identity == identity for n in self.owned.values()):
            raise ValueError('duplicate owned process')
        self.owned[name] = OwnedNode(name, process, identity)

    def _selected(self):
        state = self.hub.protocol_snapshot()
        if (state is None or state.blocked or state.selected is None or
                state.selected.identity != IDENTITY or state.selected.engine != ENGINE):
            return None
        return state

    def _status(self, node, snapshot):
        if node.process.poll() is not None or self.identity_provider(node.process.pid) != node.identity:
            return 'exited'
        if snapshot.quarantined or snapshot.discovery_issue:
            return 'faulted'
        if snapshot.info is None:
            return 'waiting-discovery'
        if snapshot.process != node.identity or snapshot.connection_epoch is None:
            return 'ownership-unverified'
        if snapshot.info[0] != IDENTITY or snapshot.protocol_relation != 'selected':
            return 'waiting-protocol'
        if snapshot.session:
            return 'leased'
        return 'ready-for-preflight' if snapshot.info[1] == 1 else 'waiting-pause'

    def snapshot(self):
        result = []
        for s in self.hub.snapshot():
            node = self.owned.get(s.endpoint)
            state, detail = ('unowned', '') if node is None else (self._status(node, s), '')
            if self.driver is not None:
                for i, member in enumerate(self.driver.nodes):
                    if member is node:
                        state = ('worker-ready' if self.driver.state == 'resident' and self.driver.ready[i]
                                 else self.driver.state)
                        detail = self.driver.detail
            result.append(AdmissionState(s.endpoint, state, detail))
        return tuple(result)

    def arm(self, endpoints):
        names = tuple(normalize_endpoint(e) for e in endpoints)
        selection = self._selected()
        if self.hub.closed or selection is None:
            raise ValueError('selected GT3 protocol required')
        if self.armed is not None or self.session is not None or any(s.session for s in self.hub.snapshot()):
            raise ValueError('a cohort is already pending or active')
        if (not selection.selected.capabilities.supports_size(len(names)) or len(set(names)) != len(names)
                or any(name not in self.owned for name in names)):
            raise ValueError('2..capacity distinct authorized slots required')
        self.armed = (selection.generation, tuple(self.owned[n] for n in names))
        self.detail = ''

    def cancel(self):
        self.armed = None
        if self.session is not None:
            sid = self.session
            if any(s.session == sid for s in self.hub.snapshot()):
                self.hub.stop_session(sid)
            self.session = None

    def advance(self):
        """Call after hub.tick(); lease once when the entire armed cohort is ready."""
        if self.session is not None:
            if any(s.session == self.session for s in self.hub.snapshot()):
                return self.session
            self.session = None
        if self.armed is None:
            return None
        generation, nodes = self.armed
        selection = self._selected()
        if (self.hub.closed or selection is None or selection.generation != generation or
                any(self.owned.get(n.endpoint) is not n or n.process.poll() is not None or
                    self.identity_provider(n.process.pid) != n.identity for n in nodes)):
            self.armed = None
            self.detail = 'armed cohort invalidated; explicit rearm required'
            return None
        snapshots = {s.endpoint: s for s in self.hub.snapshot()}
        if not all(self._status(n, snapshots[n.endpoint]) == 'ready-for-preflight' for n in nodes):
            return None
        tokens = tuple(snapshots[n.endpoint].token for n in nodes)
        driver = _Driver(nodes, tokens, self.factory, self.identity_provider)
        self.armed = None  # never automatically retry an uncertain attempt
        self.session = self.hub.start_session(tuple(n.endpoint for n in nodes), driver, expected_tokens=tokens)
        self.driver = driver
        return self.session
