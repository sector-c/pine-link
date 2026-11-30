"""Opt-in EX direct leases in the common hub; no emulator process ownership."""
from functools import partial
from pathlib import Path
import threading
import time

from arcade_discovery import select_arcade_pair
from arcade_profiles import EX
from cobra_auto import EvidenceRetention
from cobra_direct_session import DirectPeer, Cancelled, run_pinned
from research.cobra_continuous_ex_jp_candidate import run
from .arbitration import ProtocolChoice

CHOICE = ProtocolChoice.from_arcade(EX)


def supported(backend):
    c = backend.capabilities
    return (c.unix_discovery and c.peer_identity and c.process_identity
            and c.private_file_permissions
            and not getattr(backend, 'observation_only', False)
            and not getattr(backend, 'cobra_qualification_only', False))


class DirectCobraDriver:
    """One worker on the hub's existing pinned clients; hub alone closes IPC."""
    def __init__(self, backend, retention, *, runner=run_pinned):
        self.backend, self.retention, self.runner = backend, retention, runner
        self.stop = threading.Event()
        self.clients = self.peers = self.order = self.worker = None
        self.error = None
        self.state = 'waiting'

    def bind(self, names, clients, tokens, selected):
        if self.clients is not None or selected != CHOICE or len(clients) != 2 or len(tokens) != 2:
            raise ValueError('exact EX pair required')
        if not supported(self.backend) or any(t.process_owned for t in tokens):
            raise ValueError('direct Cobra requires observed, not managed, local processes')
        peers = tuple(DirectPeer(c, self.backend, pin=False) for c in clients)
        if peers[0].identity == peers[1].identity or peers[0].key == peers[1].key:
            raise ValueError('distinct local peers required')
        for peer, token in zip(peers, tokens):
            if (peer.epoch, peer.identity) != (token.connection_epoch, token.process):
                raise RuntimeError('direct lease generation changed')
            peer.check()
        info = tuple(p.info() for p in peers)
        if any(row[1] != 0 for row in info):
            raise RuntimeError('running EX cabinets required')
        decision = select_arcade_pair(*peers, *info)
        if decision is None or decision.profile is not EX:
            raise RuntimeError(decision.message if decision else 'EX fingerprint required')
        self.order = decision.order
        self.clients, self.peers = tuple(clients), peers

    def _work(self):
        try:
            evidence = self.retention.new()
            evidence.mkdir(mode=0o700)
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
                return run(*args, **kwargs, phase89_policy='budgeted', bounded_trace=True)

            self.runner(self.peers, health, lambda: 130, None, evidence, stop=self.stop,
                        relay=relay, on_arm=arm, expected_order=self.order)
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
        # Hub owns the transport and releases it only after the worker stops.


class DirectCobraAdmission:
    """Owner-thread automatic coordinator; exactly two selected EX members."""
    def __init__(self, hub, *, retention=None, driver_factory=DirectCobraDriver):
        self.hub = hub
        self.retention = EvidenceRetention() if retention is None else retention
        self.driver_factory = driver_factory
        self.previous = ()
        self.session = None
        self.driver = None
        self.detail = ''

    def advance(self):
        if self.hub.closed or not supported(self.hub._backend):
            return None
        rows = self.hub.snapshot()
        if any(row.session for row in rows):
            return self.session
        self.session = None
        selection = self.hub.protocol_snapshot()
        if selection is None or selection.blocked or selection.selected != CHOICE:
            return None
        candidates = tuple(s for s in rows if s.protocol_relation == 'selected'
                           and s.vm_state == 'running' and not s.quarantined
                           and not s.discovery_issue and s.process is not None
                           and not s.process_owned and s.connection_epoch is not None
                           and Path(s.address).is_absolute())
        if len(candidates) != 2 or any(s.process in self.previous for s in candidates):
            return None
        driver = self.driver_factory(self.hub._backend, self.retention)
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
