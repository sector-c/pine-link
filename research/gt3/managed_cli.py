"""Explicit Linux community-test launcher for two to eight disposable GT3 VMs."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

from engines.ee_rpc_relay import NODES
from pine_sol import Pine
from platforms import get_backend
from research.gt3.managed_install import ManagedGt3Installation
from research.gt3.observe_stock import EXPECTED_IDENTITY

ENGINE = 'gt3-managed-v1'


def wait_socket(runtime, process, timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError('PCSX2 exited before PINE became available')
        sockets = get_backend().private_sockets(runtime, recursive=True)
        if len(sockets) == 1:
            return sockets[0]
        if len(sockets) > 1:
            raise RuntimeError('ambiguous private PINE sockets')
        time.sleep(.2)
    raise RuntimeError('PINE socket not found; enable PINE in every profile')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pcsx2', type=Path)
    parser.add_argument('--cabinet-group', type=Path, help='experimental generated disposable GT3 group')
    parser.add_argument('--iso', type=Path)
    parser.add_argument('--profiles', type=Path, nargs='+', metavar='PROFILE',
                        help='2..8 independent disposable PCSX2 data directories')
    parser.add_argument('--disposable', action='store_true', required=True,
                        help='confirm all profiles are disposable and may be forcibly terminated')
    args = parser.parse_args(argv)
    if args.cabinet_group is not None:
        if any(value is not None for value in (args.pcsx2, args.iso, args.profiles)):
            parser.error('--cabinet-group cannot be combined with explicit executable, ISO or profiles')
        from cabinet_gt3 import group_lease
        try:
            with group_lease(args.cabinet_group) as ((exe, isos, profiles), completed):
                status = _run(parser, exe, isos, profiles)
                completed.append(status)
                return status
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            parser.error(str(exc))
    if any(value is None for value in (args.pcsx2, args.iso, args.profiles)):
        parser.error('explicit executable, ISO and profiles or --cabinet-group required')
    profiles = tuple(p.resolve() for p in args.profiles)
    return _run(parser, args.pcsx2.resolve(), (args.iso.resolve(),)*len(profiles), profiles)


def _run(parser, exe, isos, profiles):
    from protocol_registry import scan
    backend = get_backend()
    if not backend.capabilities.managed_launch:
        parser.error('GT3 managed testing currently supports Linux only')

    if not exe.is_file() or not os.access(exe, os.X_OK) or any(not iso.is_file() for iso in isos):
        parser.error('use an existing executable and original ISO')
    if not 2 <= len(profiles) <= NODES:
        parser.error('2..8 disposable profile directories required')
    if (any(not p.is_dir() for p in profiles) or len(set(profiles)) != len(profiles)
            or any(a in b.parents for a in profiles for b in profiles if a != b)):
        parser.error('separate, non-nested disposable preconfigured profile directories required')
    registry = scan(Path(__file__).resolve().parents[2] / 'protocols')
    profile = registry.entries.get(EXPECTED_IDENTITY)
    if profile is None or profile.engine != ENGINE:
        parser.error('GT3 managed protocol is not installed or is disabled')
    if len(profiles) > profile.nodes:
        parser.error(f'GT3 protocol allows at most {profile.nodes} managed nodes')
    processes, peers = [], []
    session = None
    def stop(*_):
        raise KeyboardInterrupt
    previous = signal.signal(signal.SIGTERM, stop)
    previous_int = signal.getsignal(signal.SIGINT)
    try:
        with tempfile.TemporaryDirectory(prefix='pine-gt3-') as temp:
            try:
                for i, path in enumerate(profiles):
                    runtime = Path(temp) / str(i)
                    runtime.mkdir(mode=0o700)
                    process = backend.launch([str(exe), '-batch', '-datapath', str(path),
                                                '-fastboot', '-nofullscreen', '--', str(isos[i])], runtime)
                    processes.append(process)
                    endpoint = wait_socket(runtime, process)
                    peers.append(Pine(str(endpoint)))
                    print(f'GT3 node {i + 1}/{len(profiles)}: private PINE endpoint ready', flush=True)
                print(f'Pause ALL {len(profiles)} initialized GT3 VMs before entering i.LINK Battle. '
                      'Use the emulator pause control, not the game pause menu.', flush=True)
                input('Press Enter when all VMs are paused and will remain paused: ')
                session = ManagedGt3Installation(peers, processes, explicitly_disposable=True)
                session.install()
                print('GT3 installed. Resume ALL VMs and enter Arcade > i.LINK Battle. '
                      'Ctrl+C stops all owned VMs; do not reset or load states.', flush=True)
                last = time.monotonic()
                while True:
                    status = session.poll()
                    if time.monotonic() - last >= 5:
                        print(json.dumps(status), flush=True)
                        last = time.monotonic()
                    time.sleep(.02)
            finally:
                signal.signal(signal.SIGINT, signal.SIG_IGN)
                signal.signal(signal.SIGTERM, signal.SIG_IGN)
                if session is not None:
                    session.dispose()
                else:
                    for p in processes:
                        if p.poll() is None:
                            p.terminate()
                    for p in processes:
                        try:
                            p.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            p.kill()
                            p.wait(timeout=5)
                for peer in peers:
                    peer.close()
    except KeyboardInterrupt:
        return 0
    except (RuntimeError, OSError, EOFError, ValueError, subprocess.SubprocessError) as exc:
        print('GT3 session ended:', exc, file=sys.stderr, flush=True)
        return 1
    finally:
        signal.signal(signal.SIGTERM, previous)
        signal.signal(signal.SIGINT, previous_int)


if __name__ == '__main__':
    raise SystemExit(main())
