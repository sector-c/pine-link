"""Hub-owned automatic pairing for the established two-node retail engines.

Protocol selection does not grant memory-write authority: only the two
historically auto-admitted retail engines can be leased here. All guest memory
changes remain owned by their original engines and their cleanup contracts.
"""
import threading
import time

from engines.ee_ring_relay import RingRelay
from engines.ee_ss2_ring_relay import SS2RingRelay
from engines.gt3_pine_relay import GT3PineRelay, ENGINE as GT3_ENGINE

from engines.system246_ilsock_relay import ENGINE as RRV_ENGINE, RRVLinkRelay, RRVSessionUncertain


class BetaRRVRelay:
    def __init__(self, profile):
        self.relay = RRVLinkRelay(profile)
        self.restoration = None

    def ready(self, a, b):
        return self.relay.ready(self.relay.order(a, b))

    def run(self, a, b, shutdown, deadline):
        try:
            self.relay.run(a, b, shutdown, deadline)
        except RRVSessionUncertain:
            raise
        except (RuntimeError, ValueError, OSError, EOFError):
            # RRVLinkRelay.run restores its binding in finally; an uncertain
            # restore raises the dedicated exception handled above.
            self.restoration = 'confirmed'
            raise
        self.restoration = 'confirmed'


RETAIL_ENGINES = {
    'ee-ring-relay-v1': RingRelay,
    'ee-ss2-ring-relay-v1': SS2RingRelay,
    GT3_ENGINE: GT3PineRelay,
}


class RetailPairDriver:
    """One bounded worker for a hub-pinned pair; never reopen the transport."""
    def __init__(self, profile, engine, *, deadline=float('inf')):
        self.profile = profile
        self.engine = engine
        self.deadline = deadline
        self.stop = threading.Event()
        self.worker = None
        self.error = None
        self.may_have_written = False
        self._closing = False

    def _work(self, clients):
        try:
            if not self.engine.ready(*clients):
                return  # no memory writes occurred; retry when observed traffic changes
            if self.stop.is_set() or time.monotonic() >= self.deadline:
                return
            self.may_have_written = True
            self.engine.run(*clients, self.stop, self.deadline)
            if self.stop.is_set() and not self._closing:
                raise RuntimeError('retail relay requested termination; cleanup may be uncertain')
        except BaseException as exc:
            self.error = exc

    def poll(self, clients):
        if self.worker is None:
            self.worker = threading.Thread(target=self._work, args=(clients,), daemon=False)
            self.worker.start()
        if self.error is not None:
            raise RuntimeError('retail relay: ' + str(self.error)) from self.error
        return self.worker.is_alive()

    @property
    def unquiesced(self):
        return self.worker is not None and self.worker.is_alive()

    def close(self, clients):
        self._closing = True
        self.stop.set()
        if self.worker is not None:
            self.worker.join(timeout=8)
            if self.worker.is_alive():
                raise RuntimeError('retail relay cleanup timed out; emulator restart required')
        if (self.error is not None and self.may_have_written and
                getattr(self.engine, 'restoration', None) != 'confirmed'):
            # Quarantine only when restoration is really unconfirmed. A session
            # that ended on a pause or a game change after "Restored node
            # getter" leaves both emulators reusable for automatic relink.
            raise RuntimeError('retail relay cleanup unconfirmed; emulator restart required') from self.error


class RetailPairAdmission:
    """Attach any compatible two idle retail nodes, regardless of empty slots."""
    def __init__(self, hub, registry_provider, *, deadline=float('inf'), engines=None):
        self.hub = hub
        self.registry_provider = registry_provider
        self.deadline = deadline
        self.engines = RETAIL_ENGINES if engines is None else engines
        self.detail = ''

    def advance(self):
        if self.hub.closed or self.hub.cleanup_failed or time.monotonic() >= self.deadline:
            return None
        selection = self.hub.protocol_snapshot()
        if selection is None or selection.blocked or selection.selected is None:
            return None
        selected = selection.selected
        rrv = getattr(self.hub, 'beta', False) is True and selected.engine == RRV_ENGINE
        if not rrv and (selected.engine not in self.engines or selected.capabilities.attachment != 'legacy-auto-pair'
                or selected.nodes != 2):
            return None
        rows = self.hub.snapshot()
        if any(row.session for row in rows):
            return None
        eligible = sorted((row for row in rows if row.protocol_relation == 'selected'
                           and row.vm_state == 'running' and not row.quarantined
                           and not row.discovery_issue and row.match == 'recognized'), key=lambda row: row.slot)
        if len(eligible) < 2:
            return None
        profile = self.registry_provider().entries.get(selected.identity)
        if (profile is None or profile.id != selected.id or profile.engine != selected.engine
                or profile.nodes != 2):
            return None
        pair = eligible[:2]
        factory = BetaRRVRelay if rrv else self.engines[selected.engine]
        driver = RetailPairDriver(profile, factory(profile), deadline=self.deadline)
        try:
            sid = self.hub.start_retail_session(tuple(row.endpoint for row in pair), driver,
                                                expected_tokens=tuple(row.token for row in pair))
        except (ValueError, RuntimeError) as exc:
            # The hub owns lease authorization and may invalidate a peer during
            # admission. Say why, once per distinct reason, instead of silently
            # never linking (Start.cmd on Windows looked idle forever).
            if str(exc) != self.detail:
                self.detail = str(exc)
                print('RETAIL PAIR admission pending:', self.detail, flush=True)
            return None
        self.detail = ''
        return sid
