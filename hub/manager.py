"""Single-owner persistent hub and independently disposable session leases.

Drivers implement poll(clients) -> bool and close(clients) -> None. Poll must
be bounded, returning False to end a session. Close must confirm cleanup or
raise; a failed cleanup quarantines those endpoints. No automatic admission
or game writes are provided here. All methods run on the hub owner thread.
"""
from collections import deque
from passive_timing import subsystem as timing_subsystem
from dataclasses import dataclass
import math
import struct
import threading
import time

from pine_sol import Pine, discover
from platforms import get_backend
from arcade_profiles import is_arcade
from .discovery import DIR_PREFIX, normalize_endpoint, resolve_endpoint
from .node import NodeToken, lifecycle, process_identity, is_process_owned
from .arbitration import ProtocolArbiter, ProtocolChoice
from .identification import identify_protocol
from engines.contract import valid_driver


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
    slot: int = 0
    connection_epoch: int | None = None
    process: object = None
    protocol_relation: str = 'unselected'
    observed_identity: tuple | None = None
    identification_issue: str = ''
    process_owned: bool = False

    @property
    def token(self):
        return NodeToken(self.slot, self.generation, self.connection_epoch, self.process, self.process_owned)

    @property
    def lifecycle(self):
        return lifecycle(self.info, self.match, self.session, self.quarantined, self.discovery_issue)

    @property
    def identity_confidence(self):
        return ('process-owned' if self.process_owned else
                'process-observed' if self.process is not None else 'unverified')

    @property
    def vm_state(self):
        return {0: 'running', 1: 'paused'}.get(self.info[1], 'unknown') if self.info else 'offline'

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
    slot: int = 0
    connection_epoch: int | None = None
    process: object = None
    choice: ProtocolChoice | None = None
    protocol_relation: str = 'unselected'
    observed_identity: tuple | None = None
    identification_issue: str = ''
    process_owned: bool = False
    cleanup_pending: bool = False

    def token(self):
        return NodeToken(self.slot, self.generation, self.connection_epoch, self.process, self.process_owned)


@dataclass(frozen=True)
class _Session:
    endpoints: tuple
    driver: object
    tokens: tuple
    cobra: bool = False
    native_monitor: bool = False


