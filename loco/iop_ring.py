# SPDX-License-Identifier: GPL-3.0-only
"""Offline design for a generation-tagged, bounded IOP<->host serial ring ABI.

This is a **simulation** and deliberately has no PiNE.SOL write integration.
A real guest allocation, safe installation point, compiler/linker and emulator
execution are outstanding. The shared data format is a candidate, not ABI v1.
"""
from dataclasses import dataclass
import struct

MAGIC = b'PIRD'
VERSION = 1
CAPACITY = 256
HEADER_SIZE = 64
TX_START = HEADER_SIZE
RX_START = TX_START + CAPACITY
SIZE = RX_START + CAPACITY
# Offsets of little-endian uint32 counters. Each field has one writer.
GEN = 8
TOKEN = 12
TX_HEAD = 16       # written only by IOP after TX bytes are published
TX_TAIL = 20       # written only by host after TX bytes are consumed
RX_HEAD = 24       # written only by host after RX bytes are published
RX_TAIL = 28       # written only by IOP after RX bytes are consumed
FAULTS = 32        # reserved: do not alter in prototype


class RingFault(RuntimeError):
    pass


def _get(mem, offset):
    return struct.unpack_from('<I', mem, offset)[0]


def _set(mem, offset, value):
    struct.pack_into('<I', mem, offset, value & 0xffffffff)


def _read(mem, at, head, tail, max_bytes):
    unread = (head - tail) & 0xffffffff
    if unread > CAPACITY:
        raise RingFault('ring counters invalid or queue overrun')
    n = min(unread, max_bytes)
    return bytes(mem[at + (tail + i) % CAPACITY] for i in range(n))


def _publish(mem, at, head, tail, data):
    used = (head - tail) & 0xffffffff
    if used > CAPACITY:
        raise RingFault('ring counters invalid or queue overrun')
    if len(data) > CAPACITY - used:
        raise RingFault('ring full; cannot silently discard serial bytes')
    for i, byte in enumerate(data):
        mem[at + (head + i) % CAPACITY] = byte
    # Publisher must only update head AFTER all payload bytes are visible.
    return (head + len(data)) & 0xffffffff


@dataclass(frozen=True)
class ObservedState:
    generation: int
    token: int
    queued_tx: int
    queued_rx: int


class IopRing:
    """Local byte-array model of guest/host protocol, not a live memory patcher."""
    def __init__(self, *, generation: int, token: int):
        if type(generation) is not int or not 1 <= generation <= 0xffffffff:
            raise ValueError('nonzero unique guest generation required')
        if type(token) is not int or not 1 <= token <= 0xffffffff:
            raise ValueError('nonzero session token required')
        self.mem = bytearray(SIZE)
        self.mem[0:4] = MAGIC
        _set(self.mem, 4, VERSION)
        _set(self.mem, GEN, generation)
        _set(self.mem, TOKEN, token)
        self.generation = generation
        self.token = token

    def _validate(self):
        m = self.mem
        if len(m) != SIZE or m[:4] != MAGIC or _get(m, 4) != VERSION:
            raise RingFault('invalid magic/version or region reclaimed')
        if (_get(m, GEN), _get(m, TOKEN)) != (self.generation, self.token):
            raise RingFault('stale guest generation or session token')
        tx = (_get(m, TX_HEAD) - _get(m, TX_TAIL)) & 0xffffffff
        rx = (_get(m, RX_HEAD) - _get(m, RX_TAIL)) & 0xffffffff
        if tx > CAPACITY or rx > CAPACITY:
            raise RingFault('invalid producer/consumer counters')
        return ObservedState(self.generation, self.token, tx, rx)

    def snapshot(self):
        self._validate()
        return bytes(self.mem)

    def simulated_guest_write_tx(self, payload: bytes):
        """Models a future guest IOP TX handler; NOT exposed to live PINE."""
        if type(payload) is not bytes:
            raise ValueError('payload must be bytes')
        self._validate()
        m = self.mem
        next_head = _publish(m, TX_START, _get(m, TX_HEAD), _get(m, TX_TAIL), payload)
        _set(m, TX_HEAD, next_head)

    def simulated_host_take_tx(self, maximum=CAPACITY) -> bytes:
        """Models a host TX consumer, publishing its independent tail last."""
        if type(maximum) is not int or not 0 <= maximum <= CAPACITY:
            raise ValueError('invalid TX limit')
        self._validate()
        m = self.mem
        tail = _get(m, TX_TAIL)
        data = _read(m, TX_START, _get(m, TX_HEAD), tail, maximum)
        _set(m, TX_TAIL, tail + len(data))
        return data

    def simulated_host_write_rx(self, payload: bytes):
        """Models validated response publication. No source supplies a real IOP RX hook yet."""
        if type(payload) is not bytes:
            raise ValueError('payload must be bytes')
        self._validate()
        m = self.mem
        next_head = _publish(m, RX_START, _get(m, RX_HEAD), _get(m, RX_TAIL), payload)
        _set(m, RX_HEAD, next_head)

    def simulated_guest_read_rx(self, maximum=255) -> bytes:
        """Models original 0x14 RPC's 8-bit count followed by <=255 bytes."""
        if type(maximum) is not int or not 0 <= maximum <= 255:
            raise ValueError('RPC reply count is exactly one byte')
        self._validate()
        m = self.mem
        tail = _get(m, RX_TAIL)
        data = _read(m, RX_START, _get(m, RX_HEAD), tail, maximum)
        _set(m, RX_TAIL, tail + len(data))
        return bytes((len(data),)) + data


__all__ = ['IopRing', 'RingFault', 'ObservedState', 'SIZE', 'CAPACITY']
