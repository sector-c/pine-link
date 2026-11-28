"""Single-owner persistent hub and independently disposable session leases.

Drivers implement poll(clients) -> bool and close(clients) -> None. Poll must
be bounded, returning False to end a session. Close must confirm cleanup or
raise; a failed cleanup quarantines those endpoints. No automatic admission
or game writes are provided here. All methods run on the hub owner thread.
"""
from collections import deque
from dataclasses import dataclass
import math
import time

from pine_go import Pine, discover
from .discovery import DIR_PREFIX, normalize_endpoint, resolve_endpoint


@dataclass(frozen=True)
class HubEvent:
    kind: str
    endpoint: str = ''
    session: int = 0
    detail: str = ''


@dataclass(frozen=True)
class EndpointState:
    endpoint: str
    info: object = None
    generation: int = 0
    session: int = 0
    quarantined: bool = False
    address: str = ''
    protocol_id: str = ''
    engine: str = ''
    match: str = 'not-checked'
    retry_at: float = 0.0
    discovery_issue: str = ''

    @property
    def state(self):
        if self.quarantined:
            return 'quarantined'
        if self.session:
            return 'leased'
        return 'detected' if self.info is not None else 'offline'


@dataclass
class _Endpoint:
    client: object = None
    info: object = None
    generation: int = 0
    session: int = 0
    quarantined: bool = False
    address: str = ''
    target: object = None
    protocol_id: str = ''
    engine: str = ''
    match: str = 'not-checked'
    retry_at: float = 0.0
    retry_delay: float = 0.0
    discovery_issue: str = ''


@dataclass(frozen=True)
class _Session:
    endpoints: tuple
    driver: object


