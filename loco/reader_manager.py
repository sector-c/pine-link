# SPDX-License-Identifier: GPL-3.0-only
"""PiNE.READER: opt-in, fail-closed lifecycle for external Sanwa reader processes.

This manager does not inject a UART interface into PCSX2x6 or claim that a
launched YACardEmu is communicating successfully with a game. It supervises
independent, already-compatible emulator sessions and local reader backends.
"""
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request



@dataclass(frozen=True)
class Cabinet:
    slot: int
    pine_endpoint: str

    def __post_init__(self):
        if type(self.slot) is not int or not 1 <= self.slot <= 8:
            raise ValueError('cabinet slot must be 1..8')
        if not isinstance(self.pine_endpoint, str) or not self.pine_endpoint:
            raise ValueError('PINE endpoint is required')


@dataclass(frozen=True)
class ReaderStatus:
    slot: int
    profile: str | None
    state: str
    detail: str
    uart_endpoint: str


class ReaderController:
    """Single-threaded controller; call advance() on the owning supervisor loop.

    The emulator must be an explicitly prepared PCSX2x6 with its local ACUART
    adapter pointing at the matching, deterministic socket path.  An ordinary
    stock PCSX2x6 process cannot magically acquire this interface.
    """
    def __init__(self, cabinets, *, state_dir, yacardemu, model='C1231BR',
                 baud=9600, parity='even', api_base=19120, quiet_seconds=1.0,
                 pine_factory=None, fingerprint=None, bridge_factory=None,
                 process_factory=None, card_probe=None, clock=None):
        cabinets = tuple(cabinets)
        if not 1 <= len(cabinets) <= 8 or len({c.slot for c in cabinets}) != len(cabinets):
            raise ValueError('one to eight unique cabinet slots required')
        if len({c.pine_endpoint for c in cabinets}) != len(cabinets):
            raise ValueError('PINE endpoints must be distinct')
        if model not in ('C1231BR', 'C1231LR', 'S31R'):
            raise ValueError('unsupported reader model')
        if parity not in ('none', 'even', 'odd') or baud not in (4800, 9600, 19200, 38400):
            raise ValueError('invalid serial setup')
        if type(api_base) is not int or not 1024 <= api_base <= 65527:
            raise ValueError('invalid local API port range')
        if not 0 <= quiet_seconds <= 30:
            raise ValueError('invalid quiet interval')
        if bridge_factory is None:
            from .pty_bridge import LoCoPTYBridge
            bridge_factory = LoCoPTYBridge
        if pine_factory is None:
            from pine_sol import Pine
            pine_factory = Pine
        if fingerprint is None:
            from arcade_profiles import identify
            fingerprint = identify
        exe = Path(yacardemu).expanduser().resolve()
        if not exe.is_file() or not os.access(exe, os.X_OK):
            raise ValueError('YACardEmu must be an existing executable file')
        self.cabinets = cabinets
        requested_state = Path(state_dir).expanduser()
        if requested_state.is_symlink():
            raise ValueError('symbolic-link state directory not allowed')
        self.state_dir = requested_state.absolute()
        self.executable = exe
        self.model, self.baud, self.parity = model, baud, parity
        self.api_base = api_base
        self.quiet_seconds = quiet_seconds
        self._pine_factory = pine_factory
        self._fingerprint = fingerprint
        self._bridge_factory = bridge_factory
        self._process_factory = process_factory or subprocess.Popen
        # YACardEmu's legacy hasCard HTTP field is not updated by C1231BR
        # (nor set true by C1231LR), so it is NOT safe to trust for shutdown.
        # Only a separately validated, intentionally injected status probe
        # may currently authorize automatic unload.
        self._card_probe = card_probe
        self._clock = clock or time.monotonic
        self._peers = {}
        self._sessions = {}
        self._detail = {}
        self._closed = False
        self._stopping = False

    def uart_endpoint(self, slot):
        if slot not in {c.slot for c in self.cabinets}:
            raise ValueError('unknown cabinet slot')
        path = self.state_dir / 'run' / f'slot-{slot:02d}.sock'
        if len(os.fsencode(str(path))) >= 104:
            raise ValueError('Unix socket path too long for bridge')
        return path

    def describe(self):
        return tuple((c.slot, c.pine_endpoint, str(self.uart_endpoint(c.slot)))
                     for c in self.cabinets)

    def _probe_profile(self, cab):
        peer = self._peers.get(cab.slot)
        if peer is None:
            peer = self._pine_factory(cab.pine_endpoint)
            self._peers[cab.slot] = peer
        try:
            profile = self._fingerprint(peer)
            if getattr(profile, 'id', '') not in ('cobra.ex', 'cobra.jp'):
                return None
            return profile.id
        except (OSError, EOFError, RuntimeError, ValueError):
            peer.close()
            self._peers.pop(cab.slot, None)
            return None

    def _prepare_folders(self, slot, serial_path):
        self.state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.state_dir.chmod(0o700)
        cards = self.state_dir / 'cards' / f'slot-{slot:02d}'
        cards.mkdir(mode=0o700, parents=True, exist_ok=True)
        cards.chmod(0o700)
        sessions = self.state_dir / 'sessions'
        sessions.mkdir(mode=0o700, exist_ok=True)
        path = Path(tempfile.mkdtemp(prefix=f'slot-{slot:02d}-', dir=sessions))
        # Read-only assets are optional, and remain owned by the upstream binary.
        public = self.executable.parent / 'public'
        if public.is_dir():
            (path / 'public').symlink_to(public, target_is_directory=True)
        config = ('[config]\n'
                  f'targetdevice = {self.model}\n'
                  f'serialpath = {serial_path}\n'
                  f'serialbaud = {self.baud}\n'
                  f'serialparity = {self.parity}\n'
                  f'basepath = {cards}{os.sep}\n'
                  'autoselectedcard = card.bin\n'
                  'apihost = 127.0.0.1\n'
                  f'apiport = {self.api_base + slot}\n'
                  'autoopenweb = false\n')
        (path / 'config.ini').write_text(config, encoding='utf-8')
        (path / 'config.ini').chmod(0o600)
        return path

    def _start(self, cab, profile):
        slot = cab.slot
        socket_path = self.uart_endpoint(slot)
        socket_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        socket_path.parent.chmod(0o700)
        bridge = self._bridge_factory(socket_path)
        work = None
        handle = None
        log = None
        try:
            bridge.start()
            work = self._prepare_folders(slot, bridge.slave_path)
            log = (work / 'yacardemu.log').open('ab', buffering=0)
            handle = self._process_factory([str(self.executable)], cwd=str(work),
                                           stdin=subprocess.DEVNULL,
                                           stdout=log, stderr=subprocess.STDOUT,
                                           start_new_session=True)
            if handle.poll() is not None:
                raise RuntimeError('YACardEmu exited during startup')
            self._sessions[slot] = SimpleNamespace(bridge=bridge, process=handle,
                                                  profile=profile, work=work,
                                                  log=log, drain_since=None,
                                                  state='backend-started')
        except BaseException:
            if handle is not None and handle.poll() is None:
                handle.terminate()
                try:
                    handle.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    handle.kill()
                    handle.wait(timeout=2)
            if log is not None:
                log.close()
            bridge.stop()
            if work is not None:
                shutil.rmtree(work)
            raise

    def _stop(self, slot):
        active = self._sessions.pop(slot)
        process = active.process
        try:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=2)
        finally:
            active.bridge.stop()
            active.log.close()
            # Keep config and backend log as diagnostic evidence. Card files are
            # outside the session directory and are never removed here.

    def _status(self, cab, profile, state, detail=''):
        return ReaderStatus(cab.slot, profile, state, detail,
                            str(self.uart_endpoint(cab.slot)))

    def advance(self):
        """Discover Cobra and reconcile one external reader per configured slot."""
        if self._closed:
            raise RuntimeError('reader controller closed')
        results = []
        for cab in self.cabinets:
            wanted = None if self._stopping else self._probe_profile(cab)
            active = self._sessions.get(cab.slot)
            if active is None:
                if wanted is None:
                    results.append(self._status(cab, None, 'standby'))
                    continue
                try:
                    self._start(cab, wanted)
                    results.append(self._status(cab, wanted, 'backend-started',
                                                'UART response not yet confirmed'))
                except (OSError, RuntimeError, ValueError) as exc:
                    results.append(self._status(cab, wanted, 'fault', str(exc)))
                continue
            if active.process.poll() is not None:
                self._stop(cab.slot)
                results.append(self._status(cab, wanted, 'fault',
                                            'reader process exited; card persistence unverified'))
                continue
            if wanted == active.profile and not self._stopping:
                active.drain_since = None
                active.state = 'backend-started'
                results.append(self._status(cab, wanted, active.state,
                                            'not equivalent to verified reader communication'))
                continue
            if self._card_probe is None:
                active.drain_since = None
                active.state = 'shutdown-blocked'
                results.append(self._status(cab, active.profile, active.state,
                                            'reader occupancy/busy status unverified; '
                                            'automatic unload disabled'))
                continue
            try:
                has_card = self._card_probe(self.api_base + cab.slot)
            except (OSError, RuntimeError, ValueError) as exc:
                active.drain_since = None
                active.state = 'shutdown-blocked'
                results.append(self._status(cab, active.profile, active.state,
                                            'card status unavailable: ' + str(exc)))
                continue
            if has_card:
                active.drain_since = None
                active.state = 'card-in-reader'
                results.append(self._status(cab, active.profile, active.state,
                                            'waiting for safe card ejection before unload'))
                continue
            now = self._clock()
            if active.drain_since is None:
                active.drain_since = now
            if now - active.drain_since < self.quiet_seconds:
                results.append(self._status(cab, active.profile, 'draining',
                                            'waiting for card-free grace interval'))
                continue
            self._stop(cab.slot)
            results.append(self._status(cab, None, 'standby', 'reader stopped after card-free check'))
        return tuple(results)

    def shutdown(self, *, force=False):
        """Request graceful stop. Never claim successful release while card state is unknown."""
        self._stopping = True
        if force:
            for slot in tuple(self._sessions):
                self._stop(slot)
        else:
            self.advance()
        if self._sessions:
            return False
        for peer in self._peers.values():
            peer.close()
        self._peers.clear()
        self._closed = True
        return True


def probe_has_card(port):
    """Diagnostic only: upstream hasCard is NOT reliable for BR/LR occupancy."""
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/v1/hasCard', timeout=.35) as response:
            if response.status != 200:
                raise RuntimeError('unexpected local reader HTTP status')
            data = response.read(16).strip().lower()
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError('reader status API unavailable') from exc
    if data == b'true':
        return True
    if data == b'false':
        return False
    raise RuntimeError('reader status API returned invalid data')
