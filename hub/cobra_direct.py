"""Opt-in Cobra direct leases in the common hub; no emulator process ownership."""
from contextlib import ExitStack
import json
from pathlib import Path
import threading
import time

from arcade_discovery import select_arcade_pair
from arcade_profiles import EX, JP
from adapters.cobra.auto import EvidenceRetention
from adapters.cobra.direct_session import DirectPeer, Cancelled, run_pinned
from research.cobra_continuous_ex_jp_candidate import run
from adapters.cobra.windows_session import WindowsDirectPeer, WindowsStore
from platforms.windows import WindowsBackend
from .arbitration import ProtocolChoice

CHOICE = ProtocolChoice.from_arcade(EX)
JP_CHOICE = ProtocolChoice.from_arcade(JP)


def supported(backend):
    c = backend.capabilities
    return (c.unix_discovery and c.peer_identity and c.process_identity
            and c.private_file_permissions
            and not getattr(backend, 'observation_only', False)
            and not getattr(backend, 'cobra_qualification_only', False))


def windows_supported(backend):
    return (type(backend) is WindowsBackend and backend.observation_only is True
            and backend.full_process_evidence is True and backend.capabilities.process_identity)


class DirectCobraDriver:
    """One worker on the hub's existing pinned clients; hub alone closes IPC."""
    def __init__(self, backend, retention, *, runner=run_pinned, windows_store=None):
        self.backend, self.retention, self.runner = backend, retention, runner
        self.windows_store = windows_store
        self.stop = threading.Event()
        self.clients = self.peers = self.order = self.worker = None
        self.error = None
        self.state = 'waiting'
        self.profile = None

    def bind(self, names, clients, tokens, selected):
        if self.clients is not None or selected not in (CHOICE, JP_CHOICE) or len(clients) != 2 or len(tokens) != 2:
            raise ValueError('exact matching Cobra pair required')
        windows = self.windows_store is not None
        profile = EX if selected == CHOICE else JP
        if windows and profile is not EX:
            raise ValueError('Windows qualification is EX only')
        backend_ok = (windows_supported(self.backend) and type(self.windows_store) is WindowsStore
                      if windows else supported(self.backend))
        if not backend_ok or any(t.process_owned for t in tokens):
            raise ValueError('direct Cobra requires observed, not managed, local processes')
        with ExitStack() as watches:
            if windows:
                self.windows_store.check()
                peers = tuple(WindowsDirectPeer(c, self.backend) for c in clients)
                for peer in peers:
                    watches.callback(peer.close_watch)
                    peer.watch_existing_pin()
            else:
                peers = tuple(DirectPeer(c, self.backend, pin=False) for c in clients)
            if peers[0].identity == peers[1].identity or peers[0].key == peers[1].key:
                raise ValueError('distinct local peers required')
            for peer, token in zip(peers, tokens):
                if (peer.epoch, peer.identity) != (token.connection_epoch, token.process):
                    raise RuntimeError('direct lease generation changed')
                peer.check()
            info = tuple(p.info() for p in peers)
            if any(row[1] != 0 for row in info):
                raise RuntimeError('running Cobra cabinets required')
            decision = select_arcade_pair(*peers, *info)
            if decision is None or decision.profile is not profile:
                raise RuntimeError(decision.message if decision else 'Cobra fingerprint required')
            self.profile = profile
            self.order = decision.order
            self.clients, self.peers = tuple(clients), peers
            watches.pop_all()  # driver owns watches until confirmed worker shutdown

    def _work(self):
        try:
            if self.windows_store is None:
                evidence = self.retention.new()
                evidence.mkdir(mode=0o700)
            else:
                evidence = self.windows_store.new_evidence()
            print('COBRA HUB evidence:', evidence, flush=True)
            self.state = 'initializing'
            deadline = time.monotonic() + 130

            def health():
                if self.stop.is_set():
                    raise Cancelled('hub direct session cancelled')
                if time.monotonic() >= deadline:
                    raise RuntimeError('hub direct readiness timeout')
                for peer in self.peers:
                    peer.check()

            def arm():
                self.state = 'arming'

            def relay(*args, **kwargs):
                self.state = 'relaying'
                return run(*args, **kwargs, phase89_policy='budgeted' if self.profile is EX else None, bounded_trace=True)

            options = {} if self.windows_store is None else {'claim': self.windows_store.claim}
            try:
                self.runner(self.peers, health, lambda: 130, None if self.windows_store is None else 1800,
                            evidence, stop=self.stop, relay=relay, on_arm=arm,
                            expected_order=self.order, profile=self.profile, **options)
            finally:
                if self.windows_store is not None:
                    (evidence / 'peer-timing.json').write_text(
                        json.dumps([p.timing() for p in self.peers], indent=2), encoding='utf-8')
            self.state = 'finished'
        except Cancelled:
            self.state = 'stopped'
        except BaseException as exc:
            self.error = exc
            self.state = 'faulted'

    def poll(self, clients):
        if self.clients is None or tuple(clients) != self.clients:
            raise RuntimeError('direct Cobra lease binding changed')
        if self.worker is None:
            self.worker = threading.Thread(target=self._work, daemon=False)
            self.worker.start()
        if self.error is not None:
            raise RuntimeError('direct Cobra worker: ' + str(self.error)) from self.error
        return self.worker.is_alive()

    def note_fault(self, error):
        if self.error is None:
            self.error = error

    @property
    def unquiesced(self):
        return self.worker is not None and self.worker.is_alive()

    def close(self, clients):
        self.stop.set()
        if self.worker is not None:
            self.worker.join(timeout=6)
            if self.worker.is_alive():
                raise RuntimeError('direct Cobra worker cleanup unconfirmed')
        if self.windows_store is not None and self.peers is not None:
            with ExitStack() as watches:
                for peer in self.peers:
                    watches.callback(peer.close_watch)
        # Hub owns the transport and releases it only after the worker stops.


