"""C1231LR models on existing native-Cobra PINE leases.

The relay thread also steps the existing UART owner bridges. There is no
second emulator connection, normal hub, reader reconnect or new UART protocol.
"""
from pathlib import Path
import subprocess
import sys
import time

from adapters.reader.card_inventory import CardInventory
from adapters.reader.loopback import connect_reader, new_secret, read_port
from hub.reader_paths import reader_cards_dir, reader_slot_dir
from platforms import get_backend
from research.loco.stock_uart_bridge_owner import OwnerBridge


class OwnedBridge(OwnerBridge):
    """Use the trial's owned-process/epoch guard, not external Windows admission."""
    def __init__(self, owner, sock, ui_dir):
        self.owner = owner
        super().__init__(owner.p, sock, owner.epoch, coalesce_status=True,
                         profile_id=owner.profile.id, enable_iop_uart_tx_budget=True,
                         ui_insert_dir=ui_dir)

    def _verified_peer_pid(self):
        self.owner.lease()
        return self.owner.c.pid


class ReaderPair:
    def __init__(self, run_dir, state_dir, *, selections=None, font_source=None,
                 emit=print, clock=time.monotonic):
        self.run_dir = Path(run_dir).absolute()
        self.state_dir = Path(state_dir).absolute()
        self.selections = dict(selections or {})
        self.font_source = font_source
        self.emit = emit
        self.clock = clock
        self.models = []
        self.started = False
        self.closed = False
        self.deadline = None
        self.ready = set()

    def start(self, peers):
        if self.started or self.closed or not peers:
            raise RuntimeError('reader pair already used or missing cabinets')
        self.started = True
        if len({id(p.p) for p in peers}) != len(peers):
            raise RuntimeError('distinct borrowed PINE clients required')
        # Both guests are installed and paused before any model can accept a
        # request. The first UART step occurs on ordinary resume.
        for p in peers:
            p.cold_check(True)
            row = self._launch(p)
            while not self._model_ready(row):
                time.sleep(.02)
            self._connect(row, OwnedBridge)
        self.deadline = self.clock() + 90

    def _launch(self, p):
        slot = p.role + 1
        cards = reader_cards_dir(self.state_dir, p.profile.id, slot)
        controls = reader_slot_dir(self.state_dir, p.profile.id, slot)
        cards.mkdir(parents=True, exist_ok=True)
        controls.mkdir(parents=True, exist_ok=True)
        choice = self.selections.get(slot)
        if choice not in (None, 'blank'):
            CardInventory(cards).load(choice)
        private = self.run_dir / f'reader-{slot}'
        private.mkdir(mode=0o700)
        secret = private / 'reader.secret'
        ready = private / 'reader.port'
        new_secret(secret)
        command = [sys.executable, '-m', 'adapters.reader.c1231lr',
                   str(private / 'unused.sock'), str(cards),
                   '--slot-state-dir', str(controls), '--card-events',
                   '--print-capture', '--manual-insert', '--ui-insert-dir', str(private),
                   '--tcp-ready-file', str(ready), '--auth-file', str(secret)]
        if choice is not None:
            command += ['--selected-card', choice]
        if self.font_source is not None:
            command += ['--font-source', self.font_source]
        log = (private / 'model.log').open('x', encoding='utf-8', buffering=1)
        row = dict(slot=slot, process=None, log=log, socket=None, bridge=None,
                   secret=secret, cards=cards, peer=p, private=private,
                   ready_file=ready, model_deadline=self.clock() + 10)
        self.models.append(row)
        # Console Ctrl+C belongs to the trial supervisor, not a model
        # that may be committing a card or finishing artwork.
        isolated = ({'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP}
                    if sys.platform == 'win32' else {'start_new_session': True})
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log,
                                   stderr=subprocess.STDOUT, close_fds=True,
                                   cwd=Path(__file__).resolve().parents[1], **isolated)
        row['process'] = process
        return row

    def _model_ready(self, row):
        if row['process'].poll() is not None or (not row['ready_file'].is_file() and self.clock() >= row['model_deadline']):
            raise RuntimeError(f"PCB{row['slot']} reader model did not become ready")
        return row['ready_file'].is_file()

    def _connect(self, row, bridge_factory):
        sock = connect_reader(read_port(row['ready_file']), row['secret'])
        row['socket'] = sock
        row['bridge'] = bridge_factory(row['peer'], sock, row['private'])
        self.emit(dict(event='reader_model_ready', slot=row['slot'], cards=str(row['cards']),
                       print_capture=True))
        row['handshake_deadline'] = self.clock() + 90

    def step(self):
        if not self.started or self.closed:
            raise RuntimeError('reader pair is not active')
        for row in self.models:
            self._step_row(row, self.deadline)

    def _step_row(self, row, deadline):
        slot, process, bridge = row['slot'], row['process'], row['bridge']
        if process.poll() is not None:
            raise RuntimeError(f'PCB{slot} reader model exited: {process.returncode}')
        bridge.step()
        if bridge.initial_handshake_logged and slot not in self.ready:
            self.ready.add(slot)
            self.emit(dict(event='reader_handshake', slot=slot))
        if slot not in self.ready and self.clock() >= deadline:
            raise RuntimeError(f'PCB{slot} original reader handshake timed out')

    def summary(self):
        return [dict(slot=r['slot'], handshake=r['slot'] in self.ready,
                     **r['bridge'].summary()) for r in self.models if r['bridge'] is not None]

    def close(self):
        """No bridge calls remain in flight: disconnect, then let models flush."""
        if self.closed:
            return
        self.closed = True
        errors = []
        for row in self.models:
            try:
                if row['socket'] is not None:
                    row['socket'].close()
            except Exception as exc:
                errors.append(str(exc))
        for row in self.models:
            try:
                process = row['process']
                if process is not None:
                    if row['socket'] is None and process.poll() is None:
                        process.terminate()  # not connected; no card commands accepted
                    code = process.wait(timeout=10)
                    if row['socket'] is not None and code != 0:
                        raise RuntimeError(f"PCB{row['slot']} card model exit {code}")
                row['secret'].unlink(missing_ok=True)
            except Exception as exc:
                # Never kill a connected model that may still be flushing a card.
                errors.append(f"PCB{row['slot']}: {exc}")
            finally:
                row['log'].close()
        self.emit(dict(event='reader_disposal', errors=errors))
        if errors:
            raise RuntimeError('reader cleanup/commit unconfirmed: ' + '; '.join(errors))


