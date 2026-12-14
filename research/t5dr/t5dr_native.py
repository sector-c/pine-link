"""Tekken 5 Dark Resurrection (NM00026) native Live Monitor link.

The cabinet (TED1) and the Live Monitor (TEDL) both reach the network through
Sony's EE LIBNET. PiNE.LINK writes the shared LIBNET handoff shim
(research/libnet, mailbox-table contract) over the game's own
sceSifMCallRpc, so every libnet call is published to one of 16 mailbox slots
at 0x000C0000 and the game thread waits for this host's answer. The host
answers as the IOP's INET stack would, with a virtual interface on
192.168.23.0/24 (monitor .9, cabinets .1 and up), and joins each cabinet's TCP
connection to 192.168.23.9:10009 with the monitor's listening socket.

Both games run their own network code: the "own IP in 192.168.23." gates, the
monitor's accept and REJECTED for a second connection, the Live feed. The host
moves bytes and knows nothing about the feed format.

Findings this is built on: docs/games/tekken-5/t5dr-native-link.md.
"""
from collections import deque
from dataclasses import dataclass, field
import hashlib
from pathlib import Path
import struct
import time

HERE = Path(__file__).resolve().parent
MASK = 0xffffffff
A = 0x80000000       # every PINE access goes through kseg0, as for the other games
SERIAL = 'nm00026'

# Mailbox table (research/libnet/games/t5dr_*.h: LN_TABLE, LN_TABLE_SLOTS)
TABLE, SLOTS, SLOT_BYTES = 0x000C0000, 16, 64
TABLE_BYTES = SLOTS * SLOT_BYTES
M_SEQ, M_ACK, M_OP, M_SEND, M_REPLY, M_RESULT, M_FAULT, M_CTX, M_BUF = 0, 4, 8, 12, 16, 20, 24, 40, 44
SERVICE = 0x80001201
MAX_ENVELOPE = 0x840

PORT = 10009
MONITOR_IP = '192.168.23.9'
IFACE_ID = 1
CONNECT_WAIT = 0.4       # an active open fails if no passive open takes it in this time
EVENT_WAIT = 0.5         # interface event poll answers "no event" after this long
UNHANDLED_WAIT = 0.2

# Pinned shim images (python -m research.libnet.build t5dr_<build> <mode>;
# build.py --check and the tests show the shared source reproduces them).
IMAGES = {
    ('ted1', 'blocking'): '3f8d8a4a90d53f9c8e41e1f7ff61fdeee699a0e3294f5a4e9d1d72112ff04e32',
    ('ted1', 'poll'): 'c034b7c915f4103544193082c90360ef8dcfbbe3d482b3ee4b9a3d056b1428f5',
    ('tedl', 'blocking'): 'a0145046e4f9d33d9cc62e828f34a24db30cba1904e013d1043f864babfeeb1d',
    ('tedl', 'poll'): '9ca5393f65ae098978b0f699160607149c592d96df7769f06c901e78821143a6',
}
MODES = ('blocking', 'poll')
DEFAULT_MODE = 'blocking'


class AttachFailed(Exception):
    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code


@dataclass(frozen=True)
class Revision:
    name: str
    build: str           # 'ted1' or 'tedl'
    role: str            # 'cab' or 'monitor'
    routine: int         # libnet sceSifMCallRpc, replaced (624 bytes)
    span: tuple          # (start, end, sha256): libnet multi-RPC routine through sceSifMCallRpc
    caller_sha256: str   # the same span up to the routine: unchanged once hooked
    interface_ctx: int   # static interface context; bound (+0x10) just before the first call
    lag: tuple = ()      # monitor: (mode, newest received cab frame, played frame)
    game: str = 't5dr'


