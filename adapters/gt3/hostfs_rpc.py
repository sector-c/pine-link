"""Original GT3 PFIM/PFIS/PFWE host model over bounded HostFS DATA.

Research-only: paired with a compiled freestanding IOP wire peer, NOT a live
SIF-compatible replacement PDI1394.IRX. No PINE writes or PCSX2 ownership.
"""
from collections import deque
from dataclasses import dataclass
from pathlib import Path
import struct
import time

from adapters.gt3.hostfs_bridge import HostBridge, TX_NAME, K_DATA, K_PONG, PAYLOAD_MAX
from engines.ee_rpc_relay import RpcBus, PFIM, PFIS, PFWE, STATUS, RESET, MESSAGE, REPLY, FRAME

MAGIC = b'G3RP'
VERSION = 1
REQUEST, RESPONSE, EVENT = 1, 2, 3
HEADER = struct.Struct('<4sBBHIIIHH')
MAX_BODY = PAYLOAD_MAX - HEADER.size
assert MAX_BODY == 1000 and REPLY == 992


class RpcWireRejected(ValueError):
    pass


@dataclass(frozen=True)
class RpcPacket:
    kind: int
    service: int
    request_id: int
    selector: int
    payload: bytes = b''

    def __post_init__(self):
        if (type(self.kind) is not int or self.kind not in (REQUEST, RESPONSE, EVENT)
                or any(type(v) is not int or not 0 <= v <= 0xffffffff for v in
                       (self.service, self.request_id, self.selector))
                or type(self.payload) is not bytes or len(self.payload) > MAX_BODY):
            raise RpcWireRejected('invalid GT3 original RPC packet fields')
        if self.kind == REQUEST:
            if self.service not in (PFIM, PFIS) or self.request_id == 0:
                raise RpcWireRejected('invalid request RPC service/id')
            selector_kind = self.selector >> 30
            if self.service == PFIM and len(self.payload) != (8 if selector_kind == 0 else 0):
                raise RpcWireRejected('unexpected PFIM control length')
            if self.service == PFIS and len(self.payload) != FRAME:
                raise RpcWireRejected('unexpected PFIS frame length')
        elif self.kind == RESPONSE:
            if self.service not in (PFIM, PFIS) or self.request_id == 0:
                raise RpcWireRejected('invalid RPC completion')
            if len(self.payload) != (0 if self.service == PFIM else REPLY):
                raise RpcWireRejected('unexpected completion size')
        elif (self.service != PFWE or self.selector not in (STATUS, RESET, MESSAGE)
              or len(self.payload) != {STATUS: 76, RESET: 0, MESSAGE: 12}[self.selector]):
            raise RpcWireRejected('invalid original PFWE callback')

    def encode(self):
        return HEADER.pack(MAGIC, VERSION, self.kind, 0, self.service,
                           self.request_id, self.selector, len(self.payload), 0) + self.payload

    @staticmethod
    def decode(data):
        if type(data) is not bytes or not HEADER.size <= len(data) <= PAYLOAD_MAX:
            raise RpcWireRejected('invalid HostFS DATA length')
        try:
            magic, version, kind, reserved, service, rid, selector, length, reserved2 = HEADER.unpack_from(data)
        except struct.error as exc:
            raise RpcWireRejected('short RPC packet') from exc
        if (magic != MAGIC or version != VERSION or reserved or reserved2
                or length != len(data) - HEADER.size):
            raise RpcWireRejected('malformed original RPC header')
        return RpcPacket(kind, service, rid, selector, data[HEADER.size:])


