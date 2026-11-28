"""Experimental native PINE single-frame backend, no X11 or key injection.

Requires the optional patched PCSX2X6 frame-control build on BOTH local VMs.
Does not change role initialization, packet relay, or automatic discovery.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import time

from arcade_profiles import EX, JP, ee_address
from engines.system2x6_frame_relay import FrameRelay
from pine_go import Pine

CAPABILITY, REQUEST, POLL = 0xe0, 0xe1, 0xe2
MAGIC = 0x31434650
QUEUED, RUNNING, COMPLETE, REJECTED, CANCELLED = range(1, 6)


class NativeFrameClock:
    def __init__(self, client, *, clock=time.monotonic, sleep=time.sleep):
        self.client = client
        self.clock = clock
        self.sleep = sleep
        self.ticket = 0
        self.ready = False
        self.failed = False

    def _word(self, command):
        raw = self.client.call(command)
        if len(raw) != 4:
            raise RuntimeError('unexpected frame-control reply size')
        return struct.unpack('<I', raw)[0]

    def preflight(self):
        if self.failed:
            raise RuntimeError('failed frame session; restore both VMs')
        try:
            if self._word(bytes([CAPABILITY])) != MAGIC:
                raise RuntimeError('incompatible native frame-control version')
            if self.client.status() != 1:
                raise RuntimeError('native frame-control requires a paused VM')
            self.ready = True
        except BaseException:
            self.failed = True
            raise

    def step(self, timeout=4.0):
        if not self.ready or self.failed or self.ticket == 0xffffffff:
            raise RuntimeError('native frame session not ready')
        try:
            if self.client.status() != 1:
                raise RuntimeError('VM not paused before native frame request')
            self.ticket += 1
            ticket = self.ticket
            if self._word(struct.pack('<BI', REQUEST, ticket)) != ticket:
                raise RuntimeError('native frame request identity mismatch')
            deadline = self.clock() + timeout
            while self.clock() < deadline:
                state = self._word(struct.pack('<BI', POLL, ticket))
                if state == COMPLETE:
                    if self.client.status() != 1:
                        raise RuntimeError('completed native frame did not leave VM paused')
                    return
                if state not in (QUEUED, RUNNING):
                    raise RuntimeError(f'native frame request rejected/cancelled: {state}')
                self.sleep(0.002)
            raise RuntimeError('native frame completion timeout')
        except BaseException:
            # No replay after uncertain completion; discard both VM states.
            self.failed = True
            raise


class NativeDriver:
    def __init__(self, relay, *, clock=time.monotonic, sleep=time.sleep):
        self.relay = relay
        self.clocks = tuple(NativeFrameClock(p, clock=clock, sleep=sleep) for p in relay.clients)
        self.ready = False
        self.failed = False

    def preflight(self):
        if self.failed:
            raise RuntimeError('failed native driver; restore both VMs')
        try:
            # Both capability checks precede any relay publication.
            for clock in self.clocks:
                clock.preflight()
            self.relay.inspect_pair()
            self.ready = True
        except BaseException:
            self.failed = True
            raise

    def counters(self):
        return tuple(p.read(ee_address(self.relay.ctx + 16)) & 65535 for p in self.relay.clients)

    def advance(self, pending):
        if not self.ready or self.failed:
            raise RuntimeError('native driver not ready')
        try:
            pending = tuple(pending)
            if not pending or tuple(sorted(set(pending))) != pending or any(type(i) is not int or i not in (0, 1) for i in pending):
                raise RuntimeError('invalid pending cabinet indices')
            before = self.counters()
            if any(p.status() != 1 for p in self.relay.clients):
                raise RuntimeError('native advance started unpaused')
            for i in pending:
                self.clocks[i].step()
                if any(p.status() != 1 for p in self.relay.clients):
                    raise RuntimeError('unexpected VM state after native frame')
                now = self.counters()
                if any(((a-b)&65535) > int(j in pending[:pending.index(i)+1]) for j,(a,b) in enumerate(zip(now,before))):
                    raise RuntimeError('unexpected packet-cycle advancement')
        except BaseException:
            self.failed = True
            raise


def run(relay, driver, trace, pairs):
    if type(pairs) is not int or not 1 <= pairs <= 10000:
        raise ValueError('pairs must be within 1-10000')
    driver.preflight()
    for i in range(pairs):
        raw = [relay.inspect(p, j)[1].hex() for j,p in enumerate(relay.clients)]
        row = relay.exchange_bounded(driver.advance)
        if any(hashlib.sha256(bytes.fromhex(s)).hexdigest() != b['source_sha256'] for s,b in zip(raw,row['before'])):
            raise RuntimeError('captured source differs from accepted exchange')
        row['source_payloads'] = raw
        trace.write(json.dumps(row) + '\n')
        trace.flush()
        if i == 0 or (i + 1) % 100 == 0:
            print('accepted pairs:', i+1, flush=True)
    return pairs


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', required=True, choices=('ex','jp'))
    parser.add_argument('--pcb1', required=True)
    parser.add_argument('--pcb2', required=True)
    parser.add_argument('--pairs', type=int, default=100)
    parser.add_argument('--trace', required=True, type=Path)
    parser.add_argument('--confirm-disposable', action='store_true', required=True)
    args = parser.parse_args(argv)
    if not 1 <= args.pairs <= 10000:
        parser.error('pairs must be within 1-10000')
    clients = (Pine(args.pcb1), Pine(args.pcb2))
    try:
        relay = FrameRelay(clients, profile=JP if args.revision == 'jp' else EX)
        driver = NativeDriver(relay)
        fd = os.open(args.trace, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as trace:
            count = run(relay, driver, trace, args.pairs)
        print(f'completed {count} native-frame research exchanges; leave both VMs paused')
        return 0
    except (OSError, EOFError, RuntimeError, ValueError) as exc:
        print(f'native-frame session stopped: {exc}; restore/restart both disposable VMs before retrying', file=sys.stderr)
        return 1
    finally:
        for p in clients:
            p.close()


if __name__ == '__main__':
    raise SystemExit(main())
