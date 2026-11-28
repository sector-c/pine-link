"""Resident GT3 USA v1.10 PFIM host for managed disposable PCSX2 guests.

Two native-game PFIM redirects only. PFIS/PFWE networking and multiplayer
are NOT implemented. The game owns the PFIM slot state. The host writes only
result (+20) and reply ID (+24), in that order, and never clears a poisoned
slot. No reconnect or retransmission follows a failed/uncertain PINE write.

An installed guest may call PFIM at any time: the host must stay attached
until the SUPERVISOR terminates all disposable VM processes. Never hot-detach.
"""
from dataclasses import dataclass
from enum import Enum
import time

from research.gt3.sif_passthrough import SITES

IDENTITY = ('pbpx-95503', '8aa991b0', '1.10')
MAX_ID = 0x7fffffff


class ResidentFault(RuntimeError):
    """Terminal error: supervising launcher must dispose of every guest."""


class State(str, Enum):
    ATTACHED = 'attached'
    RUNNING = 'running'
    FAULTED = 'faulted'
    CLOSED = 'closed'


@dataclass
class Peer:
    pine: object
    mailbox: int
    last_id: int = 0
    delivered: int = 0
    completed: int = 0
    last_header: tuple | None = None


class ResidentPfimHost:
    """Single-writer PFIM acknowledgement service, with cross-peer preflight.

    The expected 11 hook words must be derived from an independently audited
    native-owned ELF, never guessed. attach() requires every VM PAUSED and
    every mailbox empty, before any guest is resumed. poll() runs until ALL
    VMs terminate; a timed host exit while hooks remain installed is unsafe.
    Same guest virtual addresses in different emulator processes are valid.
    """
    def __init__(self, peers, *, clock=time.monotonic,
                 maximum_peers=8, verified_hooks=None):
        items = tuple(peers)
        if not 2 <= len(items) <= maximum_peers:
            raise ValueError('2..8 distinct GT3 peers required')
        if len({id(p) for p, _ in items}) != len(items):
            raise ValueError('duplicate PINE peer')
        if any(type(m) is not int or m % 64 or not 0x4b2c40 <= m < 0x1eff000
               for _, m in items):
            raise ValueError('aligned native heap mailboxes required')
        self.peers = tuple(Peer(p, m) for p, m in items)
        self.clock = clock
        if verified_hooks is None or len(verified_hooks) != len(items):
            raise ValueError('each peer requires a verified hook plan')
        self.hooks = tuple(tuple(h) for h in verified_hooks)
        for hooks in self.hooks:
            if len(hooks) != 11 or {a for a, _ in hooks} != {s[0] for s in SITES}:
                raise ValueError('exact researched 11-site GT3 driver scope required')
            if any(type(a) is not int or type(v) is not int or a % 4
                   or (v & 0xfc000000) != 0x0c000000 for a, v in hooks):
                raise ValueError('invalid GT3 hook words')
        self.state = State.ATTACHED
        self.events = []
        self.ticks = 0

    def _fail(self, message):
        self.state = State.FAULTED
        raise ResidentFault(message)

    def _verified(self, p, i, *, paused=False):
        ident, vm = p.info()
        if ident != IDENTITY or vm not in ((1,) if paused else (0, 1)):
            self._fail(f'peer {i}: identity or VM state changed')
        hooks = self.hooks[i]
        if p.words(tuple(a for a, _ in hooks)) != tuple(v for _, v in hooks):
            self._fail(f'peer {i}: original-game RPC hooks altered')

    @staticmethod
    def _fields(head):
        if len(head) != 8:
            raise ResidentFault('malformed PFIM header')
        state, rid, selector, size, receive, result, reply, pointer = head
        if state not in (0, 1) or not 0 <= rid <= MAX_ID:
            raise ResidentFault('poisoned or malformed PFIM state')
        if state == 1:
            if rid == 0 or reply not in (0, rid) or receive or pointer:
                raise ResidentFault('invalid PFIM identity or receive buffer')
            if (selector, size) not in ((0, 8), (0x40000000, 0)):
                raise ResidentFault('unqualified original-game PFIM selector/length')
        return state, rid, selector, size, result, reply

    def attach(self):
        if self.state != State.ATTACHED:
            raise ResidentFault('single-use host attachment')
        try:
            for i, peer in enumerate(self.peers):
                self._verified(peer.pine, i, paused=True)
                addresses = tuple(peer.mailbox + 4*j for j in range(8))
                a, b = peer.pine.words(addresses), peer.pine.words(addresses)
                if a != b or a[0] != 0:
                    self._fail(f'peer {i}: PFIM not idle at paused attach')
                peer.last_header = a
        except BaseException:
            self.state = State.FAULTED
            raise
        self.state = State.RUNNING

    def poll(self):
        if self.state != State.RUNNING:
            raise ResidentFault('host detached or permanently faulted')
        pending = []
        try:
            # Do not write peer A until peer B's request and hooks pass.
            for i, peer in enumerate(self.peers):
                p = peer.pine
                self._verified(p, i)
                addrs = tuple(peer.mailbox + 4*j for j in range(8))
                h = p.words(addrs)
                state, rid, selector, size, result, reply = self._fields(h)
                if state == 0:
                    # rpc_call publishes request ID/header/payload first and
                    # state=1 last. Exactly last_id+1 while state is zero is
                    # therefore a normal pre-publication window, not loss.
                    if rid > peer.last_id + 1:
                        self._fail(f'peer {i}: PFIM request ID skipped while idle')
                    peer.last_header = h
                    continue
                if rid < peer.last_id:
                    self._fail(f'peer {i}: stale PFIM or changed allocation generation')
                if reply == rid:
                    if result != 0 or rid > peer.last_id:
                        self._fail(f'peer {i}: unknown completion publisher')
                    peer.completed += int(peer.last_header is None or peer.last_header[6] != rid)
                    peer.last_header = h
                    continue
                if rid <= peer.last_id or (peer.last_id and rid != peer.last_id + 1):
                    self._fail(f'peer {i}: duplicate/nonconsecutive PFIM ID')
                payload = p.words((peer.mailbox + 32, peer.mailbox + 36)) if size == 8 else ()
                # Only this stock US 1.10 payload has actually been
                # qualified by the real-game experiments. Unsupported
                # topology/control variants require a new trace first.
                if size == 8 and payload != (0x00000240, 0):
                    self._fail(f'peer {i}: unqualified real PFIM control payload')
                if p.words(addrs) != h:
                    self._fail(f'peer {i}: torn PFIM header')
                pending.append((i, h, payload, addrs))
            for i, h, payload, addrs in pending:
                peer = self.peers[i]
                p = peer.pine
                # Readback narrows, but cannot eliminate, a PINE no-CAS race.
                if p.words(addrs) != h:
                    self._fail(f'peer {i}: request changed before publication')
                rid = h[1]
                p.write_words(((peer.mailbox + 20, 0),))
                if p.words((peer.mailbox, peer.mailbox + 4,
                            peer.mailbox + 24)) != (1, rid, 0):
                    self._fail(f'peer {i}: guest changed before reply ID')
                p.write_words(((peer.mailbox + 24, rid),))
                if p.words((peer.mailbox + 24,))[0] != rid:
                    self._fail(f'peer {i}: unconfirmed PFIM reply ID')
                peer.last_id = rid
                peer.delivered += 1
                peer.last_header = h
                self.events.append({'peer':i,'request_id':rid,
                                    'selector':f'0x{h[2]:08x}',
                                    'payload_words':list(payload)})
            self.ticks += 1
        except BaseException:
            self.state = State.FAULTED
            raise
        return len(pending)

    def status(self):
        return {'state':self.state.value, 'polls':self.ticks,
                'peer_results':[{'delivered':p.delivered,
                                 'completed':p.completed,'last_id':p.last_id}
                                for p in self.peers],
                'events':list(self.events), 'multiplayer_confirmed':False,
                'native_free_authorized':False}

    def close_after_guest_disposal(self, *, all_guest_processes_exited=False):
        if all_guest_processes_exited is not True:
            raise ResidentFault('closing host while guests may execute is forbidden')
        if self.state == State.CLOSED:
            raise RuntimeError('host already closed')
        self.state = State.CLOSED
