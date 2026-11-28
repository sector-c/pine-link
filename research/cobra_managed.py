"""Explicit process-owned Cobra sessions, stock Linux PCSX2X6 only.

The worker is the sole PINE user while leased. No automatic admission or hot
recovery; even a normal stop disposes both owned VMs before releasing a lease.
"""
import argparse
import configparser
import json
import os
from pathlib import Path
import signal
import socket
import stat
import struct
import subprocess
import sys
import threading
import time

from pine_go import Pine
from research.cobra_continuous_session import Startup
from research.cobra_continuous_ex_jp_candidate import run


class Stopped(RuntimeError):
    pass


class OwnedPair:
    def __init__(self, processes, timeout=15):
        self.processes = tuple(processes)
        if len(self.processes) != 2 or len({p.pid for p in self.processes}) != 2:
            raise ValueError('two distinct owned process handles required')
        self.timeout = timeout
        self.stop = threading.Event()

    def check(self):
        if self.stop.is_set():
            raise Stopped('managed session stopped')
        if any(p.poll() is not None for p in self.processes):
            raise RuntimeError('owned emulator exited; dispose both cabinets')

    def dispose(self):
        self.stop.set()
        # Try every handle even if another fails. Never target arbitrary PIDs.
        errors = []
        for p in self.processes:
            try:
                if p.poll() is None: p.terminate()
            except OSError as exc: errors.append(str(exc))
        for p in self.processes:
            try:
                if p.poll() is None:
                    try: p.wait(timeout=self.timeout)
                    except subprocess.TimeoutExpired:
                        p.kill(); p.wait(timeout=self.timeout)
            except (OSError, subprocess.SubprocessError) as exc: errors.append(str(exc))
        if any(p.poll() is None for p in self.processes):
            raise RuntimeError('owned emulator still alive: ' + '; '.join(errors))
        return [p.returncode for p in self.processes]


def socket_key(path):
    st = Path(path).lstat()
    if not stat.S_ISSOCK(st.st_mode):
        raise RuntimeError('expected private Unix socket, not symlink/file')
    return st.st_dev, st.st_ino