class HubManager:
    def __init__(self, endpoints=(), *, client_factory=None, probe=discover,
                 interval=.5, event_limit=256, retry_initial=0.0, retry_max=8.0,
                 clock=time.monotonic, resolver=None, registry_provider=None,
                 slot_ids=None, identity_provider=None, protocol_grace=5.0, backend=None,
                 windows_cobra_qualification=False, reader_qualification=False, beta=False):
        backend = get_backend() if backend is None else backend
        if client_factory is None:
            client_factory = lambda endpoint: Pine(endpoint, backend=backend)
        if resolver is None:
            resolver = backend.resolve_endpoint
        if identity_provider is None:
            identity_provider = backend.process_identity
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
        slots = tuple(range(1, len(names) + 1)) if slot_ids is None else tuple(slot_ids)
        if (len(slots) != len(names) or len(set(slots)) != len(slots)
                or any(type(s) is not int or not 1 <= s <= 8 for s in slots)):
            raise ValueError('invalid logical slot IDs')
        self._backend = backend
        self.beta = beta is True
        self._windows_cobra_qualification = windows_cobra_qualification is True
        self._reader_qualification = reader_qualification is True
        self._reader_attempted_processes = set()
        self._native_gt3_generations = set()  # single-use per HubManager lifetime
        self._identity_provider = identity_provider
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
        self._arbiter = ProtocolArbiter(protocol_grace) if registry_provider is not None else None
        self._reset_requested = threading.Event()
        self._session_cleanup_uncertain = False
        self.interval = interval
        self.closed = False
        self.cleanup_failed = False
        try:
            for name, slot in zip(names, slots):
                if name.startswith(DIR_PREFIX):
                    self._endpoints[name] = _Endpoint(slot=slot)
                else:
                    self._endpoints[name] = _Endpoint(client_factory(name), address=name, slot=slot)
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
                                   e.discovery_issue, e.slot, e.connection_epoch, e.process, e.protocol_relation,
                                   e.observed_identity, e.identification_issue, e.process_owned)
                     for name, e in self._endpoints.items())

    def protocol_snapshot(self):
        return self._arbiter.snapshot() if self._arbiter is not None else None

    def request_protocol_reset(self):
        """Thread-safe request; owner thread performs all cleanup on next tick."""
        self._reset_requested.set()

    def reset_protocol(self):
        """End leases and clear selection only after confirmed cleanup."""
        self._require_open()
        if self._arbiter is None:
            raise RuntimeError('protocol arbitration is not configured')
        for sid in tuple(self._sessions):
            self.stop_session(sid)
        events = self._arbiter.reset(uncertain=self._session_cleanup_uncertain)
        for kind, detail in events:
            self._emit(kind, detail=detail)
        self._relations()
        return not self._arbiter.blocked

    def _relations(self):
        if self._arbiter is None:
            return
        selected = self._arbiter.selected
        for name, entry in self._endpoints.items():
            if entry.quarantined:
                relation = 'quarantined'
            elif entry.info is None:
                relation = 'offline'
            elif entry.choice is None:
                relation = 'unmatched'
            elif self._arbiter.blocked:
                relation = 'switch-blocked'
            elif selected is None:
                relation = ('reset-held' if entry.choice.identity == self._arbiter.suppressed_identity
                            else 'unselected')
            elif entry.choice == selected:
                relation = 'selected'
            elif entry.choice.identity == selected.identity:
                relation = 'profile-changed'
            else:
                relation = 'different-game'
            if relation != entry.protocol_relation:
                entry.protocol_relation = relation
                self._emit('node_protocol_relation', name, detail=relation)

    def _arbitrate(self):
        if self._arbiter is None:
            return
        entries = tuple(self._endpoints.values())
        present = {e.observed_identity for e in entries if e.observed_identity is not None
                   and e.info is not None and not e.quarantined}
        candidates = [(e.slot, e.choice) for e in entries if e.choice is not None
                      and e.info is not None and e.info[1] in (0, 1)
                      and not e.quarantined and not e.discovery_issue]
        for kind, detail in self._arbiter.update(candidates, present, busy=bool(self._sessions),
                        uncertain=self._session_cleanup_uncertain, now=self._clock()):
            self._emit(kind, detail=detail)
        self._relations()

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

    def _match(self, name, entry, result):
        entry.observed_identity = result.identity
        entry.choice = result.choice
        if entry.identification_issue != result.issue:
            entry.identification_issue = result.issue
            self._emit('identification_issue' if result.issue else 'identification_issue_cleared',
                       name, detail=result.issue)
        choice = result.choice
        value = (choice.id if choice else '', choice.engine if choice else '', result.match)
        if value != (entry.protocol_id, entry.engine, entry.match):
            entry.protocol_id, entry.engine, entry.match = value
            self._emit('protocol_match_changed', name, detail=' '.join(value).strip())

    def _transport_identity(self, entry):
        if getattr(self._backend, 'full_process_evidence', False) is True:
            method = getattr(entry.client, 'connection_process_snapshot', None)
            if not callable(method):
                raise RuntimeError('full process evidence required')
            observed = method()
            if observed is None:
                return None, None, False
            epoch, identity, owned = observed
            return epoch, identity, (owned is True and identity is not None and
                                     is_process_owned(self._backend, identity))
        method = getattr(entry.client, 'connection_snapshot', None)
        observed = method() if callable(method) else None
        if observed is None:
            return None, None, False
        epoch, pid = observed
        identity = self._identity_provider(pid) if pid is not None else None
        return epoch, identity, is_process_owned(self._backend, identity)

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
                continue
            previous = entry.info
            target = None
            info = None
            issue = ''
            epoch = process = None
            owned = False
            result = None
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
                        if info is not None:
                            result = identify_protocol(entry.client, info, registry,
                                                       enabled=self._arbiter is not None, beta=self.beta)
                            epoch, process, owned = self._transport_identity(entry)
                            if (getattr(self._backend, 'requires_owned_evidence', False) is True
                                    and (epoch is None or process is None or not owned)):
                                raise RuntimeError('owned transport evidence lost during identification')
                            if callable(getattr(entry.client, 'connection_snapshot', None)) and epoch is None:
                                raise RuntimeError('transport lost during identification')
                            if process is not None and any(
                                    other is not entry and other.process == process
                                    for other in self._endpoints.values()):
                                issue = 'duplicate local process'
                                info = None
                            elif (entry.connection_epoch != epoch or entry.process != process
                                  or entry.process_owned != owned):
                                previous = None
            except (OSError, EOFError, RuntimeError, ValueError, struct.error) as exc:
                info = None
                issue = str(exc)
            if info is None:
                if not self._close_client(name, entry):
                    continue
                entry.target = None
                entry.retry_delay = min(self._retry_max, max(self._retry_initial, entry.retry_delay * 2))
                entry.retry_at = self._clock() + entry.retry_delay
            else:
                entry.retry_delay = entry.retry_at = 0.0
            if info is None:
                result = identify_protocol(entry.client, None, registry,
                                           enabled=self._arbiter is not None, beta=self.beta)
            old_identity = entry.observed_identity
            self._issue(name, entry, issue)
            old_info = entry.info
            old_process = entry.process
            old_owned = entry.process_owned
            entry.connection_epoch = epoch if info is not None else None
            entry.process = process if info is not None else None
            entry.process_owned = owned if info is not None else False
            if old_process != entry.process or old_owned != entry.process_owned:
                self._emit('process_identity_changed', name, detail=(f'pid={entry.process.pid} start={entry.process.start_ticks}'
                                   if entry.process is not None else 'unavailable') +
                           (' owned' if entry.process_owned else ''))
            entry.info = info
            if info is None and (old_info is not None or previous is not None):
                self._emit('endpoint_offline', name)
            elif info is not None and (previous is None or previous[0] != info[0]
                                       or old_identity != result.identity
                                       or (previous[1] not in (0, 1)) != (info[1] not in (0, 1))):
                entry.generation += 1
                self._emit('endpoint_detected', name, detail=str(info))
            elif info is not None and info != previous:
                self._emit('endpoint_changed', name, detail=str(info))
            self._match(name, entry, result)

    def start_session(self, endpoints, driver, *, expected_tokens=None):
        """Explicitly lease detected retail endpoints to an idle, trusted driver."""
        return self._start_session(endpoints, driver, expected_tokens=expected_tokens)

    def start_retail_session(self, endpoints, driver, *, expected_tokens):
        """Hub-owned automatic pair for the two established retail ring engines.

        This is the same memory-write contract the ports launcher already
        uses on Windows (pine_link.py 28011 28012), but on hub-pinned
        connections with captured node tokens. It is admitted on the Windows
        observation-only backend only for these engines and only through
        RetailPairDriver; generic start_session stays refused there.
        """
        from .legacy_auto import RetailPairDriver, RETAIL_ENGINES
        if type(driver) is not RetailPairDriver or expected_tokens is None:
            raise ValueError('explicit retail pair driver and tokens required')
        from .legacy_auto import BetaRRVRelay
        from engines.system246_ilsock_relay import ENGINE, IDENTITY
        if (self.beta and type(driver.engine) is BetaRRVRelay and
                driver.profile.engine == ENGINE and driver.profile.identity == IDENTITY):
            return self._start_session(endpoints, driver, expected_tokens=expected_tokens, retail=True,
                                       rrv=True)
        if getattr(driver.profile, 'engine', None) not in RETAIL_ENGINES:
            raise ValueError('established retail ring engine required')
        return self._start_session(endpoints, driver, expected_tokens=expected_tokens, retail=True)

    def start_cobra_session(self, endpoints, driver, *, expected_tokens):
        """Narrow opt-in owned Cobra admission; never a generic arcade bypass."""
        from .cobra_admission import _CobraDriver
        if type(driver) is not _CobraDriver:
            raise ValueError('explicit Cobra admission driver required')
        if expected_tokens is None:
            raise ValueError('Cobra admission requires captured node tokens')
        return self._start_session(endpoints, driver, expected_tokens=expected_tokens, cobra=True)

    def start_direct_cobra_session(self, endpoints, driver, *, expected_tokens):
        """Narrow non-owning EX admission; never a generic arcade bypass."""
        from .cobra_direct import DirectCobraDriver, supported, windows_supported
        from adapters.cobra.windows_session import WindowsStore
        if type(driver) is not DirectCobraDriver or expected_tokens is None:
            raise ValueError('explicit direct Cobra driver and tokens required')
        windows = (self._windows_cobra_qualification and windows_supported(self._backend)
                   and type(driver.windows_store) is WindowsStore)
        if not windows and (driver.windows_store is not None or not supported(self._backend)):
            raise ValueError('verified local Unix or explicit Windows Cobra qualification required')
        return self._start_session(endpoints, driver, expected_tokens=expected_tokens,
                                   cobra=True, direct_windows=windows)

    def start_reader_session(self, endpoint, driver, *, expected_token):
        """Restricted reader-only handoff of an existing, fingerprinted PINE client.

        This is NOT generic writable arcade admission. The reader is explicitly
        opted in, selected, identity-pinned and limited to the reviewed adapter.
        """
        from reader_permissions import authorized_reader
        from .reader_lease import HubReaderDriver
        self._require_open()
        if not self._reader_qualification or type(driver) is not HubReaderDriver:
            raise ValueError('explicit hub reader qualification driver required')
        name = normalize_endpoint(endpoint)
        entry = self._endpoints.get(name)
        selected = self._arbiter.selected if self._arbiter is not None else None
        spec = authorized_reader(selected)
        if (entry is None or selected is None or self._arbiter.blocked or
                self._session_cleanup_uncertain or spec is None or
                entry.info is None or entry.info[1] not in (0, 1) or
                entry.choice != selected or entry.protocol_relation != 'selected' or
                entry.observed_identity != selected.identity or
                entry.match != spec.discovery_match or entry.engine != spec.engine or
                entry.session or entry.quarantined or entry.discovery_issue or
                entry.connection_epoch is None or entry.process is None or
                entry.token() != expected_token or
                driver.session.endpoint != name or driver.session.token != expected_token or
                driver.session.protocol_id != selected.id or
                driver.session.adapter_id != spec.adapter or
                driver.windows != (getattr(self._backend, 'full_process_evidence', False) is True)):
            raise ValueError('reader endpoint generation or permission not qualified')
        if self._transport_identity(entry) != (
                expected_token.connection_epoch, expected_token.process, expected_token.process_owned):
            raise RuntimeError('reader peer generation changed before lease')
        # A socket epoch and hub rediscovery generation are NOT guest boot
        # evidence. Keep the writer fenced until a verified different process.
        if expected_token.process in self._reader_attempted_processes:
            raise RuntimeError('reader restart required: emulator process already leased')
        sid = self._start_session((name,), driver, expected_tokens=(expected_token,),
                                  reader_mode=True)
        self._reader_attempted_processes.add(expected_token.process)
        return sid

    def start_cobra_reader_pair_session(self, driver):
        """Promote two already-authenticated reader leases without reconnecting.

        Exact reviewed C1231LR+direct-Cobra implementation only. No new
        writer or arbitrary arcade endpoint is admitted by this handoff.
        Windows EX requires a separate explicit dual-reader qualification,
        verified Windows TCP generations and the original one-time arm store.
        """
        from .cobra_reader_pair import CobraReaderPairDriver
        from .cobra_direct import DirectCobraDriver, supported, windows_supported
        from adapters.cobra.windows_session import WindowsStore
        from .reader_lease import HubReaderDriver
        from reader_permissions import authorized_reader
        self._require_open()
        windows = (self._windows_cobra_qualification and
                   windows_supported(self._backend) and
                   type(driver.link.windows_store) is WindowsStore)
        linux = supported(self._backend) and driver.link.windows_store is None
        selected = self._arbiter.selected if self._arbiter is not None else None
        if (not self._reader_qualification or type(driver) is not CobraReaderPairDriver
                or type(driver.link) is not DirectCobraDriver
                or not (linux or windows)
                or selected is None or selected.id not in (('cobra.ex',) if windows else ('cobra.ex', 'cobra.jp'))
                or self._arbiter.blocked or self._session_cleanup_uncertain
                or self._reset_requested.is_set()):
            raise ValueError('verified dual-reader Cobra admission required')
        spec = authorized_reader(selected)
        if spec is None or len(driver.sessions) != 2:
            raise ValueError('Cobra pair requires authorized C1231LR readers')
        sources, names, tokens = [], [], []
        for reader_session, owner in zip(driver.sessions, driver.readers):
            sid = reader_session.lease_sid
            lease = self._sessions.get(sid)
            entry = self._endpoints.get(reader_session.endpoint)
            if (type(owner) is not HubReaderDriver or
                    lease is None or lease.driver is not owner
                    or len(lease.endpoints) != 1 or lease.endpoints[0] != reader_session.endpoint
                    or lease.cobra or lease.native_monitor
                    or entry is None or entry.session != sid
                    or entry.choice != selected or entry.protocol_relation != 'selected'
                    or entry.observed_identity != selected.identity
                    or entry.info is None or entry.info[1] != 0
                    or entry.match != spec.discovery_match or entry.engine != spec.engine
                    or entry.quarantined or entry.discovery_issue
                    or entry.process_owned
                    or entry.token() != reader_session.token
                    or reader_session.protocol_id != selected.id
                    or reader_session.adapter_id != spec.adapter
                    or reader_session.lease_driver is not owner
                    or owner.client is not entry.client
                    or owner.windows is not windows
                    or (windows and (not entry.address.isdecimal() or entry.target is None
                                     or entry.target.key != ('tcp', int(entry.address))
                                     or reader_session.token.process is None
                                     or reader_session.token.process.boot_id != 'windows-filetime'))
                    or owner.token != entry.token()
                    or not owner.handshake.is_set() or owner.done.is_set()
                    or owner.error is not None or reader_session.reader.poll() is not None
                    or not self.lease_current(sid, reader_session.token)):
                raise RuntimeError('reader lease not independently authenticated')
            sources.append((sid, owner))
            names.append(lease.endpoints[0])
            tokens.append(lease.tokens[0])
        if len(set(names)) != 2 or len({t.process for t in tokens}) != 2:
            raise ValueError('distinct qualified Cobra process generations required')
        if any(name for name in self._endpoints if
               self._endpoints[name].protocol_relation == 'selected' and
               name not in names):
            raise ValueError('extra Cobra cabinet makes dual-reader pair ambiguous')
        # DirectPeer.bind rechecks original roles and process generations;
        # it does not arm guest writes. Existing reader workers continue
        # using the exact same serialized Pine.call transports.
        driver.link.bind(tuple(names), driver.clients, tuple(tokens), selected)
        try:
            sid = self.transfer_sessions(tuple(sources), driver)
        except BaseException:
            # The reader leases are still active if transfer failed. Release
            # link-only process watches without stopping their writer workers.
            try:
                driver.link.close(driver.clients)
            except BaseException:
                self._session_cleanup_uncertain = True
            raise
        transferred = self._sessions[sid]
        self._sessions[sid] = _Session(
            transferred.endpoints, transferred.driver, transferred.tokens, cobra=True)
        return sid

    def _direct_gt3_entry(self, endpoint, expected_token):
        """Pinned non-owned original GT3 Unix endpoint; no installation authority."""
        from platforms.linux import LinuxBackend
        from research.gt3.observe_stock import EXPECTED_IDENTITY
        self._require_open()
        name = normalize_endpoint(endpoint)
        if type(self._backend) is not LinuxBackend or getattr(self._backend, 'observation_only', False):
            raise ValueError('native GT3 observation requires local Linux Unix PINE')
        selected = self._arbiter.selected if self._arbiter is not None else None
        if (selected is None or self._arbiter.blocked or self._session_cleanup_uncertain
                or selected.identity != EXPECTED_IDENTITY
                or selected.engine != 'gt3-managed-v1'):
            raise ValueError('original GT3 protocol not selected')
        entry = self._endpoints.get(name)
        if (entry is None or entry.choice != selected or entry.info is None
                or entry.info[0] != EXPECTED_IDENTITY or entry.info[1] not in (0, 1)
                or entry.session or entry.quarantined or entry.discovery_issue
                or entry.process_owned or entry.client is None or entry.target is None
                or entry.target.key[0] != 'unix'):
            raise ValueError('GT3 node unavailable, leased or not independently verified')
        token = entry.token()
        if (expected_token is None or expected_token != token
                or token.connection_epoch is None or token.process is None
                or self._transport_identity(entry) !=
                    (token.connection_epoch, token.process, False)
                or self._resolver(name) != entry.target):
            raise RuntimeError('stale GT3 process or PINE socket evidence')
        return name, entry, token

    def observe_gt3_direct(self, endpoint, *, expected_token):
        """Read-only borrow; hub retains sole PINE client ownership."""
        from research.gt3.direct_attachment import observe_discovered
        name, entry, token = self._direct_gt3_entry(endpoint, expected_token)
        return observe_discovered(entry.client, entry.address, self._backend,
                                  epoch=token.connection_epoch, process=token.process,
                                  socket_key=entry.target.key[1:])

    def observe_gt3_link_stage(self, endpoint, *, expected_token):
        """Read original EE/SIF startup state using hub-owned PINE.

        This never verifies an IOP replacement or grants installation authority.
        """
        from research.gt3.link_stage import observe_discovered_stage
        _, entry, token = self._direct_gt3_entry(endpoint, expected_token)
        return observe_discovered_stage(
            entry.client, entry.address, self._backend,
            epoch=token.connection_epoch, process=token.process,
            socket_key=entry.target.key[1:])

    def start_gt3_native_monitor(self, endpoint, driver, *, expected_token):
        """Opt-in observational lease for an *externally installed* resident.

        No guest allocation, writes, callbacks, VM control or installation are
        performed. The caller supplies a separately audited native evidence
        sampler; this call never grants a writable session.
        """
        from adapters.gt3.native_session import NativeLifecycleDriver
        if type(driver) is not NativeLifecycleDriver:
            raise ValueError('exact native GT3 observation driver required')
        name, entry, token = self._direct_gt3_entry(endpoint, expected_token)
        if entry.info[1] != 0 or self._reset_requested.is_set():
            raise ValueError('running original guest without pending reset required')
        generation = driver.guard.generation
        if generation in self._native_gt3_generations:
            raise RuntimeError('native callback generation already attempted by this hub')
        # Burn the generation even if binding or first read fails; no silent replay.
        self._native_gt3_generations.add(generation)
        sid = self._start_session((name,), driver, expected_tokens=(token,),
                                  native_monitor=True)
        try:
            driver.bind(entry.client, entry.address, self._backend, token,
                        entry.target.key[1:])
        except BaseException:
            self.stop_session(sid)
            raise
        return sid

    def _start_session(self, endpoints, driver, *, expected_tokens=None, cobra=False, direct_windows=False,
                       reader_mode=False, native_monitor=False, retail=False, rrv=False):
        from adapters.gt3.native_session import NativeLifecycleDriver
        if (type(driver) is NativeLifecycleDriver) != (native_monitor is True):
            raise ValueError('native GT3 driver requires explicit observation-only admission')
        if native_monitor and (cobra or reader_mode or direct_windows):
            raise ValueError('native GT3 monitoring cannot combine other admission types')
        self._require_open()
        names = tuple(normalize_endpoint(e) for e in endpoints)
        if not names or len(set(names)) != len(names):
            raise ValueError('distinct session endpoints required')
        if not valid_driver(driver):
            raise ValueError('session driver requires poll and close')
        if any(s.driver is driver for s in self._sessions.values()):
            raise ValueError('session driver already active')
        for name in names:
            entry = self._endpoints.get(name)
            if (entry is None or entry.info is None or entry.session or entry.quarantined
                    or entry.discovery_issue or entry.info[1] not in (0, 1)):
                raise ValueError('session endpoint not available: ' + name)
        if self._arbiter is not None:
            selected = self._arbiter.selected
            if selected is None or self._arbiter.blocked or self._session_cleanup_uncertain:
                raise ValueError('no available selected protocol')
            if any(self._endpoints[name].choice != selected for name in names):
                raise ValueError('endpoint does not match selected protocol')
            if sum(len(s.endpoints) for s in self._sessions.values()) + len(names) > selected.nodes:
                raise ValueError('selected protocol capacity exceeded')
        if getattr(self._backend, 'observation_only', False) is True and not (direct_windows or reader_mode or retail):
            raise RuntimeError('qualification backend is observation-only')
        if retail and (cobra or reader_mode or direct_windows or native_monitor or len(names) != 2):
            raise ValueError('retail admission is an exact two-node pair only')
        if (retail and getattr(self._backend, 'observation_only', False) is True and
                any(self._endpoints[n].token().connection_epoch is None or
                    self._endpoints[n].token().process is None for n in names)):
            raise RuntimeError('retail pair requires pinned, corroborated peer processes')
        if getattr(self._backend, 'cobra_qualification_only', False) is True and not cobra:
            raise RuntimeError('Cobra qualification backend refuses generic admission')
        tokens = tuple(self._endpoints[name].token() for name in names)
        if (getattr(self._backend, 'cobra_qualification_only', False) is True and
                any(not token.process_owned for token in tokens)):
            raise RuntimeError('Cobra qualification requires owned process generations')
        if direct_windows and (not cobra or any(t.process_owned for t in tokens)):
            raise ValueError('Windows direct qualification requires non-owned Cobra peers')
        if expected_tokens is not None and tuple(expected_tokens) != tokens:
            raise ValueError('stale node generation')
        if any(t.process_owned and not is_process_owned(self._backend, t.process) for t in tokens):
            raise RuntimeError('owned process generation lost')
        arcade = tuple(is_arcade(self._endpoints[name].info) for name in names)
        if cobra:
            if (self._arbiter is None or self._arbiter.selected is None or
                    not self._arbiter.selected.observation_only or len(names) != 2 or not all(arcade)
                    or any(t.connection_epoch is None or t.process is None for t in tokens)):
                raise ValueError('selected owned Cobra pair required')
        elif rrv:
            if (self._arbiter is None or not all(arcade) or selected.identity != driver.profile.identity
                    or any(t.connection_epoch is None or t.process is None for t in tokens)):
                raise ValueError('RRV requires matching pinned cabinet processes')
        elif any(arcade) and not reader_mode:
            raise ValueError('arcade observation-only; use explicit arcade admission')
        pinned = []
        try:
            for name, token in zip(names, tokens):
                entry = self._endpoints[name]
                if token.connection_epoch is not None:
                    if self._transport_identity(entry) != (token.connection_epoch, token.process, token.process_owned):
                        raise RuntimeError('stale transport identity')
                    entry.client.pin_connection(token.connection_epoch)
                    pinned.append((entry, token.connection_epoch))
            if cobra:
                driver.bind(names, tuple(self._endpoints[n].client for n in names),
                            tokens, self._arbiter.selected)
            if reader_mode:
                driver.bind(self._endpoints[names[0]].client, tokens[0])
        except BaseException:
            for entry, epoch in reversed(pinned):
                entry.client.unpin_connection(epoch)
            raise
        sid = self._next_session
        self._next_session += 1
        self._sessions[sid] = _Session(names, driver, tokens, cobra, native_monitor)
        for name in names:
            self._endpoints[name].session = sid
        self._emit('session_started', session=sid)
        return sid

    def transfer_sessions(self, sources, driver):
        """Trusted owner-thread handoff of intact leases; no cleanup or reconnect.

        sources is an ordered iterable of (session ID, current driver) pairs.
        The caller must construct the destination without guest side effects,
        and ensure it assumes all cleanup obligations. This is not a hot join.
        """
        self._require_open()
        sources = tuple(sources)
        ids = tuple(sid for sid, _ in sources)
        if len(ids) < 2 or len(set(ids)) != len(ids):
            raise ValueError('distinct source leases required')
        if not valid_driver(driver):
            raise ValueError('destination driver requires poll and close')
        if any(s.driver is driver for s in self._sessions.values()):
            raise ValueError('destination already active')
        if self._reset_requested.is_set() or self._session_cleanup_uncertain:
            raise RuntimeError('reset or uncertain cleanup prevents transfer')
        sessions = []
        for sid, old in sources:
            s = self._sessions.get(sid)
            if s is None or s.driver is not old or len(s.tokens) != 1 or s.cobra or s.native_monitor:
                raise ValueError('source must be a current single-node lease')
            if not all(self.lease_current(sid, t) for t in s.tokens):
                raise RuntimeError('source lease generation lost')
            sessions.append(s)
        names = tuple(s.endpoints[0] for s in sessions)
        tokens = tuple(s.tokens[0] for s in sessions)
        if len(set(names)) != len(names) or any(t.connection_epoch is None for t in tokens):
            raise ValueError('distinct pinned source connections required')
        if self._arbiter is None or self._arbiter.blocked or self._arbiter.selected is None:
            raise RuntimeError('selected protocol required')
        if any(self._endpoints[n].choice != self._arbiter.selected for n in names):
            raise RuntimeError('source protocol mismatch')
        sid = self._next_session
        self._next_session += 1
        for old in ids:
            del self._sessions[old]
        self._sessions[sid] = _Session(names, driver, tokens)
        for name in names:
            self._endpoints[name].session = sid
        self._emit('sessions_transferred', session=sid, detail=','.join(map(str, ids)))
        return sid

    def commit_cohort_resize(self, sid, driver, endpoints, staged_sources,
                             *, expected_tokens, retired_processes):
        """Trusted owner-thread transfer AFTER verified native resident transition.

        Retired guest processes must already be gone. The caller assumes all
        cleanup duties for transferred staged nodes. This is not a native
        topology operation and MUST NOT run without a completed resident swap.
        """
        self._require_open()
        if self._reset_requested.is_set() or self._session_cleanup_uncertain or self.cleanup_failed:
            raise RuntimeError('reset or uncertain cleanup prevents membership transfer')
        session = self._sessions.get(sid)
        if session is None or session.driver is not driver or session.native_monitor:
            raise RuntimeError('active cohort lease changed')
        names = tuple(normalize_endpoint(e) for e in endpoints)
        old = session.endpoints
        added = set(names) - set(old)
        retired = set(old) - set(names)
        sources = tuple(staged_sources)
        if (len(names) < 2 or len(names) > 8 or len(set(names)) != len(names)
                or names == old or not set(names).intersection(old)
                or len(sources) != len(added) or set(retired_processes) != retired):
            raise ValueError('invalid owned membership transfer')
        selected = self._arbiter.selected if self._arbiter is not None else None
        if (selected is None or self._arbiter.blocked or len(names) > selected.nodes
                or selected.engine != 'gt3-managed-v1'):
            raise RuntimeError('selected managed GT3 profile required')
        if any(self._endpoints[n].choice != selected for n in names):
            raise RuntimeError('transferred node protocol differs')
        if tuple(expected_tokens[:len(old)]) != session.tokens:
            raise RuntimeError('stale cohort authorization tokens')
        old_tokens = dict(zip(old, session.tokens))
        for name in set(old) - retired:
            if not self.lease_current(sid, old_tokens[name]):
                raise RuntimeError('retained resident generation changed')
        for name in retired:
            process = retired_processes[name]
            token = old_tokens[name]
            if (token.process is None or getattr(process, 'pid', None) != token.process.pid
                    or process.poll() is None):
                raise RuntimeError('retired owned emulator still alive or mismatched')
        source_map = {}
        for source_sid, source_driver in sources:
            source = self._sessions.get(source_sid)
            if (source_sid == sid or source is None or source.driver is not source_driver
                    or len(source.endpoints) != 1 or len(source.tokens) != 1
                    or source.native_monitor):
                raise RuntimeError('staged source lease changed')
            name = source.endpoints[0]
            if name not in added or name in source_map or not self.lease_current(source_sid, source.tokens[0]):
                raise RuntimeError('staged source generation changed')
            source_map[name] = source
        if set(source_map) != added:
            raise RuntimeError('missing staged source')
        tokens = tuple(old_tokens[n] if n in old_tokens else source_map[n].tokens[0] for n in names)
        if (tuple(expected_tokens[len(old):]) != tuple(source_map[n].tokens[0] for n in names if n in added)
                or any(t.connection_epoch is None for t in tokens)):
            raise RuntimeError('stale added authorization tokens')
        # No PINE memory writes. Retired processes were confirmed dead above.
        # Failure to close/unpin blocks future sessions and must trigger caller
        # disposal of every remaining instrumented guest.
        for name in retired:
            entry, token = self._endpoints[name], old_tokens[name]
            try:
                entry.client.close()
                entry.client.unpin_connection(token.connection_epoch)
            except Exception as exc:
                entry.quarantined = True
                self._session_cleanup_uncertain = self.cleanup_failed = True
                self._emit('endpoint_close_failed', name, session=sid, detail=str(exc))
                raise RuntimeError('retired endpoint release unconfirmed') from exc
            entry.session = 0
            entry.info = None
            entry.process = entry.connection_epoch = None
            entry.process_owned = False
            entry.target = None
            entry.protocol_id = entry.engine = ''
            entry.choice = None
            entry.match = 'not-checked'
        for source_sid, _ in sources:
            del self._sessions[source_sid]
        self._sessions[sid] = _Session(names, driver, tokens)
        for name in added:
            self._endpoints[name].session = sid
        self._emit('cohort_membership_transferred', session=sid, detail=','.join(names))
        return tokens

    @timing_subsystem('hub')
    def lease_current(self, sid, token):
        session = self._sessions.get(sid)
        if session is None or token not in session.tokens:
            return False
        entry = self._endpoints[session.endpoints[session.tokens.index(token)]]
        return (entry.session == sid and entry.token() == token and
                (not token.process_owned or is_process_owned(self._backend, token.process)) and
                (token.connection_epoch is None or self._transport_identity(entry) ==
                 (token.connection_epoch, token.process, token.process_owned)))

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
            for name, token in zip(session.endpoints, session.tokens):
                entry = self._endpoints[name]
                if token.connection_epoch is not None:
                    if error is not None and getattr(session.driver, 'unquiesced', False):
                        entry.cleanup_pending = True
                    else:
                        try:
                            entry.client.close()
                            entry.client.unpin_connection(token.connection_epoch)
                        except Exception as exc:
                            error = error or exc
                            self.cleanup_failed = True
                entry.connection_epoch = None
                entry.process = None
                entry.process_owned = False
                entry.session = 0
                entry.info = None  # require fresh discovery after every lease
                entry.retry_at = entry.retry_delay = 0.0
                entry.choice = None
                entry.observed_identity = None
                entry.identification_issue = ''
                entry.protocol_id = entry.engine = ''
                entry.match = 'not-checked'
                entry.quarantined = error is not None
        if error is not None:
            if session.cobra:
                session.driver.note_fault(error)
            self._session_cleanup_uncertain = True
            for name in session.endpoints:
                self._endpoints[name].quarantined = True
            self._emit('session_cleanup_failed', session=sid, detail=str(error))
            if not isinstance(error, Exception):
                raise error
            return False
        self._emit('session_ended', session=sid)
        return True

    def tick(self):
        self._require_open()
        if self._reset_requested.is_set():
            self._reset_requested.clear()
            if self._arbiter is not None:
                self.reset_protocol()
        for sid, session in tuple(self._sessions.items()):
            try:
                if not all(self.lease_current(sid, token) for token in session.tokens):
                    raise RuntimeError('leased transport or process generation lost')
                keep = session.driver.poll(self._clients(session))
                if type(keep) is not bool:
                    raise ValueError('session poll must return a boolean')
            except Exception as exc:
                if session.cobra:
                    session.driver.note_fault(exc)
                self._emit('session_faulted', session=sid, detail=str(exc))
                keep = False
            if not keep:
                self.stop_session(sid)
        self._discover()
        self._arbitrate()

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
                if entry.client is not None and not entry.cleanup_pending:
                    entry.client.close()
            except Exception as exc:
                self.cleanup_failed = True
                self._emit('endpoint_close_failed', name, detail=str(exc))
        self.closed = True
        self._emit('hub_stopped')
