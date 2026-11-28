"""Single-owner persistent hub and independently disposable session leases.

Drivers implement poll(clients) -> bool and close(clients) -> None. Poll must
be bounded, returning False to end a session. Close must confirm cleanup or
raise; a failed cleanup quarantines those endpoints. No automatic admission
or game writes are provided here. All methods run on the hub owner thread.
"""
from collections import deque
from dataclasses import dataclass
import math
import os
import time

from pine_go import Pine, discover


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

    @property
    def state(self):
        if self.quarantined:
            return 'quarantined'
        if self.session:
            return 'leased'
        return 'detected' if self.info is not None else 'offline'


@dataclass
class _Endpoint:
    client: object
    info: object = None
    generation: int = 0
    session: int = 0
    quarantined: bool = False


@dataclass(frozen=True)
class _Session:
    endpoints: tuple
    driver: object


def normalize_endpoint(value):
    value = os.fspath(value)
    if not isinstance(value, str) or not value or '\0' in value:
        raise ValueError('invalid local endpoint')
    if value.isdecimal():
        port = int(value)
        if not 1 <= port <= 65535:
            raise ValueError('invalid local PINE port')
        return str(port)
    return os.path.realpath(value)


class HubManager:
    def __init__(self, endpoints=(), *, client_factory=Pine, probe=discover,
                 interval=.5, event_limit=256):
        if not math.isfinite(interval) or interval <= 0:
            raise ValueError('positive finite discovery interval required')
        if type(event_limit) is not int or event_limit <= 0:
            raise ValueError('positive event limit required')
        names = tuple(normalize_endpoint(e) for e in endpoints)
        if len(names) > 8 or len(set(names)) != len(names):
            raise ValueError('at most eight distinct local endpoints required')
        self._endpoints = {}
        self._sessions = {}
        self._next_session = 1
        self._events = deque(maxlen=event_limit)
        self._probe = probe
        self.interval = interval
        self.closed = False
        self.cleanup_failed = False
        try:
            for name in names:
                self._endpoints[name] = _Endpoint(client_factory(name))
        except BaseException:
            for entry in self._endpoints.values():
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
        return tuple(EndpointState(name, e.info, e.generation, e.session, e.quarantined)
                     for name, e in self._endpoints.items())

    def _require_open(self):
        if self.closed:
            raise RuntimeError('hub is closed')

    def _discover(self):
        for name, entry in self._endpoints.items():
            if entry.session or entry.quarantined:
                continue  # exactly one owner of a PINE connection
            previous = entry.info
            try:
                info = self._probe(entry.client)
                if info is None:
                    entry.client.close()
            except (OSError, EOFError, RuntimeError, ValueError) as exc:
                info = None
                self._emit('endpoint_probe_failed', name, detail=str(exc))
                try:
                    entry.client.close()
                except Exception as close_exc:
                    entry.quarantined = True
                    self.cleanup_failed = True
                    self._emit('endpoint_close_failed', name, detail=str(close_exc))
            if info == previous:
                continue
            entry.info = info
            if info is None:
                self._emit('endpoint_offline', name)
            elif previous is None or previous[0] != info[0]:
                entry.generation += 1
                self._emit('endpoint_detected', name, detail=str(info))
            else:
                self._emit('endpoint_changed', name, detail=str(info))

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
                entry.client.close()
            except Exception as exc:
                self.cleanup_failed = True
                self._emit('endpoint_close_failed', name, detail=str(exc))
        self.closed = True
        self._emit('hub_stopped')
