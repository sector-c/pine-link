"""Explicit disposable-local Cobra scheduler mailbox research driver.

Not registered as a production protocol. Requires exact experimental guest code,
not a stock game. A failed/ended session requires restarting both disposable VMs.
"""
import hashlib
import secrets
import struct
import time
from dataclasses import dataclass

from arcade_profiles import EX, JP, ee_address, identify
from engines.cobra_packet import encode, decode
from pine_go import W

MAGIC = 0x43424c31
MASK = 0xffffffff
ADAPTER = {
    'cobra.jp': (0x25d9f0, 'aa0baed9a1e0b3d8c86c13028b04b5c7ddaead0fb202a2b4bcef4f3b94aed168'),
    'cobra.ex': (0x25d870, '016bf29bdb97355e2e11823cc288ec239097b4f2516806f91a3acc91fc9412f4'),
}


@dataclass(frozen=True)
class Mailbox:
    magic: int
    tx_pub: int
    tx_ack: int
    tx_size: int
    rx_pub: int
    rx_ack: int
    rx_size: int
    cookie: int
    echo: int

    @classmethod
    def read(cls, client, ctrl):
        return cls(*struct.unpack('<9I', client.block(ee_address(ctrl, 36), 36)))

    def validate(self, cookie):
        if self.magic != MAGIC or self.cookie != cookie or self.echo not in (0, cookie):
            raise RuntimeError('mailbox session changed')
        if ((self.tx_pub - self.tx_ack) & MASK) > 1 or ((self.rx_pub - self.rx_ack) & MASK) > 1:
            raise RuntimeError('mailbox sequence out of range')

    @property
    def fresh(self):
        return self == Mailbox(MAGIC, 0, 0, 0, 0, 0, 0, 0, 0)


class Pair:
    def __init__(self, first, second, profile):
        if profile not in (EX, JP) or first is second or first.endpoint == second.endpoint:
            raise ValueError('two distinct local Cobra endpoints required')
        self.clients = (first, second)
        self.profile = profile
        self.ctrl = 0xc75200 + profile.data_delta
        self.tx = 0xc741c0 + profile.data_delta
        self.rx = 0xc749c0 + profile.data_delta
        self.cookie = secrets.randbelow(MASK) + 1
        self.started = False
        self.failed = False
        self.counts = [0, 0]

    def guard(self):
        offset, digest = ADAPTER[self.profile.id]
        for i, client in enumerate(self.clients):
            if identify(client) != self.profile or client.status() != 0:
                raise RuntimeError('unexpected revision or VM state')
            if client.read(ee_address(self.profile.selector)) != i:
                raise RuntimeError('expected ordered PCB1 and PCB2')
            code = client.block(ee_address(offset, 288), 288)
            if hashlib.sha256(code).hexdigest() != digest:
                raise RuntimeError('exact experimental adapter required')

    def read(self, i):
        return Mailbox.read(self.clients[i], self.ctrl)

    def begin(self):
        if self.started or self.failed:
            raise RuntimeError('restart both VMs before a new session')
        try:
            self.guard()
            for i, client in enumerate(self.clients):
                if not self.read(i).fresh:
                    raise RuntimeError('nonfresh mailbox; restart both VMs')
                if (client.read(ee_address(0x75b970 + self.profile.data_delta)) not in (2, 3)
                        or client.read(ee_address(0xc751c0 + self.profile.data_delta)) != self.tx_source):
                    raise RuntimeError('game source is not ready')
            # Complete all preflight reads before touching either endpoint.
            self.started = True
            for client in self.clients:
                client.call(W(ee_address(self.ctrl + 28), self.cookie))
        except BaseException:
            self.failed = True
            raise

    @property
    def tx_source(self):
        return 0x75b170 + self.profile.data_delta

    def step(self):
        if not self.started or self.failed:
            raise RuntimeError('session not active')
        try:
            rows = [self.read(i) for i in range(2)]
            for row in rows:
                row.validate(self.cookie)
            if any(row.echo != self.cookie for row in rows):
                return 0
            sent = 0
            for i in range(2):
                a, b = rows[i], rows[1-i]
                if a.tx_pub == a.tx_ack or b.rx_pub != b.rx_ack:
                    continue
                if not 7 <= a.tx_size <= 2045:
                    raise RuntimeError('invalid TX size')
                source, peer = self.clients[i], self.clients[1-i]
                padded_size = (a.tx_size + 3) & ~3
                raw = source.block(ee_address(self.tx, padded_size), padded_size)[:a.tx_size]
                current = self.read(i)
                current.validate(self.cookie)
                if (current.tx_pub, current.tx_ack, current.tx_size) != (a.tx_pub, a.tx_ack, a.tx_size):
                    raise RuntimeError('source changed while host owns staging')
                dest = self.read(1-i)
                dest.validate(self.cookie)
                if dest.rx_pub != b.rx_pub or dest.rx_ack != b.rx_ack or dest.echo != self.cookie:
                    raise RuntimeError('destination ownership changed')
                payload = decode(encode(raw, self.profile.packet_header), self.profile.packet_header)
                data = payload.ljust((len(payload) + 3) & ~3, b'\0')
                # Publish last; do not retry ambiguous IPC writes. Guest consumes
                # staging on its own scheduler, never direct host writes to game RX.
                cmd = b''.join(W(ee_address(self.rx + k), int.from_bytes(data[k:k+4], 'little'))
                               for k in range(0, len(data), 4))
                cmd += W(ee_address(self.ctrl + 24), len(payload))
                cmd += W(ee_address(self.ctrl + 16), (b.rx_pub + 1) & MASK)
                peer.call(cmd)
                source.call(W(ee_address(self.ctrl + 8), a.tx_pub))
                self.counts[i] += 1
                sent += 1
            return sent
        except BaseException:
            self.failed = True
            raise

    def run(self, seconds=35):
        """Bounded research trial; no retry/reconnect or live restoration."""
        if not 0 < seconds <= 300:
            raise ValueError('trial duration must be within 0-300 seconds')
        self.begin()
        start = progress = last_guard = time.monotonic()
        try:
            while time.monotonic() - start < seconds:
                now = time.monotonic()
                if now - last_guard >= 0.25:
                    self.guard()
                    last_guard = now
                if self.step():
                    progress = now
                elif now - progress > 5:
                    raise RuntimeError('mailbox stalled')
                time.sleep(0.001)
            return tuple(self.counts), tuple(self.read(i) for i in range(2))
        finally:
            # Cannot restore stock network code or reuse cookies in this design.
            self.failed = True
