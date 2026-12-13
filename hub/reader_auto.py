"""Opt-in protocol-authorized reader auto-admission driven by the persistent hub.

The hub-owned mode leases the existing PINE client to an in-process reader
worker, while only the isolated card model remains a child process. It never chooses a protocol:
the hub must first select a fingerprinted, writer-enabled protocol. All child
handles are those created here; we never signal a PID supplied by the guest.
"""
from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
import sys
import socket
import tempfile
import time

from platforms import get_backend
from reader_permissions import authorized_reader
from adapters.reader.loopback import new_secret, read_port
from .reader_paths import reader_cards_dir, reader_slot_dir
from adapters.reader.card_inventory import CardInventory, valid_saved_name


HANDSHAKE_MARKER = 'OWNER_READER_HANDSHAKE'


@dataclass
class ReaderSession:
    endpoint: str
    token: object
    slot: int
    address: str
    protocol_id: str
    adapter_id: str
    bridge_module: str
    permission: object
    run_dir: tempfile.TemporaryDirectory
    socket: Path
    cards: Path
    log_path: Path
    log_file: object
    reader: object
    bridge: object = None
    lease_sid: int = None
    lease_driver: object = None
    log_offset: int = 0
    authenticated: bool = False
    detach_requested: bool = False
    failure_reported: bool = False
    model_failure_reported: bool = False
    started_at: float = 0.0
    log_pending: str = ''
    stop_file: Path = None
    port_file: Path = None
    auth_file: Path = None
    trace_cards: bool = False
    ui_insert_dir: Path = None