REVISIONS = (
    Revision('TED1 Ver.B1', 'ted1', 'cab', 0x32AC10,
             (0x328D80, 0x32AE80, '933e9e6c7fc01bd8b93c28ecb4b0faf5b893e92debb2d9934ac1c6577d3e73c2'),
             'ae1bc9ec70080eaae914efd95b125a0508e93661a78f6537bacfa1defc28e6db',
             0x035CFB00),
    Revision('TEDL Ver.B1', 'tedl', 'monitor', 0x3311B0,
             (0x32F320, 0x331420, 'c58c4f7bcecc2263c106c342d5d8b732562a0e3bf3f417213ecdffcf69eaef3e'),
             '5b7ddaddf207f5cef6d44c0271a9f664a7d88255042a653b6e42eada7ac9e31c',
             0x034FB9C0, (0x418000 + 0x1C62C, 0x418000 + 0x189D4, 0x418000 + 4)),
)
CAB_GATE, MON_GATE = 0x035CFC58, 0x034FBB18
LIVE_MODE = 10


def image(rev, mode):
    """The pinned shim for this build and completion mode."""
    if mode not in MODES:
        raise ValueError(f'completion mode must be one of {", ".join(MODES)}')
    path = HERE / f'handoff_{rev.build}_{mode}.hex'
    code = bytes.fromhex(path.read_text(encoding='ascii').strip())
    if hashlib.sha256(code).hexdigest() != IMAGES[rev.build, mode]:
        raise AttachFailed(2, f'{path.name} does not match its pinned hash')
    if not 0 < len(code) <= 624 or len(code) % 4:
        raise AttachFailed(2, f'{path.name} has a bad size')
    return code


def pack(*words):
    return struct.pack('<' + 'I' * len(words), *(w & MASK for w in words))


def u32(raw, off):
    return struct.unpack_from('<I', raw, off)[0]


def ip_bytes(ip):
    parts = [int(x) for x in ip.split('.')]
    if len(parts) != 4 or not all(0 <= x < 256 for x in parts):
        raise ValueError(ip)
    return bytes(parts)


def addr_token(ip):
    """16-byte sceInetAddress as op 6 and op 9 answer it: family 1, then the IPv4 address."""
    return pack(1) + ip_bytes(ip) + bytes(8)


def token_ip(raw):
    return '.'.join(str(b) for b in raw[4:8])


def _read(p, addr, n):
    return p.block(A + addr, n)


def _words(p, addrs):
    return p.words(tuple(A + a for a in addrs))


def _write(p, entries):
    p.write_words([(A + a, v) for a, v in entries])


def code_matches(p, rev):
    lo, hi, digest = rev.span
    return hashlib.sha256(_read(p, lo, hi - lo)).hexdigest() == digest


def hooked_mode(p, rev):
    """The completion mode of a shim already in place, or None."""
    for mode in MODES:
        code = image(rev, mode)
        if _read(p, rev.routine, len(code)) == code:
            return mode
    return None


def running_revision(p, table=None):
    """(revision, 'original' | 'hooked') of Tekken code in memory, or (None, None)."""
    for rev in REVISIONS if table is None else table:
        lo, hi, _ = rev.span
        if code_matches(p, rev):
            return rev, 'original'
        if (hashlib.sha256(_read(p, lo, rev.routine - lo)).hexdigest() == rev.caller_sha256
                and hooked_mode(p, rev) is not None):
            return rev, 'hooked'   # hooked by an earlier PiNE.LINK run
    return None, None


def libnet_started(p, rev):
    """True once the game has bound its libnet interface context (its first call follows)."""
    return _words(p, (rev.interface_ctx + 0x10,))[0] == SERVICE


def install_running(p, rev, mode=DEFAULT_MODE, check=None):
    """Write the shim over sceSifMCallRpc before the game's first libnet call."""
    code = image(rev, mode)
    if not code_matches(p, rev):
        raise AttachFailed(2, 'libnet code is not the expected original')
    if libnet_started(p, rev):
        raise AttachFailed(1, 'the game already started its network; restart it to connect')
    if any(_read(p, TABLE, TABLE_BYTES)):
        raise AttachFailed(3, 'mailbox table at 0x000C0000 is not empty')
    if check:
        check()
    words = [(rev.routine + i, u32(code, i)) for i in range(0, len(code), 4)]
    _write(p, words)
    if _read(p, rev.routine, len(code)) != code:
        raise AttachFailed(2, 'shim readback mismatch')
    if any(_read(p, TABLE, TABLE_BYTES)):
        raise AttachFailed(3, 'mailbox table changed during install')
    return mode


