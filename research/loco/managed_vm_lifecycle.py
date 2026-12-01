# SPDX-License-Identifier: GPL-3.0-only
"""Managed stock-PCXS2x6 guest restart boundary for Cobra PiNE.READER.

A stock PINE socket has no atomic VM reset-prevention primitive. This tool
therefore only authorizes a **planned, operator-controlled** VM shutdown/Start
File sequence *after* the old writer has exited. It never sends a VM reset,
modifies PCSX2, sends input to PCSX2, or claims arbitrary GUI resets are safe.

Phases:
    prepare  -- signal/await a verified bridge detach; remember emulator identity
    offline  -- require three separate, expected VM-shutdown PINE rejections
    arm      -- start NEW reader and NEW bridge processes BEFORE guest Start File
    verify   -- require the new bridge's Cobra INIT handshake, same emulator PID

There is no producer/consumer replay across phases and no old card session is
inherited. The state file is a single-use, local operator handoff.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
import uuid

from pine_sol import Pine
from .stop_stock_reader_for_reset import detach

_PHASES = ('detached', 'offline', 'armed', 'verified')


class LifecycleRejected(RuntimeError):
    pass


def process_start_ticks(pid):
    """Linux kernel process start time; protects against PID reuse."""
    if type(pid) is not int or pid <= 1:
        raise LifecycleRejected('invalid emulator PID')
    try:
        stat = (Path('/proc') / str(pid) / 'stat').read_text()
        tail = stat.rsplit(')', 1)[1].split()  # tail[0] is field 3
        return int(tail[19])                    # field 22 = starttime
    except (OSError, IndexError, ValueError) as e:
        raise LifecycleRejected(f'emulator PID {pid} not live') from e


def _same_emulator(state, start_ticks=process_start_ticks):
    if start_ticks(state['emulator_pid']) != state['emulator_start_ticks']:
        raise LifecycleRejected('emulator process generation changed')


def _pine_snapshot(path):
    peer = Pine(path)
    try:
        info = peer.info()
        snapshot = peer.connection_snapshot()
        if snapshot is None or snapshot[1] is None:
            raise LifecycleRejected('PINE peer PID is unavailable')
        return info, snapshot[1]
    finally:
        peer.close()


def _write_state(path, state, *, initial=False):
    path = Path(path)
    if not path.is_absolute():
        raise LifecycleRejected('state path must be absolute')
    data = (json.dumps(state, sort_keys=True, indent=2) + '\n').encode()
    if initial:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, data)
            os.fsync(fd)
        finally:
            os.close(fd)
    else:
        tmp = path.with_name(path.name + f'.{os.getpid()}.tmp')
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, data)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(tmp, path)


def _load_state(path):
    path = Path(path)
    if not path.is_absolute() or path.is_symlink():
        raise LifecycleRejected('invalid state path')
    if path.stat().st_mode & 0o077:
        raise LifecycleRejected('lifecycle state file must be owner-only (0600)')
    state = json.loads(path.read_text())
    if (state.get('format') != 'managed_cobra_guest_epoch_v1' or
            state.get('phase') not in _PHASES or
            not isinstance(state.get('session'), str) or
            not isinstance(state.get('emulator_pid'), int)):
        raise LifecycleRejected('unrecognized lifecycle state')
    return state


def _reader_process(pid, expected_socket):
    try:
        argv=(Path('/proc')/str(pid)/'cmdline').read_bytes().split(b'\0')
    except OSError:
        return False
    return (len(argv)>2 and Path(os.fsdecode(argv[0])).name ==
            'reader_socket_cobra_lifecycle' and
            os.fsdecode(argv[1]) == str(expected_socket))


def _process_exited(pid):
    try:
        stat=(Path('/proc')/str(pid)/'stat').read_text()
        return stat.rsplit(')',1)[1].split()[0] == 'Z'
    except FileNotFoundError:
        return True


def stop_old_reader(pid, socket_path, *, is_reader=_reader_process,
                    exited=_process_exited, sleep=time.sleep,
                    clock=time.monotonic, timeout=5):
    if not isinstance(pid,int) or pid<=1 or not Path(socket_path).is_absolute():
        raise LifecycleRejected('invalid original reader process identity')
    if not is_reader(pid,socket_path):
        if exited(pid):
            return
        raise LifecycleRejected('refusing to signal unrelated reader PID')
    fd=os.pidfd_open(pid)
    try:
        if not is_reader(pid,socket_path):
            if exited(pid):
                return
            raise LifecycleRejected('original reader process changed before signal')
        signal.pidfd_send_signal(fd, signal.SIGTERM)
    finally:
        os.close(fd)
    deadline=clock()+timeout
    while clock()<deadline:
        if not is_reader(pid,socket_path):
            if exited(pid):
                return
            raise LifecycleRejected('original reader PID changed during detach')
        sleep(.05)
    raise LifecycleRejected('old reader process still active; no new epoch permitted')


def prepare(bridge_pid, pine, state_path, *, bridge_log, old_reader_pid=None,
            old_reader_socket=None, stop_reader=stop_old_reader,
            detach_bridge=detach, snapshot=_pine_snapshot,
            start_ticks=process_start_ticks):
    if not Path(pine).is_absolute():
        raise LifecycleRejected('absolute PINE path required')
    if Path(state_path).exists():
        raise LifecycleRejected('lifecycle state already exists; refusing replay')
    if (old_reader_pid is None) != (old_reader_socket is None):
        raise LifecycleRejected('old reader PID and socket must be supplied together')
    detached = detach_bridge(bridge_pid, pine, bridge_log=bridge_log)
    if detached.get('status') != 'bridge_detached':
        raise LifecycleRejected('bridge detach did not finish')
    if old_reader_pid is not None:
        stop_reader(old_reader_pid, old_reader_socket)
    (identity, vm_status), emulator_pid = snapshot(str(pine))
    if type(detached.get('emulator_pid')) is not int or detached['emulator_pid'] != emulator_pid:
        raise LifecycleRejected('detached bridge and PINE emulator identities differ')
    if vm_status not in (0, 1):
        raise LifecycleRejected('guest not running or paused at detach boundary')
    if identity[0].lower() != 'nm00021':
        raise LifecycleRejected('unexpected Cobra game metadata')
    state = dict(format='managed_cobra_guest_epoch_v1', phase='detached',
                 session=uuid.uuid4().hex, pine=str(pine),
                 emulator_pid=emulator_pid,
                 emulator_start_ticks=start_ticks(emulator_pid),
                 old_bridge_pid=bridge_pid, old_reader_pid=old_reader_pid,
                 old_game=identity[0],
                 host_responses_inherited=0, guest_writes_during_shutdown=0,
                 read_only_restart=True)
    _write_state(state_path, state, initial=True)
    return state


def shutdown_probe(path, expected_pid=None):
    """Query PINE VM status on its own; metadata rejection is not shutdown.

    Status observation is not an atomic reset execution boundary.
    """
    peer = Pine(str(path))
    try:
        status = peer.vm_status()
        snapshot = peer.connection_snapshot()
        if snapshot is None or snapshot[1] is None:
            raise LifecycleRejected('PINE peer PID unavailable during shutdown')
        if expected_pid is not None and snapshot[1] != expected_pid:
            raise LifecycleRejected('PINE peer changed during shutdown')
    except (OSError, EOFError, TimeoutError, RuntimeError, ValueError) as exc:
        raise LifecycleRejected(f'PINE shutdown status unverified: {exc}') from exc
    finally:
        peer.close()
    if status == 2:
        return 'shutdown'
    if status in (0, 1):
        return 'running'
    raise LifecycleRejected(f'unknown VM status {status}')


def confirm_offline(state_path, *, probe=shutdown_probe, sleep=time.sleep,
                    start_ticks=process_start_ticks, samples=3, delay=.2):
    state = _load_state(state_path)
    if state['phase'] != 'detached':
        raise LifecycleRejected('shutdown confirmation out of phase')
    if not 3 <= samples <= 10 or not 0.05 <= delay <= 2:
        raise LifecycleRejected('invalid shutdown sampling bounds')
    for i in range(samples):
        _same_emulator(state, start_ticks)
        observed = (probe(state['pine'], expected_pid=state['emulator_pid'])
                    if probe is shutdown_probe else probe(state['pine']))
        if observed != 'shutdown':
            raise LifecycleRejected('guest still running; do not arm new reader')
        if i != samples - 1:
            sleep(delay)
    _same_emulator(state, start_ticks)
    state['phase'] = 'offline'
    state['observed_shutdown_samples'] = samples
    _write_state(state_path, state)
    return state


def _spawn(cmd, log_path, *, cwd=None):
    log = open(log_path, 'xb')
    try:
        return subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL,
                                stdout=log, stderr=subprocess.STDOUT,
                                start_new_session=True)
    finally:
        log.close()


def arm(state_path, *, reader_exe, reader_socket, cards_dir, code_root,
        log_dir, seconds=420, start_ticks=process_start_ticks,
        probe=shutdown_probe, spawn=_spawn, sleep=time.sleep):
    state = _load_state(state_path)
    if state['phase'] != 'offline':
        raise LifecycleRejected('new guest attachment not permitted without offline phase')
    _same_emulator(state, start_ticks)
    observed = (probe(state['pine'], expected_pid=state['emulator_pid'])
                if probe is shutdown_probe else probe(state['pine']))
    if observed != 'shutdown':
        raise LifecycleRejected('guest already started; cannot safely arm fresh bridge')
    paths = [Path(reader_exe), Path(reader_socket), Path(cards_dir),
             Path(code_root), Path(log_dir)]
    if not all(p.is_absolute() for p in paths):
        raise LifecycleRejected('all paths must be absolute')
    exe, sock_path, cards, root, logs = paths
    if not exe.is_file() or not os.access(exe, os.X_OK):
        raise LifecycleRejected('reader executable not found')
    if not (root / 'research/loco/stock_uart_bridge_owner.py').is_file():
        raise LifecycleRejected('qualified owner bridge not found')
    if not cards.is_dir() or not logs.is_dir() or sock_path.exists():
        raise LifecycleRejected('new empty socket and existing cards/log dirs required')
    if list(cards.iterdir()):
        raise LifecycleRejected('fresh reader card directory must be empty')
    prefix = state['session']
    reader_log = logs / f'{prefix}.reader.log'
    bridge_log = logs / f'{prefix}.bridge.log'
    if reader_log.exists() or bridge_log.exists():
        raise LifecycleRejected('logs for this generation already exist')
    reader = None
    bridge = None
    try:
        reader = spawn([str(exe), str(sock_path), str(cards)], str(reader_log))
        for _ in range(40):
            if reader.poll() is not None:
                raise LifecycleRejected('fresh reader process terminated before listening')
            if sock_path.is_socket():
                break
            sleep(.05)
        else:
            raise LifecycleRejected('reader UNIX socket was not opened')
        cmd = [sys.executable, '-u', '-m',
               'research.loco.stock_uart_bridge_owner',
               '--pine', state['pine'], '--reader-socket', str(sock_path),
               '--disposable-guest-writes', '--seconds', str(seconds),
               '--poll-ms', '1', '--max-ee-backlog', '32', '--max-delay', '8',
               '--coalesce-identical-status']
        bridge = spawn(cmd, str(bridge_log), cwd=str(root))
        sleep(.1)
        if bridge.poll() is not None:
            raise LifecycleRejected('new bridge exited before guest start')
        _same_emulator(state, start_ticks)
        state.update(phase='armed', reader_pid=reader.pid, bridge_pid=bridge.pid,
                     reader_socket=str(sock_path), reader_log=str(reader_log),
                     bridge_log=str(bridge_log), host_responses_inherited=0)
        _write_state(state_path, state)
        return state
    except BaseException:
        for child in (bridge, reader):
            if child is not None and child.poll() is None:
                child.terminate()
                try:child.wait(timeout=3)
                except subprocess.TimeoutExpired:pass
        raise


def verify(state_path, *, start_ticks=process_start_ticks):
    state = _load_state(state_path)
    if state['phase'] != 'armed':
        raise LifecycleRejected('verify requires armed session')
    _same_emulator(state, start_ticks)
    bridge_log = Path(state['bridge_log']).read_text(errors='replace')
    reader_log = Path(state['reader_log']).read_text(errors='replace')
    if '"status": "fail_closed"' in bridge_log:
        raise LifecycleRejected('new bridge rejected guest; cannot verify')
    found = None
    for line in bridge_log.splitlines():
        if line.startswith('OWNER_MODE_ATTACH '):
            found = json.loads(line.split(' ', 1)[1])
    if found is None or found.get('pid') != state['emulator_pid'] or found.get('io') != 0:
        raise LifecycleRejected('new guest UART epoch not attached with empty RX producer')
    if not ('CONNECT ' in reader_log and
            '02 07 10 00 00 00 31 03 25' in reader_log and
            '02 06 10 30 30 30 03 25' in reader_log):
        raise LifecycleRejected('fresh guest C1231LR initialization exchange not yet completed')
    _same_emulator(state, start_ticks)
    state['phase'] = 'verified'
    state['handshake'] = 'Cobra EX 0x10 -> authentic reader status'
    _write_state(state_path, state)
    return state


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    prepare_args = sub.add_parser('prepare')
    prepare_args.add_argument('--state', required=True, type=Path)
    prepare_args.add_argument('--pine', required=True, type=Path)
    prepare_args.add_argument('--bridge-pid', type=int, required=True)
    prepare_args.add_argument('--bridge-log', type=Path, required=True)
    prepare_args.add_argument('--old-reader-pid', type=int)
    prepare_args.add_argument('--old-reader-socket', type=Path)
    offline_args = sub.add_parser('offline')
    offline_args.add_argument('--state', required=True, type=Path)
    arm_args = sub.add_parser('arm')
    arm_args.add_argument('--state', required=True, type=Path)
    for arg in ('reader-exe', 'reader-socket', 'cards-dir', 'code-root', 'log-dir'):
        arm_args.add_argument('--' + arg, required=True, type=Path)
    verify_args = sub.add_parser('verify')
    verify_args.add_argument('--state', required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == 'prepare':
            state = prepare(args.bridge_pid, args.pine, args.state,
                            bridge_log=args.bridge_log,
                            old_reader_pid=args.old_reader_pid,
                            old_reader_socket=args.old_reader_socket)
        elif args.action == 'offline':
            state = confirm_offline(args.state)
        elif args.action == 'arm':
            state = arm(args.state, reader_exe=args.reader_exe,
                        reader_socket=args.reader_socket, cards_dir=args.cards_dir,
                        code_root=args.code_root, log_dir=args.log_dir)
        else:
            state = verify(args.state)
        print(json.dumps(dict(status='ok', action=args.action,
                              phase=state['phase'],
                              emulator_pid=state['emulator_pid'],
                              session=state['session']), sort_keys=True), flush=True)
        return 0
    except (LifecycleRejected, RuntimeError, ValueError, OSError) as e:
        print(json.dumps(dict(status='fail_closed', action=args.action,
                              reason=str(e)), sort_keys=True), flush=True)
        return 2

if __name__ == '__main__':
    raise SystemExit(main())
