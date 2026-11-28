"""Explicit local JP cold-start research session (stock emulator, no X11).
Start independently prepared PCB1/PCB2 VMs normally before invoking this command.
Disposable profiles only. Not an automatic writable discovery or release path.
"""
import argparse
import json
from pathlib import Path
import os
import sys
import time

from arcade_profiles import JP, identify
from pine_go import Pine
from research.cobra_cold_start import ColdStart, snapshot
from research.cobra_cold_relay_candidate import run


def initialize(clients, timeout=130, *, clock=time.monotonic, sleep=time.sleep):
    """Wait for known running JP code, then apply the one-time startup sequence."""
    if type(timeout) is not int or not 1 <= timeout <= 300:
        raise ValueError('startup timeout must be within 1-300 seconds')
    initializer = ColdStart(clients, JP)
    deadline = clock() + timeout
    while clock() < deadline:
        try:
            recognized = all(identify(p) is JP and p.status() == 0 for p in clients)
        except (OSError, EOFError, RuntimeError):
            recognized = False
        if recognized:
            result = initializer.try_initialize(max_skew=600)
            if result is not None:
                return result
        sleep(.01)
    raise RuntimeError('cold-start readiness timeout; no initialization attempted')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pcb1', required=True, help='local PINE Unix socket or localhost port for Cobra')
    parser.add_argument('--pcb2', required=True, help='local PINE Unix socket or localhost port for Lady')
    parser.add_argument('--startup-timeout', type=int, default=130)
    parser.add_argument('--seconds', type=int, default=45)
    parser.add_argument('--evidence', required=True, type=Path, help='new private evidence directory')
    parser.add_argument('--confirm-disposable', action='store_true', required=True)
    args = parser.parse_args(argv)
    if not 1 <= args.seconds <= 120 or not 1 <= args.startup_timeout <= 300:
        parser.error('invalid bounded research duration')
    clients = []
    old_umask = os.umask(0o077)
    try:
        args.evidence.mkdir(mode=0o700)
        clients = [Pine(args.pcb1), Pine(args.pcb2)]
        result = initialize(clients, args.startup_timeout)
        (args.evidence/'initialization.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        print('native initialization applied; beginning bounded relay (not gameplay qualification)',flush=True)
        run(clients,args.evidence,args.seconds)
        return 0
    except (OSError, EOFError, RuntimeError, ValueError, KeyboardInterrupt) as exc:
        print(f'cold-start session stopped: {exc}; restart both disposable VMs before retrying',file=sys.stderr)
        return 1
    finally:
        for p in clients:p.close()
        os.umask(old_umask)


if __name__ == '__main__':
    raise SystemExit(main())
