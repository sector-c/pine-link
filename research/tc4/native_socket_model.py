"""Offline datagram handoff contract for a future TC4 native socket adapter.

No guest memory addresses, PINE writes, actual sockets or installation logic.
The caller owns native socket semantics; this model only demonstrates the
host's bounded, byte-exact handoff and failure/epoch behavior. No silent drop,
replay, generated keepalive, sequence rewrite, or synthetic connect flags.
"""
from collections import deque
from dataclasses import dataclass
import struct
from threading import Lock
from engines.system2x6_tc4 import DATAGRAM_BYTES, HEADER_BYTES, TYPE_MASK, decode_data


class ClosedPair(RuntimeError):
    pass


@dataclass(frozen=True)
class Endpoint:
    role: int
    generation: int


def validate_datagram(raw):
    data = bytes(raw)
    if len(data) != DATAGRAM_BYTES:
        raise ValueError('incorrect datagram size')
    used, kind, _, _, offset, length, _ = struct.unpack_from('<7I', data)
    category = kind & TYPE_MASK
    if category == 0:
        decode_data(data)
    elif not 1 <= category <= 8 or (used, offset, length) != (HEADER_BYTES, HEADER_BYTES, 0):
        raise ValueError('unrecognized native control datagram')
    return data


class NativeSocketPair:
    """One session, two FIFO directions; successful send owns a host copy.

    A None receive means no datagram available in this abstract model, NOT a
    TC4 RecvFrom result. The eventual adapter must implement guest waiting and
    timeout semantics separately. Full queue faults both roles rather than
    returning a misleading success or replaying an uncertain operation.
    """
    def __init__(self, generation, capacity=60):
        if type(generation) is not int or generation <= 0:
            raise ValueError('positive session generation required')
        if type(capacity) is not int or not 1 <= capacity <= 60:
            raise ValueError('bounded queue capacity required')
        self.endpoints = (Endpoint(0, generation), Endpoint(1, generation))
        self.capacity = capacity
        self._queues = (deque(), deque())
        self._closed = False
        self._lock = Lock()

    def _require(self, endpoint):
        if self._closed:
            raise ClosedPair('pair closed')
        if type(endpoint) is not Endpoint or type(endpoint.role) is not int or endpoint.role not in (0, 1) or endpoint is not self.endpoints[endpoint.role]:
            raise ClosedPair('invalid session endpoint')

    def _abort(self):
        self._closed = True
        for q in self._queues:
            q.clear()

    def send(self, endpoint, raw):
        with self._lock:
            self._require(endpoint)
            try:
                data = validate_datagram(raw)
                queue = self._queues[1-endpoint.role]
                if len(queue) >= self.capacity:
                    raise ClosedPair('bounded queue full')
                queue.append(data)
            except (ValueError, TypeError, ClosedPair):
                self._abort()
                raise
            return DATAGRAM_BYTES

    def receive(self, endpoint):
        with self._lock:
            self._require(endpoint)
            q = self._queues[endpoint.role]
            return q.popleft() if q else None

    def close(self, endpoint):
        with self._lock:
            self._require(endpoint)
            self._abort()
