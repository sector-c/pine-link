"""GT3 PFIM/PFIS/PFWE host-side model; no PCSX2 memory writes or guest hook.

The dispatcher accepts distinct endpoint indices and completes RPC requests
separately from callbacks. It is a deterministic bounded reference model,
not an emulation of SIF DMA or a hardware timing implementation.
"""
from collections import deque
from dataclasses import dataclass, field
import struct
import time

PFIM, PFIS, PFWE = 0x4D494650, 0x53494650, 0x45574650
MASK = 0x07FFFFFF
FRAME, NODES, DEPTH = 124, 8, 3
REPLY = FRAME * NODES
FUTURE, FAILURE = 0xAC1DCAFE, 0xDEADBEAF
STATUS, RESET, ERROR, MESSAGE = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD, 0xFFFFFFFC


def selector(mode, seq):
    if type(mode) is not int or not 0 <= mode < 8 or type(seq) is not int or not 0 <= seq <= MASK:
        raise ValueError('invalid selector fields')
    return 0x80000000 | (mode << 27) | seq


def decode(value):
    if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
        raise ValueError('selector must be a u32')
    return value >> 30, (value >> 27) & 7, value & MASK


@dataclass(frozen=True)
class Callback:
    selector: int
    payload: bytes


@dataclass(frozen=True)
class Completion:
    request_id: int
    payload: bytes
    submitted: bool = False
    cancelled: bool = False


@dataclass
class Pending:
    request_id: int
    selector: int
    payload: bytes
    deadline: float
    members: tuple
    next_member: int = 0
    reply: bytearray = field(default_factory=lambda: bytearray(REPLY))
    future: bool = False


@dataclass
class Peer:
    slots: tuple
    queues: dict
    members: set = field(default_factory=set)
    minimum: int = 0
    init_pending: bool = True
    pending: Pending | None = None
    callbacks: deque = field(default_factory=deque)
    completions: deque = field(default_factory=deque)
    outstanding: set = field(default_factory=set)