class HostFsRpcSession:
    """All-or-nothing 2..8 guest session with sequence-bound delivery receipts.

    The guest must drain each DATA record before accepting the next one.
    The host sends at most one RPC packet per peer before a PONG/DATA for the
    exact HostFS sequence. This is transport delivery, NOT proof SIF applied it.
    """
    def __init__(self, media_dirs, guids, *, timeout=3.0, clock=time.monotonic,
                 coalesce_observed_key=False, key_refresh_seconds=None):
        paths = tuple(Path(p).resolve(strict=True) for p in media_dirs)
        guids = tuple(guids)
        if not 2 <= len(paths) == len(guids) <= 8 or len(set(paths)) != len(paths):
            raise ValueError('2..8 distinct pre-staged GT3 instances required')
        self.clock, self.timeout = clock, timeout
        self.bridges = tuple(HostBridge(p, clock=clock, timeout=timeout) for p in paths)
        # Explicit research-only treatment of GT3 USA 1.10's verified
        # selector-zero control payload 4002000000000000. Even with 400+
        # real PFIM calls/sec, an unchanged session key should not flood the
        # other console's four-entry original EE message queue. Every PFIM
        # request is still actually completed over SIF/HostFS. Unrecognized
        # controls and all PFIS frames are forwarded without coalescing.
        if key_refresh_seconds is not None and coalesce_observed_key is not True:
            raise ValueError('key refresh requires opt-in observed-key coalescing')
        if type(coalesce_observed_key) is not bool:
            raise ValueError('key coalescing must be explicitly boolean')
        self.key_policy = None
        if coalesce_observed_key:
            from research.gt3.session_key_announcements import SessionKeyAnnouncements
            self.key_policy = SessionKeyAnnouncements(
                refresh_seconds=key_refresh_seconds,clock=clock)
        self.bus = RpcBus(guids, timeout=timeout, clock=clock,
                          control_policy=self.key_policy)
        self.bus_generation = self.bus.generation
        self.stale_callbacks_discarded = 0
        self.outbox = [deque() for _ in paths]
        self.urgent = [deque() for _ in paths]  # Synchronous PFIM/PFIS replies
        self.callback_inflight = [False for _ in paths]
        self.wait_ack = [None for _ in paths]
        self.known_guests = [None for _ in paths]
        self.closed = False
        self.fault = ''
        self.callback_id = 0
        self.last_host_ping = [self.clock() for _ in paths]

    def _enqueue(self, i, packet):
        # The EE is synchronously blocked in PFIM/PFIS until its RESPONSE
        # arrives. Putting that reply behind the other console's flood of
        # PFWE MESSAGE callbacks can deadlock both real GT3 menus. Preserve
        # FIFO within callbacks and within replies, but deliver replies
        # first. The single in-flight HostFS delivery remains serialized.
        if len(self.outbox[i]) + len(self.urgent[i]) >= 64:
            raise RpcWireRejected('original RPC HostFS callback queue overflow')
        (self.urgent[i] if packet.kind == RESPONSE else self.outbox[i]).append(packet)

    def _next_packet(self, i):
        queue = self.urgent[i] if self.urgent[i] else self.outbox[i]
        return queue.popleft()

    def _eligible_urgent(self, i):
        # Never make a synchronous PFIM/PFIS completion depend on another
        # peer's callback deliveries. Two original EE callers can be blocked
        # in PFIM simultaneously, and the old cross-peer gate could then
        # withhold BOTH responses forever. HostFS still serializes one
        # delivery per guest; duplicate-key coalescing is a separate
        # explicitly opt-in research policy.
        return bool(self.urgent[i])

    def tick(self):
        if self.closed:
            return False
        try:
            for i, bridge in enumerate(self.bridges):
                state = bridge.poll()
                if state != 'connected':
                    if self.known_guests[i] is not None:
                        raise RpcWireRejected('GT3 IOP transport lost or restarted during RPC session')
                    continue
                identity = (bridge.guest_id, bridge.host_id)
                if self.known_guests[i] is None:
                    self.known_guests[i] = identity
                elif self.known_guests[i] != identity:
                    raise RpcWireRejected('GT3 IOP epoch or host generation changed')
                for data in bridge.receive():
                    packet = RpcPacket.decode(data)
                    if packet.kind != REQUEST:
                        raise RpcWireRejected('unexpected IOP-origin RPC packet kind')
                    self.bus.submit(i, packet.request_id,
                                    packet.service, packet.selector, packet.payload)
                pending = self.wait_ack[i]
                if pending is not None:
                    seq, guest_id, host_id, started = pending
                    if self.clock() - started > self.timeout:
                        raise RpcWireRejected('GT3 original RPC payload delivery timeout')
                    latest = bridge.mailbox.read(TX_NAME)
                    if (latest is not None and latest.guest_id == guest_id
                            and latest.host_id == host_id
                            and latest.ack == seq and latest.kind in (K_PONG, K_DATA)):
                        self.wait_ack[i] = None
                        self.callback_inflight[i] = False
            self.bus.tick()
            if self.bus.generation != self.bus_generation:
                # A genuine PFIM RESET discards old queued callbacks inside
                # RpcBus, but a previous tick may have already moved them to
                # this host's undelivered per-peer queues. Do not deliver old
                # MESSAGE/STATUS records after the new generation's RESET.
                # Never retract an in-flight mailbox DATA (await its ACK),
                # and never discard synchronous PFIM/PFIS replies: their
                # original EE callers could still be waiting on them.
                self.stale_callbacks_discarded += sum(len(q) for q in self.outbox)
                for q in self.outbox:
                    q.clear()
                self.bus_generation = self.bus.generation
            for i, bridge in enumerate(self.bridges):
                for result in self.bus.completions(i):
                    service = PFIS if result.payload else PFIM
                    self._enqueue(i, RpcPacket(RESPONSE, service, result.request_id, 0, result.payload))
                for event in self.bus.callbacks(i):
                    self.callback_id += 1
                    self._enqueue(i, RpcPacket(EVENT, PFWE, self.callback_id,
                                               event.selector, event.payload))
                if bridge.state == 'connected' and self.wait_ack[i] is None and (
                        self._eligible_urgent(i) or self.outbox[i]):
                    next_packet = (self.urgent[i].popleft() if self._eligible_urgent(i)
                                   else self.outbox[i].popleft())
                    sent = bridge.send(next_packet.encode())
                    self.wait_ack[i] = (sent.seq, bridge.guest_id, bridge.host_id, self.clock())
                    self.callback_inflight[i] = next_packet.kind == EVENT
                elif (bridge.state == 'connected' and self.wait_ack[i] is None
                      and not self.outbox[i] and not self.urgent[i]
                      and self.clock() - self.last_host_ping[i] >= self.timeout / 3):
                    bridge.ping()
                    self.last_host_ping[i] = self.clock()
            return True
        except (ValueError, RuntimeError, OSError) as exc:
            self.fault = str(exc)
            self.close()
            return False

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.bus.close()
        for bridge in self.bridges:
            try:
                bridge.close()
            except (OSError, ValueError):
                pass
        for queue in (*self.outbox, *self.urgent):
            queue.clear()
