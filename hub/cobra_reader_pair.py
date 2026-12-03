"""Experimental Cobra link plus two independent readers on TWO existing PINE leases.

Readers start first, so their original IOP UART handshake is not lost to
late multiplayer admission. The hub atomically transfers the TWO already
pinned reader leases to one cohort driver. No second PINE connection, no
reader-owned relay connection, no emulator restart or new guest adapter.

Pine.call already serializes entire request/response exchanges per socket.
This protects PINE framing, NOT game-level timing: live paired gameplay with
both printers busy still requires qualification before production use.
"""
# SPDX-License-Identifier: GPL-3.0-only
import subprocess

from arcade_profiles import EX, JP
from reader_permissions import authorized_reader
from .cobra_direct import DirectCobraDriver, supported, windows_supported
from adapters.cobra.windows_session import WindowsStore
from .reader_lease import HubReaderDriver


class CobraReaderPairDriver:
    """One hub cohort owning relay, two reader workers and their card models."""

    def __init__(self, link, sessions, *, live_permission):
        if (type(link) is not DirectCobraDriver or len(sessions) != 2 or
                any(type(s.lease_driver) is not HubReaderDriver for s in sessions)):
            raise ValueError('two qualified hub reader workers and direct Cobra link required')
        self.link = link
        self.sessions = tuple(sessions)
        self.readers = tuple(s.lease_driver for s in sessions)
        self.clients = tuple(d.client for d in self.readers)
        self.live_permission = live_permission
        self.unquiesced = False
        self.error = None

    def note_fault(self, error):
        self.error = error
        self.link.note_fault(error)

    def poll(self, clients):
        if tuple(clients) != self.clients or len(set(map(id, clients))) != 2:
            raise RuntimeError('combined Cobra PINE clients changed')
        if not self.live_permission():
            raise RuntimeError('Cobra reader permission was revoked')
        for session, reader in zip(self.sessions, self.readers):
            if (not reader.handshake.is_set() or reader.error is not None or
                    reader.done.is_set() or session.reader.poll() is not None):
                raise RuntimeError(
                    f'Cabinet {session.slot} reader stopped or failed during Cobra multiplayer: '
                    f'{reader.failure_detail or type(reader.error).__name__}')
        return self.link.poll(clients)

    def close(self, clients):
        if tuple(clients) != self.clients:
            self.unquiesced = True
            raise RuntimeError('combined Cobra lease clients changed during cleanup')
        # STOP RELAY FIRST. An unquiesced relay must retain both PINE pins.
        try:
            self.link.close(clients)
        except BaseException:
            self.unquiesced = True
            raise
        # Reader workers must terminate before the hub can close shared IPC.
        for client, reader in zip(clients, self.readers):
            try:
                reader.close((client,))
            except BaseException:
                self.unquiesced = True
                raise
        # Each model closes its own card spool only after its reader socket
        # disconnects. Do not kill a model that may be committing magnetic
        # bytes. Preserve the lease on any uncertain flush.
        for session, reader in zip(self.sessions, self.readers):
            process = session.reader
            if process.poll() is None:
                if reader.model_connected:
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired as exc:
                        self.unquiesced = True
                        raise RuntimeError('card model did not finish card commit') from exc
                else:
                    process.terminate()
                    try:
                        process.wait(timeout=2)
                    except subprocess.TimeoutExpired as exc:
                        self.unquiesced = True
                        raise RuntimeError('unconnected reader model did not stop') from exc
            session.log_file.close()
            session.run_dir.cleanup()


class CobraReaderPairAdmission:
    """Owner-thread promotion from authenticated readers into native link play."""

    def __init__(self, hub, reader_auto, *, retention=None, link_factory=None, windows_store=None):
        from adapters.cobra.auto import EvidenceRetention
        self.hub = hub
        self.reader_auto = reader_auto
        self.retention = retention if retention is not None else EvidenceRetention()
        self.link_factory = link_factory if link_factory is not None else DirectCobraDriver
        self.windows_store = windows_store
        self.session = None
        self.driver = None
        self.previous = ()
        self.detail = ''

    def _live_permission(self):
        if self.hub.closed:
            return False
        return self.reader_auto._live_permission(self.hub.protocol_snapshot())

    def advance(self):
        if self.session is not None:
            # Existing leased cohort is polled/retired by HubManager.tick.
            if all(self.hub.lease_current(self.session, t)
                   for t in (s.token for s in self.driver.sessions)):
                return self.session
            self.session = None
        windows = self.windows_store is not None
        backend_ok = (windows_supported(self.hub._backend) and
                      type(self.windows_store) is WindowsStore and
                      self.hub._windows_cobra_qualification is True
                      if windows else supported(self.hub._backend))
        if (self.hub.closed or not backend_ok or
                not self.reader_auto.hub is self.hub or not self._live_permission()):
            return None
        selected = self.hub.protocol_snapshot()
        if (selected is None or selected.blocked or selected.selected is None or
                selected.selected.id not in ((EX.id,) if windows else (EX.id, JP.id)) or
                authorized_reader(selected.selected) is None):
            return None
        rows = self.hub.snapshot()
        # Exactly two machines of one version. Never ignore an extra matching
        # cabinet or pair a reader with an unmatched guest.
        candidates = tuple(row for row in rows if
                           row.protocol_relation == 'selected' and
                           row.protocol_id == selected.selected.id)
        if len(candidates) != 2:
            return None
        sessions = tuple(self.reader_auto.active.get(row.endpoint) for row in candidates)
        # ReaderAuto publishes a session before its reader model is ready and
        # before the hub PINE lease/driver exists. The second cabinet can be
        # discovered in this window, so simply wait for both leases. Never
        # inspect driver capabilities until their exact types are verified.
        if any(s is None or s.lease_sid is None or
               type(s.lease_driver) is not HubReaderDriver for s in sessions):
            return None
        if (any(s.lease_driver.windows is not windows for s in sessions) or
                any(getattr(getattr(s.token, 'process', None), 'boot_id', None) != 'windows-filetime'
                    for s in sessions if windows) or
                any(not s.authenticated or s.detach_requested
                    or s.reader.poll() is not None
                    or s.lease_driver.error is not None
                    or s.lease_driver.done.is_set()
                    or not s.lease_driver.handshake.is_set()
                    for s in sessions) or
                any(row.session != s.lease_sid or row.token != s.token
                    or row.vm_state != 'running'
                    for row, s in zip(candidates, sessions)) or
                len({s.token.process for s in sessions}) != 2 or
                any(s.token.process in self.previous for s in sessions)):
            return None
        options = {'windows_store': self.windows_store} if windows else {}
        link = self.link_factory(self.hub._backend, self.retention, **options)
        driver = CobraReaderPairDriver(
            link, sessions, live_permission=self._live_permission)
        try:
            sid = self.hub.start_cobra_reader_pair_session(driver)
        except (OSError, EOFError, RuntimeError, ValueError) as exc:
            if str(exc) != self.detail:
                self.detail = str(exc)
                print('COBRA DUAL-READER admission pending:', self.detail, flush=True)
            return None
        self.session = sid
        self.driver = driver
        self.previous = tuple(s.token.process for s in sessions)
        self.detail = ''
        # The cohort now owns *all* reader process/worker cleanup.
        # ReaderAuto must not try to stop a transferred old SID.
        for s in sessions:
            del self.reader_auto.active[s.endpoint]
        print('COBRA DUAL-READER cohort started',
              'sid=' + str(sid),
              'slots=' + ','.join(str(s.slot) for s in sessions),
              flush=True)
        return sid