class DirectCobraAdmission:
    """Owner-thread automatic coordinator; exactly two selected matching Cobra members."""
    def __init__(self, hub, *, retention=None, driver_factory=DirectCobraDriver, windows_store=None):
        self.hub = hub
        self.retention = EvidenceRetention() if retention is None else retention
        self.windows_store = windows_store
        self.driver_factory = driver_factory
        self.previous = ()
        self.session = None
        self.driver = None
        self.detail = ''

    def advance(self):
        windows = self.windows_store is not None
        if self.hub.closed or (not windows_supported(self.hub._backend) if windows
                               else not supported(self.hub._backend)):
            return None
        rows = self.hub.snapshot()
        if any(row.session for row in rows):
            return self.session
        self.session = None
        selection = self.hub.protocol_snapshot()
        if selection is None or selection.blocked or selection.selected not in ((CHOICE,) if windows else (CHOICE, JP_CHOICE)):
            return None
        candidates = tuple(s for s in rows if s.protocol_relation == 'selected'
                           and s.vm_state == 'running' and not s.quarantined
                           and not s.discovery_issue and s.process is not None
                           and not s.process_owned and s.connection_epoch is not None
                           and (s.address.isdecimal() if windows else Path(s.address).is_absolute()))
        if len(candidates) != 2 or any(s.process in self.previous for s in candidates):
            return None
        options = {'windows_store': self.windows_store} if windows else {}
        driver = self.driver_factory(self.hub._backend, self.retention, **options)
        try:
            self.session = self.hub.start_direct_cobra_session(
                tuple(s.endpoint for s in candidates), driver,
                expected_tokens=tuple(s.token for s in candidates))
        except (OSError, EOFError, RuntimeError, ValueError) as exc:
            if str(exc) != self.detail:
                self.detail = str(exc)
                print('COBRA HUB admission pending:', self.detail, flush=True)
            return None
        self.detail = ''
        self.previous = tuple(s.process for s in candidates)
        self.driver = driver
        return self.session