class RpcBus:
    """Single-threaded, nonblocking dispatcher; call tick() on a monotonic clock.

    PFIS waits for N-1 from every enabled local-index member; PFIM can run
    while PFIS waits. A request ID is scoped to one peer and stays outstanding
    until its completion is drained. A reset cancels outstanding frame calls.
    Timeout, overflow and callback limits are host safety policies, not retail
    hardware timing guarantees. No fabricated frame is used to fill a gap.
    """
    def __init__(self, guids, timeout=3.0, clock=time.monotonic, *, control_policy=None):
        guids = tuple(guids)
        if not 2 <= len(guids) <= NODES or any(type(g) is not bytes or len(g) != 8 or not any(g) for g in guids) or len(set(guids)) != len(guids):
            raise ValueError('2..8 distinct nonzero eight-byte GUIDs required')
        if not 0 < timeout <= 60:
            raise ValueError('invalid bounded RPC timeout')
        self.guids, self.timeout, self.clock = guids, timeout, clock
        if control_policy is not None and not callable(getattr(control_policy, 'forward', None)):
            raise ValueError('invalid optional control forwarding policy')
        self.control_policy = control_policy
        self.peers = []
        self.closed = False
        self.generation = 0
        for i in range(len(guids)):
            slots = (i,) + tuple(j for j in range(len(guids)) if j != i)
            self.peers.append(Peer(slots, {j: deque() for j in slots}))
        for i in range(len(guids)):
            self._event(i, STATUS, self.topology(i))

    def _peer(self, i):
        if type(i) is not int or not 0 <= i < len(self.peers):
            raise ValueError('invalid endpoint')
        return self.peers[i]

    def topology(self, i):
        slots = self._peer(i).slots
        return b''.join(self.guids[j] for j in slots).ljust(64, b'\0') + struct.pack('<III', len(slots), (1 << len(slots)) - 1, 0)

    def _event(self, i, kind, payload=b''):
        q = self._peer(i).callbacks
        if len(q) >= 256:
            self.close()
            raise RuntimeError('callback backlog; session closed')
        q.append(Callback(kind, payload))

    def callbacks(self, i):
        q = self._peer(i).callbacks
        out = tuple(q); q.clear(); return out

    def completions(self, i):
        p = self._peer(i)
        out = tuple(p.completions); p.completions.clear()
        p.outstanding.difference_update(c.request_id for c in out)
        return out

    def _complete(self, p, request_id, payload=b'', submitted=False, cancelled=False):
        p.completions.append(Completion(request_id, bytes(payload), submitted, cancelled))

    def _finish(self, p, marker=None, submitted=False, cancelled=False):
        r = p.pending
        if marker is not None:
            struct.pack_into('<I', r.reply, 0, marker)
        self._complete(p, r.request_id, r.reply, submitted, cancelled)
        p.pending = None

    def _reset(self, initiator):
        self.generation += 1
        for i, p in enumerate(self.peers):
            if p.pending is not None:
                self._finish(p, FAILURE, cancelled=True)
            for q in p.queues.values(): q.clear()
            p.members.clear(); p.minimum = 0; p.init_pending = True
            # Discard stale asynchronous callbacks across a virtual reset.
            p.callbacks.clear()
            if i != initiator: self._event(i, RESET)
            self._event(i, STATUS, self.topology(i))

    def close(self):
        self.closed = True
        for p in self.peers:
            if p.pending is not None: self._finish(p, FAILURE, cancelled=True)
            for q in p.queues.values(): q.clear()
            p.callbacks.clear()

    def retire(self):
        """Terminal host-only discard; unlike close, retain no completion replies.

        This is for lost ownership, when no further guest delivery is allowed.
        Already published work has an unknown outcome and is never replayed.
        """
        self.close()
        for p in self.peers:
            p.completions.clear()
            p.outstanding.clear()

    def submit(self, i, request_id, service, value, payload=b''):
        p = self._peer(i)
        if self.closed: raise RuntimeError('session closed')
        if type(request_id) is not int or not 0 <= request_id <= 0xFFFFFFFF or request_id in p.outstanding:
            raise ValueError('invalid or duplicate request ID')
        if len(p.outstanding) >= 256: raise RuntimeError('completion backlog')
        kind, mode, seq = decode(value)
        if type(payload) is not bytes: raise ValueError('payload must be bytes')
        if service == PFIM:
            if len(payload) != (8 if kind == 0 else 0): raise ValueError('invalid EE PFIM payload size')
            if kind == 3 and mode >= len(p.slots): raise ValueError('absent transaction member')
            if kind == 3 and p.pending is not None: raise RuntimeError('membership change during PFIS')
        elif service == PFIS:
            if len(payload) != FRAME: raise ValueError('invalid PFIS frame size')
            if p.pending is not None: raise RuntimeError('PFIS busy')
        else: raise ValueError('unknown RPC service')
        p.outstanding.add(request_id)
        if service == PFIM:
            if kind == 0:
                # The optional hypothesis was qualified only against selector
                # zero in the captured GT3 trace. Other control selectors must
                # remain transparent, even when their payload bytes match.
                # PFIM completion is independent of callback forwarding.
                forward = (value != 0 or self.control_policy is None or
                           self.control_policy.forward(self.generation, i, payload))
                if forward:
                    for j, dst in enumerate(self.peers):
                        # EE wrapper already inserts its own local control message.
                        if j != i: self._event(j, MESSAGE, struct.pack('<I', dst.slots.index(i)) + payload)
            elif kind == 1: self._reset(i)
            elif kind == 3:
                if p.init_pending:
                    p.members.clear(); p.minimum = 0; p.init_pending = False
                    for q in p.queues.values(): q.clear()
                p.members.add(p.slots[mode])
            self._complete(p, request_id)
        else:
            p.pending = Pending(request_id, value, payload, self.clock() + self.timeout,
                                tuple(j for j in p.slots if j in p.members))
            if kind != 2:
                p.minimum = seq; self._finish(p)
            elif mode == 0:
                p.init_pending = True
                if self._send(i, seq, payload): self._finish(p, submitted=True)
            elif mode == 3:
                p.minimum = seq
                if self._send(i, seq, payload): self._finish(p, submitted=True)
        self.tick()

    def _send(self, sender, seq, payload):
        # The original driver enqueues its local frame as well (0x0B94).
        destinations = [p for i, p in enumerate(self.peers)
                        if (i == sender or i in self.peers[sender].members) and seq >= p.minimum]
        if any(len(p.queues[sender]) >= DEPTH for p in destinations): return False
        for p in destinations: p.queues[sender].append((seq, payload))
        return True

    def tick(self):
        if self.closed: return
        # Revisit peers when another peer publishes frames during this pass.
        for _ in range(len(self.peers) + 1):
            progress = False
            for i, p in enumerate(self.peers):
                r = p.pending
                if r is None: continue
                if self.clock() >= r.deadline:
                    self._finish(p, FAILURE); progress = True; continue
                _, mode, seq = decode(r.selector)
                if mode not in (0, 3):
                    while r.next_member < len(r.members):
                        j = r.members[r.next_member]; q = p.queues[j]
                        if not q: break
                        n, frame = q.popleft(); progress = True
                        if n < seq - 1: continue
                        off = p.slots.index(j) * FRAME
                        r.reply[off:off + FRAME] = frame
                        if n > seq - 1:
                            q.append((n, frame)); r.future = True
                        r.next_member += 1
                    if r.next_member != len(r.members): continue
                    if r.future:
                        # 0x4F0 branches past the transmit path on marker replies.
                        self._finish(p, FUTURE); progress = True; continue
                if self._send(i, seq, r.payload):
                    self._finish(p, submitted=True); progress = True
            if not progress: break