class OwnedPine(Pine):
    def __init__(self, endpoint, process, pair):
        super().__init__(endpoint)
        self.process, self.pair = process, pair
        self.key = socket_key(endpoint)
        self.armed = False

    def _connect(self):
        if self.armed:
            raise RuntimeError('managed PINE disconnected after initialization; no reconnect')
        self.pair.check()
        if socket_key(self.endpoint) != self.key:
            raise RuntimeError('private PINE socket replaced')
        s = super()._connect()
        try:
            pid, uid, gid = struct.unpack('3i', s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            if pid != self.process.pid or uid != os.getuid() or socket_key(self.endpoint) != self.key:
                raise RuntimeError('PINE peer is not the owned emulator process')
        except BaseException:
            self._close_locked()
            raise
        return s

    def call(self, command):
        self.pair.check()
        # Startup and relay writes use the already authenticated persistent socket.
        if self.armed and socket_key(self.endpoint) != self.key:
            raise RuntimeError('private PINE socket replaced')
        return super().call(command)


class ManagedDriver:
    """Hub poll/close contract. One worker, never touches clients from poll."""
    def __init__(self, pair, evidence, seconds, startup_timeout, *, startup=Startup, relay=run):
        self.pair, self.evidence = pair, Path(evidence)
        self.seconds, self.startup_timeout = seconds, startup_timeout
        self.startup, self.relay = startup, relay
        self.worker = None
        self.error = None
        self.state = 'waiting'
        self.exit_codes = None
        self.expected_clients = None

    def _work(self, clients):
        try:
            self.state = 'initializing'
            startup = self.startup(clients)
            def arm():
                self.pair.check()
                for p in clients: p.armed = True
            result = startup.initialize(self.startup_timeout, health=self.pair.check, before_write=arm)
            (self.evidence/'initialization.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
            self.state = 'relaying'
            print('Cobra managed:', result['revision'], result['cabinet_endpoints'], flush=True)
            self.relay(startup.clients, self.evidence, self.seconds, profile=startup.map.profile, cold=True)
            self.state = 'finished'
        except Stopped:
            self.state = 'stopped'
        except BaseException as exc:
            self.error = exc
            self.state = 'faulted'

    def poll(self, clients):
        if self.expected_clients is not None and (len(clients) != len(self.expected_clients) or
                any(a is not b for a, b in zip(clients, self.expected_clients))):
            raise RuntimeError('hub supplied a different PINE client; refuse admission')
        if self.worker is None:
            self.pair.check()
            self.worker = threading.Thread(target=self._work, args=(tuple(clients),), daemon=False)
            self.worker.start()
        alive = self.worker.is_alive()
        if self.error is not None:
            raise RuntimeError('Cobra worker fault: ' + str(self.error)) from self.error
        if not alive: return False
        try: self.pair.check()
        except BaseException as exc:
            self.error = exc
            raise
        return True

    def close(self, clients):
        self.pair.stop.set()
        if self.worker is not None: self.worker.join(timeout=4)
        # Stock PINE's shutdown can wait for an idle connected client. Cobra
        # has no resident guest hooks: close IPC after the worker is quiescent,
        # while retaining the lease until both owned processes have exited.
        quiescent = self.worker is None or not self.worker.is_alive()
        errors = []
        def close_clients():
            for p in clients:
                try: p.close()
                except Exception as exc: errors.append(str(exc))
        if quiescent: close_clients()
        codes = self.pair.dispose()
        if not quiescent:
            self.worker.join(timeout=4)
            if self.worker.is_alive(): raise RuntimeError('Cobra worker still alive; quarantine lease')
            close_clients()
        self.exit_codes = codes
        (self.evidence/'disposal.json').write_text(json.dumps({
            'all_owned_exited': True, 'exit_codes': self.exit_codes,
            'relay_state': self.state, 'error': str(self.error) if self.error else None,
            'close_errors': errors}, indent=2), encoding='utf-8')
        if errors: raise RuntimeError('PINE close failed after process disposal: ' + '; '.join(errors))


def cabinet(root):
    root = Path(root).resolve(strict=True)
    data = root/'data'
    app = data/'PCSX2x6'
    games = root/'games'
    configs = tuple(games.glob('*.acgame'))
    if len(configs) != 1: raise ValueError('one .acgame per cabinet games directory required')
    cfg = configs[0]
    def local(path):
        if path.resolve() != path or not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError('expected independent regular cabinet file: ' + str(path))
        return path
    ini = local(app/'inis/PCSX2.ini')
    local(cfg)
    settings = configparser.ConfigParser(interpolation=None, strict=False)
    settings.read(ini, encoding='utf-8')
    if not settings.getboolean('EmuCore','EnablePINE',fallback=False) or settings.getboolean('UI','StartPaused',fallback=False):
        raise ValueError('enable PINE and disable StartPaused in both profiles')
    if settings.get('Folders','MemoryCards',fallback='memcards') != 'memcards':
        raise ValueError('managed profiles require local memcards folder')
    for folder in settings['Folders'].values():
        path = (app/folder).resolve()
        if app not in path.parents: raise ValueError('profile folder escapes disposable data directory')
    game = configparser.ConfigParser(interpolation=None)
    game.read(cfg, encoding='utf-8')
    if game.get('game','gameid').upper() != 'NM00021': raise ValueError('Cobra .acgame required')
    sub = game.get('data','subdir'); dongle = game.get('data','dongle')
    for name in (sub,dongle,game.get('data','elf')):
        if Path(name).name != name or name in ('','.','..'): raise ValueError('local cabinet filenames required')
    local(games/sub/'sram.bin'); local(games/sub/game.get('data','elf')); local(app/'memcards'/dongle)
    return root, data, cfg


def wait_sockets(runtimes, pair, timeout=60):
    deadline = time.monotonic()+timeout
    while time.monotonic()<deadline:
        pair.check()
        found=[]
        for runtime in runtimes:
            paths=[p for p in runtime.glob('pcsx2.sock*') if not p.is_symlink() and p.is_socket()]
            if len(paths)>1: raise RuntimeError('ambiguous private PINE sockets')
            found.append(paths[0] if paths else None)
        if all(found): return found
        time.sleep(.05)
    raise RuntimeError('private PINE socket timeout')


def drive(driver, clients, *, hub=None):
    """Run one owned pair; a supplied hub remains open for its owner."""
    clients = tuple(clients)
    driver.expected_clients = clients
    if hub is None:
        try:
            while driver.poll(clients): time.sleep(.05)
        finally: driver.close(clients)
    else:
        # Require observed process and transport generations before admission.
        # This is additional to OwnedPine's kernel credential and socket checks.
        hub.tick()
        names = tuple(p.endpoint for p in clients)
        observed = {n.endpoint: n for n in hub.snapshot()}
        nodes = tuple(observed.get(name) for name in names)
        for node, p in zip(nodes, clients):
            if (node is None or node.vm_state != 'running' or
                    node.process is None or node.process.pid != p.process.pid or
                    node.connection_epoch is None):
                raise RuntimeError('managed admission requires running owned process and transport evidence')
        driver.pair.check()
        sid = hub.start_session(names, driver, expected_tokens=tuple(n.token for n in nodes))
        try:
            while any(n.session == sid for n in hub.snapshot()):
                hub.tick(); time.sleep(.05)
        finally:
            if any(n.session == sid for n in hub.snapshot()):
                if not hub.stop_session(sid):
                    raise RuntimeError('hub lease cleanup failed')
        events = hub.session_events(sid)
        if any(e.kind == 'session_cleanup_failed' for e in events):
            raise RuntimeError('hub lease cleanup failed')
        faults = [e.detail for e in events if e.kind == 'session_faulted']
        if faults:
            raise RuntimeError('hub session fault: ' + '; '.join(faults))
        if not any(e.kind == 'session_ended' for e in events):
            raise RuntimeError('missing confirmed hub session completion')
    if driver.error is not None: raise RuntimeError('Cobra worker failed: ' + str(driver.error)) from driver.error
    if driver.state != 'finished' or driver.exit_codes is None:
        raise RuntimeError('Cobra session ended without completed relay and confirmed disposal')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pcsx2', type=Path, required=True)
    parser.add_argument('--profiles', type=Path, nargs=2, required=True, help='two disposable cabinet roots containing data/ and games/')
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--seconds', type=int, default=180)
    parser.add_argument('--startup-timeout', type=int, default=130)
    parser.add_argument('--hub', action='store_true', help='use explicit persistent hub lease (requires hub module)')
    parser.add_argument('--confirm-disposable', action='store_true', required=True)
    args=parser.parse_args(argv)
    if not sys.platform.startswith('linux'): parser.error('managed Cobra currently Linux only')
    if not 1<=args.seconds<=1800 or not 1<=args.startup_timeout<=300: parser.error('invalid bounded duration')
    try:
        import fcntl
        exe=args.pcsx2.resolve(strict=True)
        if not exe.is_file() or not os.access(exe,os.X_OK): raise ValueError('executable required')
        cabinets=[cabinet(p) for p in args.profiles]; roots=[c[0] for c in cabinets]
        if roots[0]==roots[1] or any(a in b.parents for a in roots for b in roots if a!=b): raise ValueError('distinct non-nested cabinet roots required')
        evidence=args.evidence.resolve()
        if any(evidence==r or r in evidence.parents for r in roots): raise ValueError('evidence must be outside cabinet roots')
        if args.hub:
            from hub.manager import HubManager
    except (OSError, ValueError, configparser.Error, ImportError) as exc: parser.error(str(exc))
    processes=[]; clients=[]; locks=[]; logs=[]; pair=None; driver=None; hub=None
    previous={}; old_umask=os.umask(0o077)
    def interrupt(*_): raise KeyboardInterrupt
    try:
        evidence.mkdir(mode=0o700)
        for root in roots:
            lock=os.open(root/'.cobra-managed.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
            locks.append(lock); fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for sig in (signal.SIGINT,signal.SIGTERM): previous[sig]=signal.signal(sig,interrupt)
        runtimes=[]
        for i,(root,data,cfg) in enumerate(cabinets):
            runtime=evidence/f'run{i+1}'; runtime.mkdir(mode=0o700); runtimes.append(runtime)
            env=dict(os.environ, XDG_RUNTIME_DIR=str(runtime), TMPDIR=str(runtime), XDG_DATA_HOME=str(data), XDG_CONFIG_HOME=str(root/'config'), XDG_CACHE_HOME=str(root/'cache'))
            log=(evidence/f'pcb{i+1}.log').open('w'); logs.append(log)
            processes.append(subprocess.Popen([str(exe),'-datapath',str(data),'-earlyconsolelog','-nofullscreen','-batch','--',str(cfg)],env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True))
            time.sleep(.35)
        pair=OwnedPair(processes)
        sockets=wait_sockets(runtimes,pair)
        clients=[OwnedPine(str(s),p,pair) for s,p in zip(sockets,processes)]
        driver=ManagedDriver(pair,evidence,args.seconds,args.startup_timeout)
        if args.hub:
            by_address={p.endpoint:p for p in clients}
            hub=HubManager(tuple(by_address),client_factory=by_address.__getitem__,interval=.05)
            # Metadata may not be ready on socket creation; bounded read-only wait.
            deadline=time.monotonic()+args.startup_timeout
            while not all(n.vm_state == 'running' and n.process is not None
                          and n.connection_epoch is not None for n in hub.snapshot()):
                pair.check(); hub.tick()
                if time.monotonic()>=deadline: raise RuntimeError('hub discovery timeout')
                time.sleep(.05)
        drive(driver,clients,hub=hub)
        return int(any(code!=0 for code in driver.exit_codes))
    except KeyboardInterrupt: return 130
    except (OSError,EOFError,RuntimeError,ValueError,subprocess.SubprocessError) as exc:
        print('Cobra managed session stopped:',exc,file=sys.stderr,flush=True); return 1
    finally:
        for sig in previous: signal.signal(sig,signal.SIG_IGN)
        try:
            if hub is not None: hub.close()
            if driver is not None and driver.exit_codes is None: driver.close(clients)
            elif pair is not None: pair.dispose()
            else:
                for p in processes:
                    if p.poll() is None: p.terminate()
                for p in processes:
                    try: p.wait(timeout=15)
                    except subprocess.TimeoutExpired: p.kill(); p.wait(timeout=15)
        finally:
            for p in clients: p.close()
            for log in logs: log.close()
            for lock in locks: os.close(lock)
            for sig,handler in previous.items(): signal.signal(sig,handler)
            os.umask(old_umask)


if __name__=='__main__': raise SystemExit(main())
