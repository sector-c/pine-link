"""Cobra reader writer that borrows the hub's already-pinned PINE client.

The only child is the card model.  A worker thread uses the exact Pine object
leased by HubManager; discovery never polls that endpoint during the lease.
No second PINE socket or writer process is created.  The worker must finish
before HubManager can unpin/close the client.
"""
import passive_timing as timing
import socket
import threading
import time

from adapters.reader.loopback import connect_reader
from research.loco.stock_uart_bridge_owner import OwnerBridge
from research.loco.stock_uart_bridge_probe import BridgeRejected


class HubReaderDriver:
    """Single-node, exact-generation reader adapter for restricted hub admission."""

    def __init__(self, session, *, windows=False, tcp_port=None, poll_seconds=.001,
                 handshake_seconds=90):
        self.session = session
        self.windows = windows
        self.tcp_port = tcp_port
        self.poll_seconds = poll_seconds
        self.handshake_seconds = handshake_seconds
        self.client = None
        self.token = None
        self.worker = None
        self.stop_requested = threading.Event()
        self.done = threading.Event()
        self.handshake = threading.Event()
        self.error = None
        self.failure_detail = None
        self.unquiesced = False
        self.model_connected = False

    def bind(self, client, token):
        if self.client is not None or self.worker is not None:
            raise RuntimeError('reader driver already bound')
        if token.connection_epoch is None or token.process is None:
            raise RuntimeError('reader requires verified PINE and process generation')
        self.client = client
        self.token = token

    def start(self):
        if self.client is None or self.worker is not None:
            raise RuntimeError('reader must be bound to exactly one hub lease')
        self.worker = threading.Thread(target=self._run, name=f'pine-reader-{self.session.slot}',
                                       daemon=True)
        self.worker.start()

    def _connect_model(self):
        if self.tcp_port is not None:
            return connect_reader(self.tcp_port, self.session.auth_file)
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.settimeout(3)
            sock.connect(str(self.session.socket))
            sock.setblocking(False)
            return sock
        except BaseException:
            sock.close()
            raise

    @timing.subsystem('reader')
    def _run(self):
        reader = None
        bridge = None
        phase = 'connect-model'
        try:
            # Model I/O is separate from PINE ownership.  No emulator request
            # happens until the manager has registered and pinned the lease.
            reader = self._connect_model()
            self.model_connected = True
            phase = 'identify-guest'
            from arcade_profiles import identify
            deadline = time.monotonic() + self.handshake_seconds
            while not self.stop_requested.is_set():
                if time.monotonic() > deadline:
                    raise BridgeRejected('reader guest identification timed out')
                try:
                    identity = identify(self.client)
                except (OSError, EOFError, RuntimeError, ValueError):
                    # A failed transport operation can close the pinned socket.
                    # Never attempt identification again on a lost lease.
                    if not self.client.connection_is_pinned(self.token.connection_epoch):
                        raise BridgeRejected('pinned PINE connection lost during reader identification')
                    if self.stop_requested.wait(.1):
                        return
                    continue
                if identity.id != self.session.protocol_id:
                    raise BridgeRejected('reader guest revision changed')
                break
            if self.stop_requested.is_set():
                return
            phase = 'create-bridge'
            bridge = OwnerBridge(
                self.client, reader, self.token.connection_epoch,
                coalesce_status=True,
                expected_process=self.token.process if self.windows else None,
                profile_id=self.session.protocol_id,
                # User opted in to reader-auto. This original-code-guarded
                # PINE-only TX workaround uses verified EX/JP IOP guards.
                enable_iop_uart_tx_budget=self.session.protocol_id in ('cobra.ex', 'cobra.jp'),
                trace_cards=getattr(self.session, 'trace_cards', False),
                ui_insert_dir=getattr(self.session, 'ui_insert_dir', None),
            )
            phase = 'bridge-step'
            while not self.stop_requested.is_set():
                started_ns = timing.now()
                try:
                    bridge.step()
                finally:
                    if timing.ENABLED:
                        timing.record('reader_step', endpoint=getattr(self.client, 'endpoint', None),
                                      slot=self.session.slot, start_ns=started_ns,
                                      duration_ns=timing.now()-started_ns)
                if bridge.initial_handshake_logged:
                    self.handshake.set()
                self.stop_requested.wait(self.poll_seconds)
        except Exception as exc:
            # Keep the original failure even if the hub retires this lease
            # and rediscovers the endpoint before ReaderAuto.advance().
            self._record_failure(exc, phase, bridge)
        finally:
            try:
                if reader is not None:
                    reader.close()
            except Exception as exc:
                if self.error is None:
                    self._record_failure(exc, 'close-model-socket', bridge)
            finally:
                self.done.set()

    def _record_failure(self, exc, phase, bridge):
        command = getattr(bridge, 'last_command', None)
        reply = getattr(bridge, 'last_reply_command', None)
        phase = getattr(bridge, 'step_phase', phase) if phase == 'bridge-step' else phase
        fmt = lambda value: f'0x{value:02X}' if type(value) is int else 'none'
        self.failure_detail = (
            f'slot={self.session.slot} phase={phase} '
            f'last_command={fmt(command)} last_reply={fmt(reply)} '
            f'{type(exc).__name__}: {exc}'
        )
        # Publish the diagnostic before the error is visible to the supervisor.
        self.error = exc

    def poll(self, clients):
        if len(clients) != 1 or clients[0] is not self.client:
            raise RuntimeError('reader lease client changed')
        if self.done.is_set() and self.error is not None:
            raise RuntimeError(self.failure_detail or str(self.error)) from self.error
        return self.worker is not None and not self.done.is_set()

    def close(self, clients):
        if len(clients) != 1 or clients[0] is not self.client:
            self.unquiesced = True
            raise RuntimeError('reader lease client changed during detach')
        self.stop_requested.set()
        if self.worker is not None:
            self.worker.join(timeout=5)
            if self.worker.is_alive():
                self.unquiesced = True
                raise RuntimeError('reader worker did not quiesce; PINE must remain quarantined')
        # The worker closed its model socket, and there are no further PINE
        # requests. HubManager may now close and unpin the borrowed client.
