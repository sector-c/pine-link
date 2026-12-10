"""Host-side TC4 socket provider contract, not a live guest installer.

One isolated pair, one native-style socket per cabinet, separate TX/RX callers.
No native list addresses, guest pointers, PINE writes, or protocol synthesis.
A pending receive stays pending; expiry faults the research pair rather than
inventing an unverified sceInetRecvFrom no-data result.
"""
from collections import deque
from dataclasses import dataclass
from threading import RLock
import time

SIZE, PORT = 0x440, 8020
IPS = ('192.168.0.1', '192.168.0.2')
LANES = frozenset(('interface', 'tx', 'rx'))


class ProviderFault(RuntimeError):
    pass


@dataclass(frozen=True, eq=False)
class Cabinet:
    role: int
    generation: int


@dataclass(frozen=True, eq=False)
class Receive:
    cabinet: Cabinet
    handle: int
    number: int
    deadline: float


@dataclass(frozen=True)
class Completion:
    result: int
    flags: int = 0
    payload: bytes = b''


class SocketProvider:
    """Research provider; a guest adapter must implement the actual RPC ABI.

    The interface notification is an abstract provider event, not a flag write.
    No addresses are exposed to the host. A send completion acknowledges only
    local acceptance; sending before the peer opens is explicitly counted as
    an unreceived UDP datagram. Closing a handle cancels its pending receive;
    handles are never reused. A fatal transport fault invalidates the pair.
    """
    def __init__(self, generation, capacity=60, receive_budget=2.0, clock=time.monotonic):
        if type(generation) is not int or generation <= 0:
            raise ValueError('invalid generation')
        if type(capacity) is not int or not 1 <= capacity <= 60:
            raise ValueError('invalid queue capacity')
        if not 0 < receive_budget <= 10:
            raise ValueError('invalid host receive budget')
        self.cabinets = tuple(Cabinet(i, generation) for i in range(2))
        self._lock = RLock()
        self._clock = clock
        self._budget = receive_budget
        self._capacity = capacity
        self._bound = [set(), set()]
        self._configured = [False, False]
        self._resolved = [False, False]
        self._handles = [None, None]
        self._open = [False, False]
        self._queues = [deque(), deque()]
        self._pending = [None, None]
        self._serial = 0
        self._handle_serial = 0
        self.failure = None
        self.sent = [0, 0]
        self.received = [0, 0]
        self.dropped_before_open = [0, 0]

    def _require(self, cabinet):
        if self.failure is not None:
            raise ProviderFault(self.failure)
        if not isinstance(cabinet, Cabinet) or not any(cabinet is x for x in self.cabinets):
            raise ProviderFault('foreign cabinet generation')
        return cabinet.role

    def _abort(self, reason):
        if self.failure is None:
            self.failure = reason
        for queue in self._queues:
            queue.clear()
        self._pending[:] = [None, None]
        self._open[:] = [False, False]
        raise ProviderFault(self.failure)

    def abort(self, reason):
        with self._lock:
            self._abort(reason)

    def bind(self, cabinet, lane):
        with self._lock:
            i = self._require(cabinet)
            if lane not in LANES:
                self._abort('unknown LIBNET lane')
            self._bound[i].add(lane)
            return Completion(0)

    def configure(self, cabinet, own, mask, peer):
        with self._lock:
            i = self._require(cabinet)
            if 'interface' not in self._bound[i] or self._handles[i] is not None:
                self._abort('interface configuration out of order')
            if (own, mask, peer) != (IPS[i], '255.255.255.0', IPS[1-i]):
                self._abort('unexpected virtual interface configuration')
            self._configured[i] = True
            self._resolved[i] = False
            return Completion(0)

    def interface_ready(self, cabinet):
        with self._lock:
            i = self._require(cabinet)
            return self._configured[i] and self._bound[i] == LANES

    def resolve(self, cabinet, name):
        with self._lock:
            i = self._require(cabinet)
            if not self.interface_ready(cabinet) or name != IPS[1-i]:
                self._abort('unexpected address resolution')
            self._resolved[i] = True
            # Abstract address result only; native 16-byte address encoding
            # must be independently verified before writing a guest response.
            return Completion(0, payload=bytes(map(int, name.split('.'))))

    def create(self, cabinet, socket_type, local_port, remote_port):
        with self._lock:
            i = self._require(cabinet)
            if not self._resolved[i] or self._handles[i] is not None:
                self._abort('socket create out of order')
            if (socket_type, local_port, remote_port) != (0, PORT, 0):
                self._abort('unexpected socket parameters')
            self._handle_serial += 1
            self._handles[i] = self._handle_serial
            return Completion(self._handles[i])

    def _handle(self, cabinet, handle, opened=True):
        i = self._require(cabinet)
        if type(handle) is not int or handle != self._handles[i] or self._open[i] != opened:
            self._abort('invalid socket handle or phase')
        return i

    def open(self, cabinet, handle):
        with self._lock:
            i = self._handle(cabinet, handle, False)
            self._open[i] = True
            return Completion(0)

    def send(self, cabinet, handle, peer, port, raw):
        with self._lock:
            i = self._handle(cabinet, handle)
            if (peer, port) != (IPS[1-i], PORT) or not isinstance(raw, (bytes, bytearray, memoryview)):
                self._abort('invalid send destination or payload')
            data = bytes(raw)
            if len(data) != SIZE:
                self._abort('invalid datagram length')
            # Do NOT validate native protocol headers or MD5 here: the original
            # game owns those checks. The socket provider transports opaque bytes.
            queue = self._queues[1-i]
            if not self._open[1-i]:
                self.dropped_before_open[i] += 1
            else:
                if len(queue) >= self._capacity:
                    self._abort('datagram queue exhausted')
                queue.append(data)
            self.sent[i] += 1
            return Completion(SIZE)

    def begin_receive(self, cabinet, handle, size):
        with self._lock:
            i = self._handle(cabinet, handle)
            if size != SIZE or self._pending[i] is not None:
                self._abort('invalid or overlapping receive request')
            self._serial += 1
            ticket = Receive(cabinet, handle, self._serial, self._clock() + self._budget)
            self._pending[i] = ticket
            return ticket

    def poll_receive(self, cabinet, ticket):
        with self._lock:
            i = self._require(cabinet)
            if not isinstance(ticket, Receive) or self._pending[i] is not ticket:
                raise ProviderFault('stale or foreign receive ticket')
            self._handle(cabinet, ticket.handle)
            if self._clock() >= ticket.deadline:
                self._abort('host receive budget expired; native timeout ABI unqualified')
            queue = self._queues[i]
            if not queue:
                return None  # no guest completion, not a native result code
            self._pending[i] = None
            self.received[i] += 1
            return Completion(SIZE, 0, queue.popleft())

    def take(self, cabinet):
        """Next (socket handle, datagram) for a guest receive ring, or None.

        Tag the data under the provider lock so a reopened socket cannot
        consume data taken for its predecessor. Never bypass a pending receive."""
        with self._lock:
            i = self._require(cabinet)
            if self._pending[i] is not None or not self._open[i] or not self._queues[i]:
                return None
            self.received[i] += 1
            return self._handles[i],self._queues[i].popleft()

    def expire_receive(self, cabinet, ticket):
        """Answer a pending receive with the native timeout if nothing is queued.

        Returns True when the ticket was retired (the caller replies -500)."""
        with self._lock:
            i = self._require(cabinet)
            if not isinstance(ticket, Receive) or self._pending[i] is not ticket:
                raise ProviderFault('stale or foreign receive ticket')
            if self._queues[i]:
                return False
            self._pending[i] = None
            return True

    def close(self, cabinet, handle):
        with self._lock:
            i = self._require(cabinet)
            if type(handle) is not int or handle != self._handles[i]:
                self._abort('close on invalid handle')
            self._open[i] = False
            self._handles[i] = None
            self._pending[i] = None
            self._queues[i].clear()
            # Prevent an old-session packet from reaching a new socket.
            self._queues[1-i].clear()
            self._pending[1-i] = None
            self._resolved[i] = False
            return Completion(0)
