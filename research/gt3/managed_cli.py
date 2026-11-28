"""Explicit Linux community-test launcher for two disposable GT3 VMs."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

from pine_go import Pine
from research.gt3.managed_install import ManagedGt3Installation
from research.gt3.observe_stock import EXPECTED_IDENTITY

ENGINE = 'gt3-managed-v1'


def wait_socket(runtime, process, timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError('PCSX2 exited before PINE became available')
        sockets = [p for p in runtime.rglob('pcsx2.sock*') if p.is_socket()]
        if len(sockets) == 1:
            return sockets[0]
        if len(sockets) > 1:
            raise RuntimeError('ambiguous private PINE sockets')
        time.sleep(.2)
    raise RuntimeError('PINE socket not found; enable PINE in both profiles')


def main(argv=None):
    from protocol_registry import scan
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pcsx2', type=Path, required=True)
    parser.add_argument('--iso', type=Path, required=True)
    parser.add_argument('--profiles', type=Path, nargs=2, required=True,
                        metavar=('PROFILE_A', 'PROFILE_B'))
    parser.add_argument('--disposable', action='store_true', required=True,
                        help='confirm both profiles are disposable and may be forcibly terminated')
    args = parser.parse_args(argv)
    if not sys.platform.startswith('linux'):
        parser.error('GT3 managed testing currently supports Linux only')
    exe, iso = args.pcsx2.resolve(), args.iso.resolve()
    profiles = tuple(p.resolve() for p in args.profiles)
    if not exe.is_file() or not os.access(exe, os.X_OK) or not iso.is_file():
        parser.error('use an existing executable and original ISO')
    if (any(not p.is_dir() for p in profiles) or profiles[0] == profiles[1]
            or profiles[0] in profiles[1].parents or profiles[1] in profiles[0].parents):
        parser.error('two separate disposable preconfigured profile directories required')
    registry = scan(Path(__file__).resolve().parents[2] / 'protocols')
    profile = registry.entries.get(EXPECTED_IDENTITY)
    if profile is None or profile.engine != ENGINE:
        parser.error('GT3 managed protocol is not installed or is disabled')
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
                    env = dict(os.environ, TMPDIR=str(runtime), XDG_RUNTIME_DIR=str(runtime))
                    process = subprocess.Popen([str(exe), '-batch', '-datapath', str(path),
                                                '-fastboot', '-nofullscreen', '--', str(iso)], env=env,
                                               start_new_session=True)
                    processes.append(process)
                    peers.append(Pine(str(wait_socket(runtime, process))))
                print('Pause BOTH initialized GT3 VMs before entering i.LINK Battle. '
                      'Use the emulator pause control, not the game pause menu.', flush=True)
                input('Press Enter when both VMs are paused and will remain paused: ')
                session = ManagedGt3Installation(peers, processes, explicitly_disposable=True)
                session.install()
                print('GT3 installed. Resume BOTH VMs and enter Arcade > i.LINK Battle. '
                      'Ctrl+C stops both owned VMs; do not reset or load states.', flush=True)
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