class AttachedBridge(OwnedBridge):
    """Running VM: additionally pin the process generation before UART writes."""
    def __init__(self, owner, sock, ui_dir, identity, generation):
        self.identity = identity
        self.generation = generation
        super().__init__(owner, sock, ui_dir)

    def _verified_peer_pid(self):
        pid = super()._verified_peer_pid()
        if self.identity(pid) != self.generation or self.owner.status() != 0:
            raise RuntimeError('attached Cobra reader lost running process generation')
        return pid


class AttachedReaderPair(ReaderPair):
    """Start each cabinet independently; never wait for the second cabinet.

    Model startup is polled on the relay thread instead of sleeping there.
    Only the existing OwnerBridge may touch guest UART memory; a late or
    invalid handshake is rejected by its original fresh-guest checks.
    """
    def __init__(self, *args, identity=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.identity = identity or get_backend().process_identity

    def start(self, peers):
        if self.started or self.closed or not peers:
            raise RuntimeError('reader pair already used or missing cabinets')
        self.started = True
        self.add(peers)

    def add(self, peers):
        if not self.started or self.closed:
            raise RuntimeError('reader pair is not active')
        existing = [r['peer'] for r in self.models]
        all_peers = existing + list(peers)
        if (len({id(p.p) for p in all_peers}) != len(all_peers) or
                len({p.role for p in all_peers}) != len(all_peers) or
                any(p.role not in (0, 1) for p in all_peers) or
                len({p.profile.id for p in all_peers}) != 1):
            raise RuntimeError('distinct borrowed PINE clients and matching Cobra roles required')
        for p in all_peers[len(existing):]:
            p.guard()
            generation = self.identity(p.c.pid)
            if generation is None:
                raise RuntimeError('attached Cobra reader process generation unavailable')
            row = self._launch(p)
            row['generation'] = generation
            self.emit(dict(event='reader_starting', slot=row['slot'], profile=p.profile.id,
                           state_dir=str(self.state_dir),
                           card_ui=f'python -m hub.card_gui --revision {p.profile.id.rsplit(".", 1)[1]} --slots 1 2 --reader-state-dir "{self.state_dir}"'))

    def step(self):
        if not self.started or self.closed:
            raise RuntimeError('reader pair is not active')
        for row in self.models:
            if row['bridge'] is None:
                if not self._model_ready(row):
                    continue
                p = row['peer']
                p.guard()
                if self.identity(p.c.pid) != row['generation']:
                    raise RuntimeError('attached Cobra reader process generation changed')
                self._connect(row, lambda p, sock, ui: AttachedBridge(
                    p, sock, ui, self.identity, row['generation']))
            self._step_row(row, row['handshake_deadline'])