# --------------------------------------------------------------------------
# Network model: one virtual LAN, TCP byte streams between guests.

@dataclass(eq=False)
class Sock:
    guest: 'Guest'
    cid: int
    kind: int            # sceInetParam type: 1 active TCP, 2 passive TCP
    local_port: int
    remote_ip: str
    remote_port: int
    queued: bool = False
    opened: bool = False
    refused: bool = False
    closed: bool = False
    peer: 'Sock' = None
    rx: bytearray = field(default_factory=bytearray)
    eof: bool = False

    @property
    def active(self):
        return bool(self.remote_port)


class Lan:
    def __init__(self, log):
        self.log = log
        self.listening = deque()   # passive socks waiting for a peer
        self.connecting = deque()  # (active sock, deadline)
        self.stats = dict(connects=0, refused=0, bytes_c2m=0, bytes_m2c=0)

    def match(self, now):
        """Join waiting active opens to passive opens on the addressed guest and port."""
        for item in list(self.connecting):
            sock, deadline = item
            if sock.closed:
                self.connecting.remove(item)
                continue
            lst = next((p for p in self.listening if not p.closed and not p.guest.gone
                        and p.local_port == sock.remote_port
                        and sock.remote_ip in (p.guest.ip, '.'.join(reversed(p.guest.ip.split('.'))))), None)
            if lst is not None:
                self.listening.remove(lst)
                self.connecting.remove(item)
                sock.peer, lst.peer = lst, sock
                sock.opened = lst.opened = True
                self.stats['connects'] += 1
                self.log({'event': 'connect', 'from': sock.guest.name, 'to': lst.guest.name, 'port': sock.remote_port})
            elif now >= deadline:
                self.connecting.remove(item)
                sock.refused = True
                self.stats['refused'] += 1
                self.log({'event': 'connect_refused', 'from': sock.guest.name,
                          'to': f'{sock.remote_ip}:{sock.remote_port}'})

    def forget(self, guest):
        """A guest left (reset, closed): its peers see the stream end."""
        for s in guest.socks.values():
            s.closed = True
            if s.peer is not None:
                s.peer.eof = True
        self.listening = deque(s for s in self.listening if s.guest is not guest)
        self.connecting = deque(i for i in self.connecting if i[0].guest is not guest)


@dataclass
class Pending:
    slot: int
    seq: int
    ctx: int
    buf: int
    op: int
    rsize: int
    req: bytes
    since: float