class HubManager:
    def __init__(self, endpoints=(), *, client_factory=Pine, probe=discover,
                 interval=.5, event_limit=256, retry_initial=0.0, retry_max=8.0,
                 clock=time.monotonic, resolver=resolve_endpoint, registry_provider=None):
        if not math.isfinite(interval) or interval <= 0:
            raise ValueError('positive finite discovery interval required')
        if type(event_limit) is not int or event_limit <= 0:
            raise ValueError('positive event limit required')
        if (not math.isfinite(retry_initial) or not math.isfinite(retry_max)
                or not 0 <= retry_initial <= retry_max or retry_max <= 0):
            raise ValueError('invalid discovery backoff')
        names = tuple(normalize_endpoint(e) for e in endpoints)
        if len(names) > 8 or len(set(names)) != len(names):
            raise ValueError('at most eight distinct local endpoints required')
        self._endpoints = {}
        self._sessions = {}
        self._next_session = 1
        self._events = deque(maxlen=event_limit)
        self._probe = probe
        self._client_factory = client_factory
        self._resolver = resolver
        self._clock = clock
        self._retry_initial = retry_initial
        self._retry_max = retry_max
        self._registry_provider = registry_provider
        self._registry_issues = ()
        self.interval = interval
        self.closed = False
        self.cleanup_failed = False
        try:
            for name in names:
                if name.startswith(DIR_PREFIX):
                    self._endpoints[name] = _Endpoint()
                else:
                    self._endpoints[name] = _Endpoint(client_factory(name), address=name)
        except BaseException:
            for entry in self._endpoints.values():
                if entry.client is not None:
                    entry.client.close()
            raise
        self._emit('hub_started')

    def _emit(self, kind, endpoint='', session=0, detail=''):
        self._events.append(HubEvent(kind, endpoint, session, detail))

    def drain_events(self):
        events = tuple(self._events)
        self._events.clear()
        return events

    def snapshot(self):
        return tuple(EndpointState(name, e.info, e.generation, e.session, e.quarantined,
                                   e.address, e.protocol_id, e.engine, e.match, e.retry_at,
                                   e.discovery_issue)
                     for name, e in self._endpoints.items())

    def _require_open(self):
        if self.closed:
            raise RuntimeError('hub is closed')

    def _issue(self, name, entry, issue):
        if issue != entry.discovery_issue:
            entry.discovery_issue = issue
            self._emit('endpoint_issue' if issue else 'endpoint_issue_cleared', name, detail=issue)

    def _close_client(self, name, entry):
        try:
            if entry.client is not None:
                entry.client.close()
        except Exception as exc:
            entry.quarantined = True
            self.cleanup_failed = True
            self._emit('endpoint_close_failed', name, detail=str(exc))
            return False
        return True

    def _match(self, name, entry, registry):
        profile = registry.entries.get(entry.info[0]) if registry is not None and entry.info else None
        match = ('not-checked' if self._registry_provider is None else
                 'offline' if entry.info is None else
                 'registry-unavailable' if registry is None else
                 'unmatched' if profile is None else
                 'managed-only' if profile.engine == 'gt3-managed-v1' else 'recognized')
        value = (profile.id if profile else '', profile.engine if profile else '', match)
        if value != (entry.protocol_id, entry.engine, entry.match):
            entry.protocol_id, entry.engine, entry.match = value
            self._emit('protocol_match_changed', name, detail=' '.join(value).strip())

    def _discover(self):
        registry = None
        if self._registry_provider is not None:
            try:
                registry = self._registry_provider()
                issues = tuple(registry.issues)
            except Exception as exc:
                registry = None
                issues = (str(exc),)
            if issues != self._registry_issues:
                self._registry_issues = issues
                self._emit('registry_issues', detail='; '.join(issues))
        for name, entry in self._endpoints.items():
            if entry.session or entry.quarantined:
                continue  # exactly one owner of a PINE connection
            if self._clock() < entry.retry_at:
                self._match(name, entry, registry)
                continue
            previous = entry.info
            target = None
            info = None
            issue = ''
            try:
                target = self._resolver(name)
                if target != entry.target:
                    if entry.target is not None and not self._close_client(name, entry):
                        continue
                    if entry.target is not None:
                        previous = None  # a replacement socket is a new observation
                    entry.target = None
                if target is not None:
                    if any(other is not entry and other.target is not None and
                           (other.target.key == target.key or other.target.address == target.address)
                           for other in self._endpoints.values()):
                        issue = 'duplicate local endpoint'
                    else:
                        if entry.client is None or entry.address != target.address:
                            if not self._close_client(name, entry):
                                continue
                            entry.client = self._client_factory(target.address)
                            entry.address = target.address
                        entry.target = target
                        info = self._probe(entry.client)
            except (OSError, EOFError, RuntimeError, ValueError) as exc:
                issue = str(exc)
            if info is None:
                if not self._close_client(name, entry):
                    continue
                entry.target = None
                entry.retry_delay = min(self._retry_max, max(self._retry_initial, entry.retry_delay * 2))
                entry.retry_at = self._clock() + entry.retry_delay
            else:
                entry.retry_delay = entry.retry_at = 0.0
            self._issue(name, entry, issue)
            old_info = entry.info
            entry.info = info
            if info is None and (old_info is not None or previous is not None):
                self._emit('endpoint_offline', name)
            elif info is not None and (previous is None or previous[0] != info[0]):
                entry.generation += 1
                self._emit('endpoint_detected', name, detail=str(info))
            elif info is not None and info != previous:
                self._emit('endpoint_changed', name, detail=str(info))
            self._match(name, entry, registry)

    def start_session(self, endpoints, driver):
        """Explicitly lease detected endpoints to an idle, trusted driver."""
        self._require_open()
        names = tuple(normalize_endpoint(e) for e in endpoints)
        if not names or len(set(names)) != len(names):
            raise ValueError('distinct session endpoints required')
        if not all(callable(getattr(driver, method, None)) for method in ('poll', 'close')):
            raise ValueError('session driver requires poll and close')
        if any(s.driver is driver for s in self._sessions.values()):
            raise ValueError('session driver already active')
        for name in names:
            entry = self._endpoints.get(name)
            if entry is None or entry.info is None or entry.session or entry.quarantined:
                raise ValueError('session endpoint not available: ' + name)
        sid = self._next_session
        self._next_session += 1
        self._sessions[sid] = _Session(names, driver)
        for name in names:
            self._endpoints[name].session = sid
        self._emit('session_started', session=sid)
        return sid

    def _clients(self, session):
        return tuple(self._endpoints[name].client for name in session.endpoints)

    def stop_session(self, sid):
        """Release a lease only after its driver confirms cleanup."""
        self._require_open()
        session = self._sessions.pop(sid)
        error = None
        try:
            session.driver.close(self._clients(session))
        except BaseException as exc:
            error = exc
            self.cleanup_failed = True
        finally:
            for name in session.endpoints:
                entry = self._endpoints[name]
                entry.session = 0
                entry.info = None  # require fresh discovery after every lease
                entry.retry_at = entry.retry_delay = 0.0
                entry.protocol_id = entry.engine = ''
                entry.match = 'not-checked'
                entry.quarantined = error is not None
        if error is not None:
            self._emit('session_cleanup_failed', session=sid, detail=str(error))
            if not isinstance(error, Exception):
                raise error
            return False
        self._emit('session_ended', session=sid)
        return True

    def tick(self):
        self._require_open()
        for sid, session in tuple(self._sessions.items()):
            try:
                keep = session.driver.poll(self._clients(session))
                if type(keep) is not bool:
                    raise ValueError('session poll must return a boolean')
            except Exception as exc:
                self._emit('session_faulted', session=sid, detail=str(exc))
                keep = False
            if not keep:
                self.stop_session(sid)
        self._discover()

    def run(self, shutdown, deadline=float('inf'), on_events=None):
        """Remain alive independently of endpoints or sessions until shutdown."""
        self._require_open()
        try:
            while not shutdown.is_set() and time.monotonic() < deadline:
                self.tick()
                if on_events is not None:
                    on_events(self.drain_events())
                remaining = deadline - time.monotonic()
                if remaining > 0:
                    shutdown.wait(min(self.interval, remaining))
        finally:
            self.close()
            if on_events is not None:
                on_events(self.drain_events())
        return int(self.cleanup_failed)

    def close(self):
        if self.closed:
            return
        for sid in tuple(self._sessions):
            self.stop_session(sid)
        for name, entry in self._endpoints.items():
            try:
                if entry.client is not None:
                    entry.client.close()
            except Exception as exc:
                self.cleanup_failed = True
                self._emit('endpoint_close_failed', name, detail=str(exc))
        self.closed = True
        self._emit('hub_stopped')