class ReaderAuto:
    """One reader per positively fingerprinted, explicitly writer-enabled node.

    For the hub-owned writer, a reader attempt is latched to the verified
    emulator process identity, not just the PINE transport epoch. A replacement
    process and the configured cooldown are required before automatic rearming.
    In-process VM reset cannot yet supply a reliable fresh-boot fence.
    """

    def __init__(self, reader_exe, state_dir, *, cooldown=3.0, clock=time.monotonic,
                 popen=subprocess.Popen, process_identity=None, notice=print, host_platform=None,
                 hub=None, permission_provider=None, print_capture=False, selected_cards=None,
                 trace_cards=False, insert_mode='automatic', font_source=None):
        self.host_platform = sys.platform if host_platform is None else host_platform
        if self.host_platform not in ('linux', 'win32'):
            raise ValueError('reader auto supports Linux and Windows only')
        self.reader_exe = (Path(reader_exe).expanduser().resolve(strict=True)
                           if reader_exe is not None else None)
        if self.reader_exe is not None and (not self.reader_exe.is_file() or
                                            not os.access(self.reader_exe, os.X_OK)):
            raise ValueError('optional C1231LR reader binary must be executable')
        # Built-in Windows reader uses authenticated local TCP, without AF_UNIX.
        self.reader_tcp = self.host_platform == 'win32' and self.reader_exe is None
        if print_capture and self.reader_exe is not None:
            raise ValueError('print capture requires the bundled Python reader')
        self.print_capture = print_capture is True
        if font_source is not None and font_source not in ('auto','hardware','pack','fallback'):
            raise ValueError('invalid reader font source')
        self.font_source = font_source
        self.trace_cards = trace_cards is True
        if insert_mode not in ('ui', 'manual', 'automatic'):
            raise ValueError('reader insertion mode must be ui, manual or automatic')
        # Legacy external readers cannot accept built-in manual insertion requests.
        self.insert_mode = insert_mode if self.reader_exe is None else 'automatic'
        self.selected_cards = dict(selected_cards or {})
        if self.reader_exe is not None and self.trace_cards:
            raise ValueError('card tracing requires the bundled Python reader')
        if self.reader_exe is not None and self.selected_cards:
            raise ValueError('preselected cards require the bundled Python reader')
        if any(type(slot) is not int or not 1 <= slot <= 8 or
               choice != 'blank' and not valid_saved_name(choice)
               for slot, choice in self.selected_cards.items()):
            raise ValueError('unsafe selected reader card')
        if (self.host_platform == 'win32' and self.reader_exe is not None and
                not hasattr(socket, 'AF_UNIX')):
            raise ValueError('legacy native reader needs AF_UNIX; omit --reader-exe for the built-in Windows reader')
        self.state_dir = Path(state_dir).expanduser().resolve()
        self.state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not self.state_dir.is_dir():
            raise ValueError('reader state directory is not a directory')
        if not 0 <= cooldown <= 60:
            raise ValueError('reader cooldown must be 0..60 seconds')
        self.cooldown = cooldown
        self.clock = clock
        self.popen = popen
        self.process_identity = process_identity or get_backend().process_identity
        self.notice = notice
        self.hub = hub
        self.permission_provider = permission_provider
        self.active = {}
        self.last_attempt = {}
        self.attempted_processes = set()
        self.restart_notices = set()
        self.wait_until = {}
        self.quarantined = set()
        self.closed = False

    @staticmethod
    def _selected_adapter(selected):
        if selected is None or getattr(selected, 'blocked', False):
            return None
        return authorized_reader(getattr(selected, 'selected', None))

    @classmethod
    def _eligible(cls, node, selected):
        # Protocol permission alone is insufficient: the adapter catalogue
        # pins exact executable identities and the hub independently verifies
        # node identity, process generation and absence of other writers.
        spec = cls._selected_adapter(selected)
        if spec is None:
            return False
        choice = selected.selected
        return (node.info is not None and node.info[1] == 0 and
                node.protocol_id == choice.id and node.engine == choice.engine and
                node.match == spec.discovery_match and
                node.protocol_relation == 'selected' and node.observed_identity == choice.identity and
                not node.session and not node.quarantined and not node.discovery_issue and
                node.process is not None and node.connection_epoch is not None)

    def _safe_node(self, node, selected):
        if not self._eligible(node, selected):
            return False
        if ((self.host_platform == 'linux' and not node.address.startswith('/')) or
                (self.host_platform == 'win32' and not
                 (node.address.isdecimal() and 1 <= int(node.address) <= 65535))):
            return False
        if self.host_platform == 'win32' and node.process.boot_id != 'windows-filetime':
            return False
        try:
            return (node.process.pid > 0 and node.process.start_ticks > 0 and
                    self.process_identity(node.process.pid) == node.process)
        except (OSError, RuntimeError, ValueError):
            return False

    def _live_permission(self, selected):
        """Recheck writer authorization while discovery is suspended by a lease."""
        if self.permission_provider is None:
            return True
        spec = self._selected_adapter(selected)
        if spec is None:
            return False
        choice = selected.selected
        try:
            registry = self.permission_provider()
            declaration = registry.entries.get(choice.identity)
            return (declaration is not None and declaration.id == choice.id and
                    declaration.engine == choice.engine and
                    declaration.reader == choice.reader)
        except (OSError, RuntimeError, ValueError, AttributeError):
            return False

    def _spawn(self, node, selected):
        spec = self._selected_adapter(selected)
        if spec is None:
            raise ValueError('reader protocol authorization disappeared')
        slot = node.slot
        # One shared card library per exact game; independent state per slot.
        # External research reader binaries retain their original per-slot
        # storage because they have not been qualified for concurrent access.
        slot_dir = reader_slot_dir(self.state_dir, selected.selected.id, slot)
        slot_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
        card_dir = (reader_cards_dir(self.state_dir, selected.selected.id, slot)
                    if self.reader_exe is None else
                    self.state_dir / 'games' / selected.selected.id / f'slot-{slot}' / 'cards')
        card_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
        selected_card = self.selected_cards.get(slot)
        # The optional external legacy reader has its own storage format.
        # Never migrate or replace its files behind its back.
        if self.reader_exe is None:
            inventory = CardInventory(card_dir)
            if selected_card not in (None, 'blank'):
                # Preflight before process launch. C1231LR rechecks on insert.
                try:
                    inventory.load(selected_card)
                except (OSError, ValueError) as exc:
                    raise ValueError(f'selected card unavailable for slot {slot}') from exc
        # Short, private socket path independent of the user's home length.
        run_dir = tempfile.TemporaryDirectory(prefix=f'pine-r{slot}-')
        sock = Path(run_dir.name) / 'r.sock'
        # Only the POSIX/legacy socket path has a Unix-socket name limit.
        if not self.reader_tcp and len(os.fsencode(str(sock))) >= 107:
            run_dir.cleanup()
            raise ValueError('reader Unix socket pathname is too long; use a shorter TEMP path')
        port_file = Path(run_dir.name) / 'reader.port' if self.reader_tcp else None
        auth_file = Path(run_dir.name) / 'reader.secret' if self.reader_tcp else None
        log_path = Path(run_dir.name) / 'bridge.log'
        fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        log_file = os.fdopen(fd, 'w', buffering=1)
        reader = None
        try:
            if self.reader_tcp:
                new_secret(auth_file)
            if self.reader_exe is None:
                model_command = [sys.executable, '-m', 'adapters.reader.c1231lr',
                                 str(sock), str(card_dir), '--slot-state-dir', str(slot_dir),
                                 '--card-events']
                if self.insert_mode != 'automatic':
                    model_command.append('--manual-insert')
                if self.insert_mode == 'ui' and selected.selected.id in ('cobra.ex', 'cobra.jp'):
                    model_command.extend(['--ui-insert-dir', run_dir.name])
                if self.print_capture:
                    model_command.append('--print-capture')
                if self.font_source is not None:
                    model_command.extend(['--font-source', self.font_source])
                if selected_card is not None:
                    model_command.extend(['--selected-card', selected_card])
                if self.reader_tcp:
                    model_command.extend(['--tcp-ready-file', str(port_file),
                                          '--auth-file', str(auth_file)])
            else:
                model_command = [str(self.reader_exe), str(sock), str(card_dir)]
                if self.host_platform == 'win32':
                    model_command.append('--quiet')
            reader = self.popen(model_command,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                # The built-in model emits only a sanitized
                                # exception class; do not collect native reader logs.
                                stderr=log_file if self.reader_exe is None else subprocess.DEVNULL,
                                close_fds=True,
                                cwd=str(Path(__file__).resolve().parents[1]))
            current = ReaderSession(node.endpoint, node.token, slot, node.address,
                                    selected.selected.id, spec.adapter, spec.bridge_module,
                                    selected.selected.reader,
                                    run_dir, sock, card_dir, log_path, log_file, reader,
                                    started_at=self.clock(), stop_file=Path(run_dir.name) / 'detach.request',
                                    port_file=port_file, auth_file=auth_file,
                                    trace_cards=self.trace_cards,
                                    ui_insert_dir=(Path(run_dir.name) if self.insert_mode == 'ui'
                                                   and self.reader_exe is None and selected.selected.id in ('cobra.ex', 'cobra.jp') else None))
            self.notice(f'READER STARTING slot={slot} endpoint={node.endpoint} adapter={spec.adapter}')
            return current
        except BaseException:
            if reader is not None and reader.poll() is None:
                reader.terminate()
                reader.wait(timeout=2)
            log_file.close()
            run_dir.cleanup()
            raise

    def _bridge_start(self, s):
        if self.reader_tcp:
            if not s.port_file.is_file():
                return
            reader_opts = ['--reader-tcp-port', str(read_port(s.port_file)),
                           '--reader-auth-file', str(s.auth_file)]
        else:
            if not (s.socket.is_socket() if self.host_platform == 'linux' else s.socket.exists()):
                return
            reader_opts = ['--reader-socket', str(s.socket)]
        if self.hub is not None:
            # The hub already owns this PINE client. Pin and hand the exact
            # client object to a worker; NEVER start a second PINE process.
            from .reader_lease import HubReaderDriver
            driver = HubReaderDriver(
                s, windows=self.host_platform == 'win32',
                tcp_port=read_port(s.port_file) if self.reader_tcp else None)
            sid = self.hub.start_reader_session(s.endpoint, driver, expected_token=s.token)
            try:
                driver.start()
            except BaseException:
                self.hub.stop_session(sid)
                raise
            s.lease_sid = sid
            s.lease_driver = driver
            self.notice(f'READER BRIDGE STARTED slot={s.slot} mode=hub-lease')
            return
        command = [sys.executable, '-m', s.bridge_module,
                   '--pine', s.address, *reader_opts,
                   '--disposable-guest-writes', '--coalesce-identical-status',
                   '--supervised', '--profile-id', s.protocol_id]
        if s.trace_cards:
            command.append('--trace-cards')
        if s.ui_insert_dir is not None:
            command.extend(['--ui-insert-dir', str(s.ui_insert_dir)])
        if self.host_platform == 'win32':
            # The backend observes the TCP peer, but does not own it. Pin the
            # observed Win32 process generation independently in the writer.
            token = s.token
            if token.process is None or token.process.boot_id != 'windows-filetime':
                raise ValueError('Windows reader requires verified process generation')
            command.extend(['--expected-pid', str(token.process.pid),
                            '--expected-start-ticks', str(token.process.start_ticks),
                            '--stop-file', str(s.stop_file)])
        s.bridge = self.popen(command, stdin=subprocess.DEVNULL,
                              stdout=s.log_file, stderr=subprocess.STDOUT,
                              close_fds=True, cwd=str(Path(__file__).resolve().parents[1]))
        self.notice(f'READER BRIDGE STARTED slot={s.slot}')

    def _read_log(self, s):
        # The model logs no card data; only the bridge lifecycle is parsed.
        with s.log_path.open('r', encoding='utf-8', errors='replace') as log:
            log.seek(s.log_offset)
            chunk = log.read(65536)
            s.log_offset = log.tell()
        data = s.log_pending + chunk
        lines = data.split('\n')
        s.log_pending = lines.pop()
        if any(line.strip() == f'{HANDSHAKE_MARKER} verified {s.protocol_id}' for line in lines) and not s.authenticated:
            s.authenticated = True
            self.notice(f'READER CONNECTED slot={s.slot} protocol={s.protocol_id} adapter={s.adapter_id}')
        for line in lines:
            # The model stderr is a child channel. Forward only an allowlisted
            # card action and a safe inventory filename, never magnetic data.
            if line.startswith('READER_CARD_EVENT '):
                parts = line.split(' ')
                if (len(parts) == 3 and parts[1] in
                        ('CREATED', 'UPDATED', 'SELECTED', 'INSERTED',
                         'EJECTED', 'REMOVED', 'WAITING') and
                        (parts[2] in ('-', 'blank') or valid_saved_name(parts[2]))):
                    if parts[1] == 'CREATED':
                        self.notice(f'READER CARD CREATED slot={s.slot} file={s.cards / parts[2]}')
                    elif parts[1] == 'WAITING':
                        revision = 'jp' if s.protocol_id == 'cobra.jp' else 'ex'
                        if valid_saved_name(parts[2]):
                            if s.ui_insert_dir is not None:
                                self.notice(f'READER CARD WAITING slot={s.slot} selected={parts[2]}; shoot YES to insert (or use manual insertion)')
                            elif self.insert_mode != 'automatic':
                                self.notice(f'READER CARD WAITING slot={s.slot} selected={parts[2]}; '
                                            f'insert with START_RELAY.cmd --card-insert {s.slot} --revision {revision}')
                            else:
                                self.notice(f'READER CARD WAITING slot={s.slot} selected={parts[2]}; '
                                            'automatic reinsertion pending')
                        else:
                            self.notice(f'READER CARD WAITING slot={s.slot} selected={parts[2]}; '
                                        f'insert with START_RELAY.cmd --card-insert {s.slot} '
                                        f'--revision {revision}')
                    else:
                        self.notice(f'READER CARD {parts[1]} slot={s.slot} card={parts[2]}')
            marker = 'READER MODEL FAILED: '
            if line.startswith(marker) and not s.model_failure_reported:
                kind = line[len(marker):].strip()
                if kind.isidentifier() and len(kind) <= 80:
                    s.model_failure_reported = True
                    self.notice(f'READER MODEL FAILED slot={s.slot}: {kind}')

    @staticmethod
    def _terminated(process, timeout):
        if process is None or process.poll() is not None:
            return True
        process.terminate()
        try:
            process.wait(timeout=timeout)
            return True
        except subprocess.TimeoutExpired:
            return False

    def _report_worker_result(self, s):
        driver = s.lease_driver
        if driver is None:
            return
        if driver.handshake.is_set() and not s.authenticated:
            s.authenticated = True
            self.notice(f'READER CONNECTED slot={s.slot} protocol={s.protocol_id} adapter={s.adapter_id}')
        if driver.error is not None and not s.failure_reported:
            s.failure_reported = True
            self.notice(f'READER BRIDGE ERROR {driver.failure_detail or str(driver.error)}')

    def _stop(self, s, reason):
        # Never stop the model before the in-process worker has relinquished
        # its borrowed PINE connection. HubManager quarantines uncertain
        # cleanup instead of allowing discovery to reuse the connection.
        if self.hub is not None and s.lease_sid is not None:
            try:
                if self.hub.lease_current(s.lease_sid, s.token):
                    if not self.hub.stop_session(s.lease_sid):
                        raise RuntimeError('reader PINE lease cleanup failed')
                elif not s.lease_driver.done.is_set():
                    raise RuntimeError('reader PINE lease lost while worker is alive')
                s.lease_sid = None
            except (OSError, RuntimeError, ValueError) as exc:
                s.detach_requested = True
                self.quarantined.add(s.endpoint)
                self.notice(f'READER QUARANTINED slot={s.slot}: {exc}')
                return False
        # Check the worker AFTER lease cleanup as well: its original exception
        # must survive hub rediscovery, even if it failed during detachment.
        self._report_worker_result(s)
        # Always detach the PINE writer *before* stopping its model, and
        # confirm process exit. A non-cooperative writer is quarantined; do
        # not create a second writer against the same guest.
        if self.host_platform == 'win32' and s.bridge is not None and s.bridge.poll() is None:
            # TerminateProcess is not cooperative on Windows: signal through a
            # private file and wait for the bridge to finish its PINE step.
            try:
                s.stop_file.write_text('detach\n', encoding='ascii')
                s.bridge.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                s.detach_requested = True
                self.quarantined.add(s.endpoint)
                self.notice(f'READER QUARANTINED slot={s.slot} writer detach unconfirmed')
                return False
        if not self._terminated(s.bridge, timeout=2):
            s.detach_requested = True
            self.quarantined.add(s.endpoint)
            self.notice(f'READER QUARANTINED slot={s.slot} bridge did not exit')
            return False
        if s.lease_driver is not None and s.reader is not None and s.reader.poll() is None:
            # The borrowed worker already ended and closed its model socket.
            # An authenticated model may be committing a card on disconnect:
            # wait for it rather than force-killing it, on EITHER platform.
            if s.lease_driver.model_connected:
                try:
                    s.reader.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.quarantined.add(s.endpoint)
                    self.notice(f'READER QUARANTINED slot={s.slot} model commit/exit unconfirmed')
                    return False
            elif not self._terminated(s.reader, timeout=2):
                self.quarantined.add(s.endpoint)
                self.notice(f'READER QUARANTINED slot={s.slot} unconnected model did not exit')
                return False
        if self.host_platform == 'win32' and s.bridge is None and s.lease_driver is None and s.reader is not None and s.reader.poll() is None:
            # The model never accepted a client, so it cannot be committing
            # card bytes. It is safe to stop its blocked accept loop.
            if not self._terminated(s.reader, timeout=2):
                self.quarantined.add(s.endpoint)
                return False
        if self.host_platform == 'win32' and s.reader is not None and s.reader.poll() is None:
            # Once the bridge closes its socket, the original model should
            # return naturally. Never force-kill a possible card-file commit.
            try:
                s.reader.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.quarantined.add(s.endpoint)
                self.notice(f'READER QUARANTINED slot={s.slot} model exit unconfirmed')
                return False
        if not self._terminated(s.reader, timeout=2):
            self.quarantined.add(s.endpoint)
            self.notice(f'READER QUARANTINED slot={s.slot} model did not exit')
            return False
        self._read_log(s)
        s.log_file.close()
        s.run_dir.cleanup()
        self.active.pop(s.endpoint, None)
        self.wait_until[s.endpoint] = self.clock() + self.cooldown
        self.quarantined.discard(s.endpoint)
        self.notice(f'READER DETACHED slot={s.slot} reason={reason} cooldown={self.cooldown:g}s')
        return True

    def advance(self, nodes, selected):
        if self.closed:
            return
        now = self.clock()
        live_permission = self._live_permission(selected)
        nodes = {n.endpoint: n for n in nodes}
        for endpoint, s in tuple(self.active.items()):
            if self.reader_exe is None:
                try:
                    self._read_log(s)
                except (OSError, RuntimeError, ValueError) as exc:
                    self.notice(f'READER LOG ERROR slot={s.slot}: {exc}')
                    self._stop(s, 'reader-log-unavailable')
                    continue
            node = nodes.get(endpoint)
            self._report_worker_result(s)
            if s.detach_requested:
                self._stop(s, 'detachment-retry')
            elif s.lease_driver is not None and s.lease_driver.done.is_set() and s.lease_driver.error is not None:
                self._stop(s, 'reader-worker-fault')
            elif (node is None or node.token != s.token or
                  node.info is None or node.info[1] not in (0, 1) or
                  node.protocol_id != s.protocol_id or node.session not in (0, s.lease_sid) or
                  node.discovery_issue or node.quarantined or not live_permission or
                  self._selected_adapter(selected) is None or
                  selected.selected.reader != s.permission or
                  self._selected_adapter(selected).adapter != s.adapter_id or
                  not self._safe_node_for_session(node, selected, s.lease_sid)):
                self._stop(s, 'guest-ended-or-identity-changed')
            elif (s.reader.poll() is not None or
                  s.bridge is not None and s.bridge.poll() is not None or
                  s.lease_driver is not None and s.lease_driver.done.is_set()):
                self._stop(s, 'reader-or-bridge-exited')
            elif s.bridge is None and s.lease_driver is None:
                try:
                    if (s.port_file.is_file() if self.reader_tcp else
                            (s.socket.is_socket() if self.host_platform == 'linux' else s.socket.exists())):
                        self._bridge_start(s)
                    elif now - s.started_at > 10:
                        self._stop(s, 'reader-start-timeout')
                except (OSError, RuntimeError, ValueError) as exc:
                    self.notice(f'READER BRIDGE ERROR slot={s.slot}: {exc}')
                    self._stop(s, 'bridge-start-failed')
            elif s.lease_driver is not None:
                if not s.authenticated and now - s.started_at > 90:
                    self._stop(s, 'fresh-handshake-timeout')
            else:
                if self.reader_exe is not None:
                    try:
                        self._read_log(s)
                    except (OSError, RuntimeError, ValueError) as exc:
                        self.notice(f'READER LOG ERROR slot={s.slot}: {exc}')
                        self._stop(s, 'bridge-log-unavailable')
                        continue
                if not s.authenticated and now - s.started_at > 90:
                    self._stop(s, 'fresh-handshake-timeout')
        for endpoint, node in nodes.items():
            if (endpoint in self.active or endpoint in self.quarantined or
                    self.last_attempt.get(endpoint) == node.token or
                    now < self.wait_until.get(endpoint, 0)):
                continue
            if live_permission and self._safe_node(node, selected):
                # Hub teardown closes the pinned socket and rediscovery bumps
                # the node generation. Neither proves that the guest rebooted.
                if self.hub is not None and node.process in self.attempted_processes:
                    key = (endpoint, node.process)
                    if key not in self.restart_notices:
                        self.restart_notices.add(key)
                        self.notice(f'READER RESTART REQUIRED slot={node.slot} pid={node.process.pid}: '
                                    'close and cold-start PCSX2; PINE reconnection is not a fresh guest')
                    continue
                # Latch the attempt even if model startup fails.
                self.last_attempt[endpoint] = node.token
                if self.hub is not None:
                    self.attempted_processes.add(node.process)
                try:
                    self.active[endpoint] = self._spawn(node, selected)
                except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as e:
                    self.notice(f'READER START FAILED slot={node.slot}: {e}')
                    self.wait_until[endpoint] = self.clock() + self.cooldown

    def _safe_node_for_session(self, node, selected, own_session=None):
        # Allow pause without detaching; the bridge suspends UART writes.
        if node.info is None or node.info[1] not in (0, 1):
            return False
        if node.info[1] == 1 or (own_session is not None and node.session == own_session):
            from dataclasses import replace
            node = replace(node, info=(node.info[0], 0), session=0)
        return self._safe_node(node, selected)

    def close(self):
        if self.closed:
            return
        for s in tuple(self.active.values()):
            self._stop(s, 'hub-shutdown')
        self.closed = True
        if self.active:
            raise RuntimeError('reader writer did not detach; do not reset emulator')