class Guest:
    """One hooked game: services its mailbox table and plays its part on the LAN."""

    def __init__(self, client, rev, lan, ip, name, say=lambda row: None, clock=time.monotonic):
        self.p, self.rev, self.lan, self.ip, self.name = client, rev, lan, ip, name
        self.say, self.clock = say, clock
        self.socks = {}
        self.next_cid = 1
        self.pending = {}          # slot -> Pending
        self.events = deque((1, 3))
        self.calls = 0
        self.late = 0              # replies dropped because the call had already ended
        self.faults = 0
        self.gone = False

    # ---- mailbox service -------------------------------------------------
    def poll(self):
        raw = _read(self.p, TABLE, TABLE_BYTES)
        now = self.clock()
        live = set()
        for i in range(SLOTS):
            w = struct.unpack_from('<16I', raw, i * SLOT_BYTES)
            seq, ack, op, ssize, rsize, fault, ctx, buf = (w[M_SEQ // 4], w[M_ACK // 4], w[M_OP // 4], w[M_SEND // 4],
                                                           w[M_REPLY // 4], w[M_FAULT // 4], w[M_CTX // 4], w[M_BUF // 4])
            if fault:
                if i not in getattr(self, '_faulted', set()):
                    self._faulted = getattr(self, '_faulted', set()) | {i}
                    self.faults += 1
                    self.say({'event': 'slot_fault', 'guest': self.name, 'slot': i, 'seq': seq, 'op': op})
                continue
            if not ctx or seq == ack:
                continue
            live.add(i)
            old = self.pending.get(i)
            if old is not None and (old.seq, old.ctx, old.buf) == (seq, ctx, buf):
                continue
            if ssize > MAX_ENVELOPE or rsize > MAX_ENVELOPE or buf % 64:
                continue          # the shim never publishes this; ignore rather than trust it
            req = _read(self.p, buf, ssize) if ssize else b''
            self.calls += 1
            self.pending[i] = Pending(i, seq, ctx, buf, op, rsize, req, now)
        for i in list(self.pending):
            if i not in live:
                del self.pending[i]   # the call ended without us (fault or restart)
        for p in list(self.pending.values()):
            reply = self.answer(p, now)
            if reply is not None:
                self.complete(p, *reply)

    def complete(self, p, result, data=b''):
        base = TABLE + p.slot * SLOT_BYTES
        del self.pending[p.slot]
        # Late-reply rule: write only while the slot still holds this very call.
        seq, ack, fault, ctx, buf = _words(self.p, (base + M_SEQ, base + M_ACK, base + M_FAULT,
                                                  base + M_CTX, base + M_BUF))
        if (seq, ctx, buf) != (p.seq, p.ctx, p.buf) or ack == seq or fault:
            self.late += 1
            self.say({'event': 'late_reply_dropped', 'guest': self.name, 'slot': p.slot, 'op': p.op})
            return
        data = data[:p.rsize]
        body = data.ljust((len(data) + 3) & ~3, b'\0')
        words = [(p.buf + i, u32(body, i)) for i in range(0, len(body), 4)]
        words.append((base + M_RESULT, result & MASK))
        _write(self.p, words)
        _write(self.p, [(base + M_ACK, p.seq)])   # the ack last: the guest reads the reply after it

    # ---- the INET provider -----------------------------------------------
    def answer(self, p, now):
        """(rpc result, reply bytes), or None to keep the caller waiting."""
        op, r = p.op, p.req
        u = lambda off: u32(r, off) if off + 4 <= len(r) else 0
        if op in (30, 32, 0x32, 0x33):     # event queue reset, interface start, up, down
            return 0, pack(0)
        if op == 0x34:                     # netcnf interface setup (unanswered, the game stalls)
            return 0, pack(0) + bytes(60)
        if op == 8:                        # interface list
            return 0, pack(1, IFACE_ID)
        if op == 0x35:                     # interface status
            return 0, pack(0, 3)
        if op == 9:                        # interface info
            sel, n = u(4), u(8)
            if sel == 9:
                return 0, pack(0, sel, n) + addr_token(self.ip)[:n]
            return 0, pack(0, sel, n) + b'eth0\0'.ljust(n, b'\0')[:n]
        if op == 7:                        # address to string
            return 0, pack(0, 0, 0, 0, 0) + token_ip(r[4:20]).encode() + b'\0'
        if op == 6:                        # name to address: only dotted addresses resolve
            n = u(16)
            name = r[20:20 + n].split(b'\0')[0].decode('latin1')
            try:
                return 0, pack(0) + addr_token(name)
            except ValueError:
                return 0, pack(-1) + bytes(16)
        if op in (0x21, 0x22):             # interface ID lists: count, IDs
            return 0, pack(1, IFACE_ID)
        if op == 0x23:                     # interface event wait
            if self.events:
                return 0, pack(0, IFACE_ID, self.events.popleft())
            return (0, pack(0, IFACE_ID, 0)) if now - p.since > EVENT_WAIT else None
        if op == 1:                        # create
            kind, lport = u(4), u(8)
            s = Sock(self, self.next_cid, kind, lport, token_ip(r[12:28]), u(28))
            self.next_cid += 1
            self.socks[s.cid] = s
            return 0, pack(s.cid)
        if op == 2:                        # open
            s, timeout = self.socks.get(u(0)), u(4)
            if s is None or s.closed or s.refused:
                return 0, pack(-1)
            if s.opened:
                return 0, pack(0)
            if not s.queued:
                s.queued = True
                if s.active:
                    self.lan.connecting.append((s, now + CONNECT_WAIT))
                else:
                    self.lan.listening.append(s)
            # libinsck's listen backlog opens passive sockets with timeout 0 and
            # takes -500 (in progress) as success; accept() opens again with
            # timeout -1 and blocks until a peer arrives.
            if not s.active and timeout == 0:
                return 0, pack(-500)
            return None
        if op == 4:                        # recv: blocks until data or end of stream
            s, n = self.socks.get(u(0)), u(8)
            if s is None:
                return 0, pack(-1, 0)
            if s.rx:
                data = bytes(s.rx[:min(n, p.rsize - 8)])
                del s.rx[:len(data)]
                return 0, pack(len(data), 0) + data
            if s.eof or s.closed:
                return 0, pack(0, 0)
            return None
        if op == 5:                        # send
            s, n = self.socks.get(u(0)), u(8)
            if s is None or s.peer is None or s.peer.closed:
                return 0, pack(-1, 0)
            data = r[16:16 + n]
            s.peer.rx += data
            self.lan.stats['bytes_c2m' if self.rev.role == 'cab' else 'bytes_m2c'] += len(data)
            return 0, pack(len(data), 0)
        if op in (3, 15):                  # close, abort
            s = self.socks.pop(u(0), None)
            if s is not None:
                s.closed = True
                if s.peer is not None:
                    s.peer.eof = True
                if s in self.lan.listening:
                    self.lan.listening.remove(s)
            return 0, pack(0)
        if op == 19:                       # control
            cid, code, n = u(0), u(4), u(8)
            if code == 1:                  # socket info (accept reads the peer from it)
                s = self.socks.get(cid)
                info = bytearray(0x4c)
                if s is not None:
                    peer = s.peer
                    rip = peer.guest.ip if peer else s.remote_ip
                    rport = (peer.local_port if peer.local_port < 0x10000 else 0x8000 + peer.cid) if peer else s.remote_port
                    lport = s.local_port if s.local_port < 0x10000 else 0x8000 + s.cid
                    struct.pack_into('<IIII', info, 0, s.cid, 0, len(s.rx), 0)
                    info[0x14:0x18] = ip_bytes(self.ip)[::-1]
                    struct.pack_into('<I', info, 0x20, lport)
                    info[0x28:0x2c] = ip_bytes(rip)[::-1]
                    struct.pack_into('<II', info, 0x34, rport, 4 if s.opened else 0)
                return 0, pack(0 if s else -1, 1, n) + bytes(info[:n])
            return 0, pack(0, code, n) + r[12:12 + n]
        if now - p.since > UNHANDLED_WAIT:
            self.say({'event': 'unhandled_op', 'guest': self.name, 'op': op, 'request': r[:32].hex()})
            return 0, pack(-1)
        return None

    def leave(self):
        self.gone = True
        self.lan.forget(self)


class Router:
    """All hooked Tekken games on one LAN."""

    def __init__(self, say=lambda row: None, clock=time.monotonic):
        self.say, self.clock = say, clock
        self.lan = Lan(say)
        self.guests = {}           # index -> Guest

    def add(self, index, client, rev):
        ip = MONITOR_IP if rev.role == 'monitor' else f'192.168.23.{index + 1}'
        g = Guest(client, rev, self.lan, ip, f'{rev.role}{index + 1}', self.say, self.clock)
        self.guests[index] = g
        return g

    def remove(self, index):
        g = self.guests.pop(index, None)
        if g is not None:
            g.leave()

    def tick(self):
        for g in list(self.guests.values()):
            g.poll()
        self.lan.match(self.clock())

    def stats(self):
        return {**self.lan.stats, 'calls': {g.name: g.calls for g in self.guests.values()},
                'late_dropped': sum(g.late for g in self.guests.values()),
                'slot_faults': sum(g.faults for g in self.guests.values())}

    def lag(self):
        """Monitor playback: newest cab frame received, frame played, and the gap in frames."""
        for g in self.guests.values():
            if g.rev.lag:
                mode, received, played = _words(g.p, g.rev.lag)
                return {'monitor_mode': mode, 'received': received, 'played': played,
                        'gap_frames': received - played if mode == LIVE_MODE else None}
        return None
