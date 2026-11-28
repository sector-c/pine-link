"""Opt-in Linux/X11 Cobra paused-frame research session for disposable local VMs.

Requires already-paused, independently prepared, fingerprinted cabinets and an
operator-configured F10 frame-advance hotkey. No automatic role initialization,
VM startup, reconnection, restoration, or production protocol registration.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time

# Permit invocation from the repository root: python -m research.cobra_frame_session
from arcade_profiles import EX, JP, ee_address
from engines.system2x6_frame_relay import FrameRelay
from pine_go import Pine


def display_id(value):
    match = re.fullmatch(r':(0|[1-9][0-9]{0,4})(?:\.0)?', value)
    if not match:
        raise argparse.ArgumentTypeError('dedicated local X11 display (:N) required')
    return int(match[1])


class PendingDriver:
    """Observed, bounded pending-only stepping; not exact guest-frame lockstep."""
    def __init__(self, relay, request, *, clock=time.monotonic, sleep=time.sleep):
        self.relay, self.request = relay, request
        self.clock, self.sleep = clock, sleep

    def counters(self):
        return tuple(p.read(ee_address(self.relay.ctx + 16)) & 65535 for p in self.relay.clients)

    def advance(self, pending):
        pending = tuple(pending)
        if not pending or tuple(sorted(set(pending))) != pending or any(type(i) is not int or i not in (0, 1) for i in pending):
            raise RuntimeError('invalid pending cabinet indices')
        clients = self.relay.clients
        before = self.counters()
        if any(p.status() != 1 for p in clients):
            raise RuntimeError('step started unpaused')
        for i in pending:
            p = clients[i]
            self.request(i)
            deadline = self.clock() + 4
            seen, stable = False, None
            while self.clock() < deadline:
                status = p.status()
                delta = ((p.read(ee_address(self.relay.ctx + 16)) & 65535) - before[i]) & 65535
                if status not in (0, 1) or delta > 1:
                    raise RuntimeError('unexpected VM state or multiple packet cycles')
                seen = seen or status == 0 or delta == 1
                if status == 1:
                    if stable is None:
                        stable = self.clock()
                    # Same bounded observation policy as the private reference
                    # harness. No new publication while a cabinet remains pending.
                    if self.clock() - stable >= (0.055 if seen else 0.16):
                        break
                else:
                    stable = None
                self.sleep(0.002)
            else:
                raise RuntimeError('frame request did not return to stable pause')
        if any(p.status() != 1 for p in clients):
            raise RuntimeError('step ended unpaused')
        after = self.counters()
        if any(((after[i] - before[i]) & 65535) > int(i in pending) for i in range(2)):
            raise RuntimeError('unexpected cabinet advance')


class X11Keys:
    def __init__(self, displays, windows):
        from Xlib import display, X, XK
        from Xlib.ext import xtest
        self.X, self.XK, self.xtest = X, XK, xtest
        self.connections = []
        self.windows = tuple(windows)
        try:
            for n in displays:
                self.connections.append(display.Display(f':{n}'))
            for i in range(2):
                self.guard(i)
        except BaseException:
            self.close()
            raise

    def guard(self, i):
        d = self.connections[i]
        focus = d.get_input_focus().focus
        if getattr(focus, 'id', None) != self.windows[i]:
            raise RuntimeError(f'PCB{i+1}: expected dedicated game window to have keyboard focus')

    def request(self, i):
        self.guard(i)
        d = self.connections[i]
        code = d.keysym_to_keycode(self.XK.string_to_keysym('F10'))
        if not code:
            raise RuntimeError('F10 not mapped')
        self.xtest.fake_input(d, self.X.KeyPress, code)
        d.sync()
        try:
            time.sleep(0.018)
        finally:
            self.xtest.fake_input(d, self.X.KeyRelease, code)
            d.sync()
        self.guard(i)

    def close(self):
        for d in self.connections:
            d.close()
        self.connections.clear()


def run(relay, driver, trace, pairs):
    if type(pairs) is not int or not 1 <= pairs <= 10000:
        raise ValueError('pairs must be within 1-10000')
    relay.inspect_pair()  # Entire strict preflight before first publication.
    for i in range(pairs):
        raw = [relay.inspect(p, j)[1].hex() for j,p in enumerate(relay.clients)]
        row = relay.exchange_bounded(driver.advance)
        if any(hashlib.sha256(bytes.fromhex(source)).hexdigest() != before['source_sha256']
               for source, before in zip(raw, row['before'])):
            raise RuntimeError('captured source differs from accepted exchange')
        row['source_payloads'] = raw
        trace.write(json.dumps(row) + '\n')
        trace.flush()
        if i == 0 or (i + 1) % 100 == 0:
            print('accepted pairs:', i+1, flush=True)
    return pairs


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', required=True, choices=('ex', 'jp'))
    parser.add_argument('--pcb1', required=True, help='local PINE Unix socket or localhost TCP port')
    parser.add_argument('--pcb2', required=True, help='local PINE Unix socket or localhost TCP port')
    parser.add_argument('--display1', required=True, type=display_id)
    parser.add_argument('--display2', required=True, type=display_id)
    parser.add_argument('--window1', required=True, type=lambda s:int(s,0))
    parser.add_argument('--window2', required=True, type=lambda s:int(s,0))
    parser.add_argument('--pairs', type=int, default=100)
    parser.add_argument('--trace', type=Path, required=True, help='new private trace path; never publish raw payloads')
    parser.add_argument('--confirm-disposable', action='store_true', required=True)
    args = parser.parse_args(argv)
    if args.display1 == args.display2 or not 1 <= args.pairs <= 10000 or min(args.window1,args.window2) <= 0:
        parser.error('distinct dedicated displays, valid windows and 1-10000 pairs required')
    clients = (Pine(args.pcb1), Pine(args.pcb2))
    keys = None
    try:
        relay = FrameRelay(clients, profile=JP if args.revision == 'jp' else EX)
        relay.inspect_pair()
        keys = X11Keys((args.display1,args.display2), (args.window1,args.window2))
        # Exclusive creation, private permissions even if the caller has a loose umask.
        fd = os.open(args.trace, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as trace:
            count = run(relay, PendingDriver(relay, keys.request), trace, args.pairs)
        print(f'completed {count} research exchanges; leave both VMs paused')
        return 0
    except (OSError, EOFError, RuntimeError, ValueError, ImportError) as exc:
        print(f'research session stopped: {exc}; restore/restart both disposable VMs before retrying', file=sys.stderr)
        return 1
    finally:
        if keys is not None:
            keys.close()
        for p in clients:
            p.close()


if __name__ == '__main__':
    raise SystemExit(main())
