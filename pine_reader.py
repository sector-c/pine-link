# SPDX-License-Identifier: GPL-3.0-only
#!/usr/bin/env python3
"""PiNE.READER: experimental automatic virtual-card reader manager (Linux)."""
import argparse
import json
from pathlib import Path
import signal
import sys
import time

from loco.reader_manager import Cabinet, ReaderController


def parse_cabinet(value):
    slot, sep, endpoint = value.partition('=')
    if not sep or not slot.isdecimal() or not endpoint:
        raise argparse.ArgumentTypeError('use SLOT=PINE_ENDPOINT, e.g. 1=/run/user/1000/pcsx2.sock')
    try:
        return Cabinet(int(slot), endpoint)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cabinet', action='append', type=parse_cabinet, required=True,
                        help='repeat for 1..8 cabinets, e.g. 1=/tmp/pcsx2-a.sock')
    parser.add_argument('--yacardemu', required=True, type=Path,
                        help='explicit path to a locally installed YACardEmu executable')
    parser.add_argument('--state-dir', type=Path,
                        default=Path.home() / '.local/share/pine-link/reader')
    parser.add_argument('--model', default='C1231BR', choices=['C1231BR','C1231LR','S31R'])
    parser.add_argument('--baud', type=int, default=9600)
    parser.add_argument('--parity', default='even', choices=['none', 'even', 'odd'])
    parser.add_argument('--api-base', type=int, default=19120)
    parser.add_argument('--interval', type=float, default=.5)
    parser.add_argument('--print-endpoints', action='store_true',
                        help='display required PCSX2x6 adapter endpoints; no launch')
    parser.add_argument('--experimental', action='store_true',
                        help='explicit consent to unqualified Cobra reader backend')
    args = parser.parse_args(argv)
    if sys.platform != 'linux':
        parser.error('PiNE.READER runtime is currently Linux-only; Windows is pending')
    if not 0.05 <= args.interval <= 10:
        parser.error('interval must be 0.05 to 10 seconds')
    try:
        manager = ReaderController(args.cabinet, state_dir=args.state_dir,
                                   yacardemu=args.yacardemu, model=args.model,
                                   baud=args.baud, parity=args.parity, api_base=args.api_base)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    for slot, pine, uart in manager.describe():
        print(json.dumps({'cabinet':slot, 'pine':pine, 'emulator_env':
                          {'PINE_LOCO_COBRA_ENDPOINT':uart}},sort_keys=True),flush=True)
    if args.print_endpoints:
        return 0
    if not args.experimental:
        parser.error('live reader work requires --experimental; PCSX2x6 must have opt-in LoCo adapter')
    signals = {'count':0}
    def stop_requested(_sig, _frame):
        signals['count'] += 1
    previous = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)}
    def request_shutdown(sig, frame):
        if sig == signal.SIGINT:
            stop_requested(sig, frame)
        else:
            signals['count'] = max(1, signals['count'])  # TERM requests graceful drain only
    for sig in previous:
        signal.signal(sig, request_shutdown)
    try:
        last = None
        while True:
            if signals['count'] >= 2:
                print('PiNE.READER: operator requested forced backend termination',file=sys.stderr)
                manager.shutdown(force=True)
                return 130
            if signals['count'] == 1:
                if manager.shutdown():
                    return 0
                rows = [s for s in manager.advance() if s.state != 'standby']
            else:
                rows = manager.advance()
            serial = tuple((r.slot,r.profile,r.state,r.detail) for r in rows)
            if serial != last:
                for r in rows:
                    print(json.dumps(vars(r), sort_keys=True), flush=True)
                last = serial
            time.sleep(args.interval)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        # Do not claim a graceful backend shutdown when the reader still has
        # a card. Force is an explicit, operator-controlled action only.


if __name__ == '__main__':
    raise SystemExit(main())
