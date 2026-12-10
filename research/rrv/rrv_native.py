"""Native i.LINK link for Ridge Racer V Arcade Battle (NM00001), non-blocking.

RRV talks i.LINK through Sony's EE socket library (libilsock): one
sceSifCallRpc per socket call, each to its own iLINK_Server RPC ID. On stock
PCSX2x6 the IOP never completes a receive, so the link never comes up.

Instead of relaying game memory (engines/system246_ilsock_relay.py), this
stages a copy of START in which those calls go to ilsock_shim.S, loaded into
the free gap at 0x000C0000 by an extra ELF segment. The shim answers every
socket call inside the game. The host here only moves datagrams between the
cabinets' send and receive rings over PINE and sets the node word. Nothing
in the game waits for the host, so the frame rate does not depend on it.

Nothing in this module is RRV-specific except the revision table: the call
sites are found by scanning for the library's RPC IDs.
"""
from dataclasses import dataclass
import hashlib
import struct
from pathlib import Path

HERE = Path(__file__).parent
A = 0x80000000

REGION = 0x000C0000
REGION_BYTES = 0x5800
REGION_MARGIN = 0x1000
CODE = 0x200
TX = 0x1000
RX = 0x3400
SLOTS = 16
SLOT = 0x220
MAXDATA = 0x1EC
MAGIC = 0x49565252  # 'RRVI'
VERSION = 1
H_SEND_HEAD, H_SEND_TAIL, H_RECV_HEAD, H_RECV_TAIL = 0x08, 0x0C, 0x10, 0x14
H_SEMA, H_FAULT, H_NODE, H_ADDR = 0x18, 0x1C, 0x20, 0x24
H_SENDS, H_DROPS, H_RECVS, H_WAITS, H_CALLS, H_HANDLER, H_WAKE = 0x30, 0x34, 0x38, 0x3C, 0x40, 0x44, 0x48
WAKE_ALARM, WAKE_CALLS = 0, 1  # how a waiting receiver is woken (see ilsock_shim.S)
SOCKETS, SOCKET_BYTES, NSOCKETS = 0x60, 0x20, 8
TABLE = 0x160
SEMA = 0x1E0

# Operations understood by ilsock_shim.S (SENDN: Time Crisis 3's batched send).
OK0, SOCKET, CLOSE, BIND, CONNECT, SEND, SENDTO, RECV, RECVFROM, ADDR, NODE, SENDN = range(12)
# The 2000-era library (RRV): RPC ID -> operation. Later games (TC2/TC3) use
# 0x7655xxxx IDs with the same layout plus no-wait send 0x76550730.
RPC_2000 = {0x80000B84: OK0, 0x80000B85: OK0, 0x80000B88: SOCKET, 0x80000B89: CLOSE,
            0x80000B8A: BIND, 0x80000B8B: CONNECT, 0x80000B8C: SEND, 0x80000B8D: SENDTO,
            0x80000B8E: RECV, 0x80000B8F: RECVFROM, 0x80000BC0: ADDR, 0x80000BC1: NODE}
# Local address every cabinet reports (the host labels senders itself, so it
# need not differ): the value stock PCSX2x6 FireWire reports, low half cleared.
DEFAULT_ADDR = (0x08004607, 0xFFFF0000)
BROADCAST = b'\xff' * 8

ORIGINAL_ELF_DELTA = 0x1FF000  # START: VA = file offset + 0x1FF000


@dataclass(frozen=True)
class Revision:
    name: str
    sha256: str
    call_rpc: int
    sites: tuple  # (address, RPC ID) of every sceSifCallRpc into the library
    transport: int = 0   # the game's link block (state at +0x10)
    code: tuple = ()     # (start, end, sha256) of the original library + Init_ilink code
    game: str = 'rrv'    # which game's table this revision belongs to
    ids: tuple = ()      # (RPC ID, shim operation) pairs; empty = RPC_2000
    started: tuple = ()  # words that are all zero until the link starts; empty = RRV's
    state: int = 0       # link state word for samples; 0 = transport + 0x10
    wake: int = 0        # WAKE_ALARM (RRV) or WAKE_CALLS (no BIOS alarms)
    latest: int = 0      # 0: queue every datagram (RRV, TC); n: keep only the newest n
                         # queued for a console, and at most n in its receive ring

    @property
    def rpc(self):
        return dict(self.ids) if self.ids else RPC_2000

    @property
    def started_words(self):
        return self.started or (self.transport + INIT_MARK, self.transport + THREAD_ENTRY)

    @property
    def state_word(self):
        return self.state or self.transport + 0x10


def _words(data):
    n = len(data) // 4
    return struct.unpack('<%dI' % n, data[:n * 4])


def _a1_id(W, i, back=24):
    """RPC ID loaded into a1 (lui a1 / ori a1,a1) before instruction i, or None."""
    for j in range(i - 1, max(0, i - back), -1):
        x = W[j]
        if (x >> 26) == 0xD and ((x >> 16) & 31) == 5 and ((x >> 21) & 31) == 5:
            for k in range(j - 1, max(0, j - 12), -1):
                y = W[k]
                if (y >> 26) == 0xF and ((y >> 16) & 31) == 5:
                    return ((y & 0xFFFF) << 16) | (x & 0xFFFF)
            return None
    return None


def scan(elf, delta=ORIGINAL_ELF_DELTA, ids=RPC_2000):
    """Find the library's sceSifCallRpc and every call into it.

    Every RPC ID appears twice: at sceSifBindRpc (init) and at sceSifCallRpc.
    The call target is the jal right after the ID that is not the bind target
    (bind runs first and has the lower address in libkernel)."""
    W = _words(elf)
    targets = {}
    for i, w in enumerate(W):
        if (w >> 26) == 3:
            rid = _a1_id(W, i, back=10)
            if rid in ids:
                targets.setdefault((w & 0x3FFFFFF) << 2, set()).add(rid)
    full = sorted(t for t, s in targets.items() if len(s) >= len(ids) - 2)
    if len(full) != 2:
        raise ValueError('library RPC calls not found')
    call = full[1]
    jal = (3 << 26) | (call >> 2)
    sites = []
    for i, w in enumerate(W):
        if w == jal:
            rid = _a1_id(W, i)
            if rid in ids:
                sites.append((i * 4 + delta, rid))
    return call, tuple(sites)


REVISIONS = {}


def revision(elf):
    digest = hashlib.sha256(elf).hexdigest()
    rev = REVISIONS.get(digest)
    if rev is None:
        raise ValueError('unknown START revision %s' % digest[:12])
    return rev


def _register(name, digest, call, sites, transport=0, code=()):
    REVISIONS[digest] = Revision(name, digest, call, tuple(sites), transport, code)


def _rrv_sites(base, shift):
    order = [(0x2269B8, 0xB84), (0x226A24, 0xB85), (0x226A80, 0xB88), (0x226ADC, 0xB89),
             (0x226B64, 0xB8A), (0x226BF0, 0xB8B), (0x226CD0, 0xB8C), (0x226DDC, 0xB8C),
             (0x226EA8, 0xB8D), (0x226F8C, 0xB8E), (0x2270C4, 0xB8F), (0x2271A0, 0xBC0),
             (0x227264, 0xBC1)]
    return [(a + shift, 0x80000000 | s) for a, s in order]


# Pinned from scan() on the four dongle STARTs (tests re-derive them). The
# code span runs from the library's init (0x226578) to the end of Init_ilink
# (the receive thread at 0x227590); the hash identifies a revision in memory
# no matter which file booted it.
_A_BLOCK, _B_BLOCK = 0x01F2FF60, 0x01F300E0
CODE_SPAN = (0x226578, 0x227590)


def _span(shift, digest):
    return (CODE_SPAN[0] + shift, CODE_SPAN[1] + shift, digest)


_register('RRV3 Ver. A', 'edeca30be7b6c7d219dfc5ae8dde6ba2ca477a6466398bb29467b63d28741971', 0x310A78, _rrv_sites(0, 0),
          _A_BLOCK, _span(0, '6a50847720fc31c0db0b3606e6b0769b902c14a946412dcf95c93d36f92e7c6b'))
_register('RRV1 Ver. A', 'f6fbbcfe5eaa864bf42f1d0c0ef51a3e849e0ae69e3a23eb99f68ae97c5e2f15', 0x310AB8, _rrv_sites(0, 0),
          _A_BLOCK, _span(0, 'feb32245698e349daf26a0ef241e2e1182f9bf3f7bcae8c95da290a8405240d8'))
_register('RRV1 Ver. B', 'b76a3fe3b39c2eb73b2f59fbd4fa54027132a2725d78db6b3c4bc83b379b46d6', 0x310B78, _rrv_sites(0, 0x28),
          _B_BLOCK, _span(0x28, '7608472782d511e202950da480d1ac93e7516587d2d8e1c41c614b18241dd2fa'))
_register('RRV2 Ver. B', 'c2152d400955b4224d5969d20a7c9653e0367423e6e91ee984918d9b18f90268', 0x310BB8, _rrv_sites(0, 0x28),
          _B_BLOCK, _span(0x28, '35b1cd0a3a4d68746fb44fcaecbb5e373323b7265f1dc775c23ac2755fad9459'))

# Init_ilink clears the link block, then stores 0x120 at +0x20B4 before its
# first library call, and the receive thread entry at +0x80 once it has
# created the sockets. Both zero means no socket call has happened yet.
INIT_MARK, THREAD_ENTRY = 0x20B4, 0x80


def shim_code():
    raw = bytes.fromhex((HERE / 'ilsock_shim.hex').read_text(encoding='ascii').strip())
    return raw


HANDLER_OFFSET = 0x4A0  # `handler` in ilsock_shim.S (checked by the build test)


def region_image(ids=RPC_2000, addr=DEFAULT_ADDR, node=0, wake=0):
    img = bytearray(REGION_BYTES)
    struct.pack_into('<II', img, 0, MAGIC, VERSION)
    struct.pack_into('<i', img, H_SEMA, -1)
    struct.pack_into('<III', img, H_NODE, node, *addr)
    struct.pack_into('<I', img, H_HANDLER, REGION + CODE + HANDLER_OFFSET)
    struct.pack_into('<I', img, H_WAKE, wake)
    if len(ids) > 15:
        raise ValueError('RPC table full')
    for n, (rid, op) in enumerate(sorted(ids.items())):
        struct.pack_into('<II', img, TABLE + 8 * n, rid, op)
    struct.pack_into('<6I', img, SEMA, 0, 1, 0, 0, 0, 0)
    code = shim_code()
    if len(code) > TX - CODE:
        raise ValueError('shim too large')
    img[CODE:CODE + len(code)] = code
    return bytes(img)


def jal(target):
    return (3 << 26) | ((target >> 2) & 0x3FFFFFF)


def stage(original, out):
    """Write a copy of START with the shim segment and the call sites redirected."""
    elf = bytearray(Path(original).read_bytes())
    rev = revision(bytes(elf))
    call, sites = scan(bytes(elf))
    if call != rev.call_rpc or sites != rev.sites:
        raise ValueError('call sites differ from the pinned revision')
    if elf[:4] != b'\x7fELF' or struct.unpack_from('<H', elf, 0x2C)[0] != 1:
        raise ValueError('expected an ELF with one program header')
    phoff = struct.unpack_from('<I', elf, 0x1C)[0]
    first = struct.unpack_from('<8I', elf, phoff)
    if phoff + 64 > first[1]:
        raise ValueError('no room for a second program header')
    entry = REGION + CODE
    for va, _ in sites:
        off = va - ORIGINAL_ELF_DELTA
        if struct.unpack_from('<I', elf, off)[0] != jal(call):
            raise ValueError('call site %x is not original' % va)
        struct.pack_into('<I', elf, off, jal(entry))
    while len(elf) % 16:
        elf.append(0)
    offset = len(elf)
    region = region_image()
    elf += region
    # PT_LOAD, RWX, filesz = memsz, align 16
    struct.pack_into('<8I', elf, phoff + 32, 1, offset, REGION, REGION, len(region), len(region), 7, 16)
    struct.pack_into('<H', elf, 0x2C, 2)
    Path(out).write_bytes(bytes(elf))
    return dict(revision=rev.name, sites=len(sites), region=hex(REGION),
                staged_sha256=hashlib.sha256(bytes(elf)).hexdigest())


# ------------------------------------------------- hooking a running game

class AttachFailed(RuntimeError):
    """1: the game had already started its link; 2: the hook did not verify;
    3: the shim region did not read back."""

    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code


ENTRY = REGION + CODE


def _read(p, address, n):
    """n bytes from kseg0 (low kuseg reads come back 0 before the game's TLB is up)."""
    out = []
    for off in range(0, n, 4096):
        k = min(4096, n - off) // 4
        out.extend(p.words(tuple(A + address + off + 4 * i for i in range(k))))
    return struct.pack('<%dI' % len(out), *out)


def _site_groups(table=None):
    groups = {}
    for rev in (REVISIONS if table is None else table).values():
        groups.setdefault(tuple(a for a, _ in rev.sites), []).append(rev)
    return groups


def running_revision(p, table=None):
    """(revision, state) of RRV code in memory, by its call sites: state is
    'original' (not hooked) or 'hooked' (sites already go to the shim), or
    (None, None). Says nothing about which file booted the game. `table`
    picks another game's revisions (default: RRV's)."""
    for addrs, revs in _site_groups(table).items():
        words = p.words(tuple(A + a for a in addrs))
        for rev in revs:
            if all(w == jal(rev.call_rpc) for w in words):
                return rev, 'original'
        if all(w == jal(ENTRY) for w in words):
            # Hooked earlier (PiNE.LINK restarted): the code span tells which.
            for rev in revs:
                if hooked_code_matches(p, rev):
                    return rev, 'hooked'
    return None, None


def _span_bytes(p, rev):
    lo, hi, _ = rev.code
    return bytearray(_read(p, lo, hi - lo))


def code_matches(p, rev):
    """The whole original library + Init_ilink span is loaded (not mid-copy)."""
    return hashlib.sha256(_span_bytes(p, rev)).hexdigest() == rev.code[2]


def hooked_code_matches(p, rev):
    lo, _, digest = rev.code
    span = _span_bytes(p, rev)
    for va, _ in rev.sites:
        if struct.unpack_from('<I', span, va - lo)[0] != jal(ENTRY):
            return False
        struct.pack_into('<I', span, va - lo, jal(rev.call_rpc))
    return hashlib.sha256(span).hexdigest() == digest


def link_started(p, rev):
    """True once the game's link setup has begun (it may already have called the library)."""
    return any(p.words(tuple(A + a for a in rev.started_words)))


def install_running(p, rev, node, *, check=lambda: None):
    """Hook a booting game in memory: write the shim region, then send the
    library's calls to it. Only safe before Init_ilink starts, which is
    checked before and after each step. Returns an attached Cabinet."""
    def cold_check():
        check()
        if not code_matches(p, rev):
            raise AttachFailed(2, 'original library code changed')
        if link_started(p, rev):
            raise AttachFailed(1, 'the game had already started its link')
    cold_check()
    image = region_image(rev.rpc, node=node, wake=rev.wake)
    want = struct.unpack('<%dI' % (len(image) // 4), image)
    have = struct.unpack('<%dI' % (len(image) // 4), _read(p, REGION, len(image)))
    if any(have) or any(_read(p, REGION - REGION_MARGIN, REGION_MARGIN)) or any(_read(p, REGION + REGION_BYTES, REGION_MARGIN)):
        raise AttachFailed(3, 'shim region or margin is in use')
    cold_check()
    writes = [(A + REGION + 4 * i, w) for i, w in enumerate(want) if i and w]
    for off in range(0, len(writes), 1024):
        check()
        p.write_words(writes[off:off + 1024])
    check()
    p.write_words([(A + REGION, want[0])])  # magic last
    if _read(p, REGION, len(image)) != image:
        raise AttachFailed(3, 'shim region did not read back')
    cold_check()
    p.write_words([(A + va, jal(ENTRY)) for va, _ in rev.sites])
    check()
    if not hooked_code_matches(p, rev):
        raise AttachFailed(2, 'call sites did not read back')
    if link_started(p, rev):
        # A call may have gone to the IOP before the sites changed.
        raise AttachFailed(1, 'the game started its link while hooking')
    cab = Cabinet(p, node, image)
    cab.attach()
    return cab


def still_hooked(p, rev):
    """Region and hooked sites still in place (a reset or reload clears them)."""
    if p.words((A + REGION, A + REGION + 4)) != (MAGIC, VERSION):
        return False
    return p.words(tuple(A + va for va, _ in rev.sites)) == (jal(ENTRY),) * len(rev.sites)


# ---------------------------------------------------------------- host side

def sockaddr_label(index):
    """EUI-64 the host puts on datagrams from cabinet `index` (never DEFAULT_ADDR)."""
    return bytes([0x02, 0x50, 0x4C, 0x4B, 0x00, 0x00, 0x00, index + 1])


class Cabinet:
    """One staged cabinet's rings, read and written over PINE (p: words/block/write_words)."""

    def __init__(self, p, index, image=None):
        self.p = p
        self.index = index
        self.label = sockaddr_label(index)
        self.image = image if image is not None else region_image()
        self.send_tail = None
        self.recv_head = None

    def r(self, off):
        return self.p.words((A + REGION + off,))[0]

    def attach(self):
        magic, version = self.p.words((A + REGION, A + REGION + 4))
        if (magic, version) != (MAGIC, VERSION):
            raise RuntimeError('cabinet %d: staged shim region not found' % (self.index + 1))
        self.check_code()
        self.send_tail = self.r(H_SEND_TAIL)
        self.recv_head = self.r(H_RECV_HEAD)
        self.p.write_words([(A + REGION + H_NODE, self.index)])

    def check_code(self):
        code = self.image[CODE:TX]
        if self.p.block(A + REGION + CODE, len(code)) != code:
            raise RuntimeError('cabinet %d: shim code changed' % (self.index + 1))
        # The shared code alone no longer identifies the game's ABI or wake
        # policy. Verify immutable configuration, not guest-owned socket state.
        for start, end in ((H_HANDLER, H_WAKE + 4), (TABLE, SEMA)):
            if self.p.block(A + REGION + start, end - start) != self.image[start:end]:
                raise RuntimeError('cabinet %d: shim configuration changed' % (self.index + 1))

    def header(self):
        v = self.p.words(tuple(A + REGION + o for o in range(0, 0x48, 4)))
        return dict(zip(range(0, 0x48, 4), v))

    def bound_ports(self):
        raw = self.p.block(A + REGION + SOCKETS, SOCKET_BYTES * NSOCKETS)
        return {struct.unpack_from('<I', raw, i * SOCKET_BYTES + 4)[0] & 0xFFFF
                for i in range(NSOCKETS) if struct.unpack_from('<I', raw, i * SOCKET_BYTES)[0]}

    def socket_port(self, sock):
        if not 0 <= sock < NSOCKETS:
            return 0
        return self.r(SOCKETS + sock * SOCKET_BYTES + 4) & 0xFFFF

    def take_sends(self, h):
        """Datagrams the game published since the last pass: (socket, sockaddr12, data)."""
        head, tail = h[H_SEND_HEAD], h[H_SEND_TAIL]
        if tail != self.send_tail:
            raise RuntimeError('cabinet %d: send tail changed by someone else' % (self.index + 1))
        if (head - tail) & 0xFFFFFFFF > SLOTS:
            raise RuntimeError('cabinet %d: send counters out of range' % (self.index + 1))
        out = []
        while tail != head:
            slot = A + REGION + TX + (tail % SLOTS) * SLOT
            n, sock = self.p.words((slot, slot + 4))
            if n > MAXDATA:
                raise RuntimeError('cabinet %d: bad send length %d' % (self.index + 1, n))
            raw = self.p.block(slot, 0x20 + ((n + 3) & ~3))
            out.append((sock, raw[8:20], raw[0x20:0x20 + n]))
            tail = (tail + 1) & 0xFFFFFFFF
        if out:
            self.p.write_words([(A + REGION + H_SEND_TAIL, tail)])
            self.send_tail = tail
        return out

    def room(self, h):
        if h[H_RECV_HEAD] != self.recv_head:
            raise RuntimeError('cabinet %d: receive head changed by someone else' % (self.index + 1))
        used = (self.recv_head - h[H_RECV_TAIL]) & 0xFFFFFFFF
        if used > SLOTS:
            raise RuntimeError('cabinet %d: receive counters out of range' % (self.index + 1))
        return SLOTS - used

    def put(self, source12, data):
        slot = A + REGION + RX + (self.recv_head % SLOTS) * SLOT
        body = struct.pack('<II', len(data), 0) + source12 + b'\0' * 4 + b'\0' * 8 + data
        body += b'\0' * (-len(body) % 4)
        self.p.write_words([(slot + 4 * i, w) for i, (w,) in enumerate(struct.iter_unpack('<I', body))])
        self.recv_head = (self.recv_head + 1) & 0xFFFFFFFF

    def publish(self):
        self.p.write_words([(A + REGION + H_RECV_HEAD, self.recv_head)])


class Router:
    """Moves datagrams between staged cabinets. Broadcast goes to every other
    cabinet with a socket bound to the port; unicast goes to the cabinet whose
    label is the destination address.

    latest=n is for games that only ever read their newest datagrams (Silent
    Scope 2): when a console's receive thread falls behind, older datagrams
    are dropped instead of queued, so the link stays at most about 2n
    datagrams behind instead of filling the backlog and the ring."""

    def __init__(self, cabinets=(), *, latest=0):
        self.cabs = []
        self.sent, self.delivered, self.dropped = {}, {}, {}
        self.pending = {}  # bounded per-cabinet backlog
        self.backlog = 64
        self.latest = latest
        for c in cabinets:
            self.add(c)

    def add(self, cabinet):
        """Start routing for a cabinet (already attached, or attached by attach())."""
        if any(c.index == cabinet.index for c in self.cabs):
            raise ValueError('cabinet %d is already routed' % (cabinet.index + 1))
        self.cabs.append(cabinet)
        self.cabs.sort(key=lambda c: c.index)
        for table in (self.sent, self.delivered, self.dropped):
            table[cabinet.index] = 0
        self.pending[cabinet.index] = []

    def remove(self, index):
        """Stop routing for a cabinet (reset or closed); its backlog is dropped."""
        self.cabs = [c for c in self.cabs if c.index != index]
        # Pending host datagrams may have come from the departed cabinet.
        for i, q in self.pending.items():
            self.dropped[i] += len(q)
            q.clear()

    def attach(self):
        for c in self.cabs:
            c.attach()

    def tick(self):
        heads = [c.header() for c in self.cabs]
        for c, h in zip(self.cabs, heads):
            if (h[0], h[4]) != (MAGIC, VERSION) or h[H_NODE] != c.index:
                raise RuntimeError('cabinet %d: shim header changed' % (c.index + 1))
            if h[H_FAULT]:
                raise RuntimeError('cabinet %d: shim fault %d' % (c.index + 1, h[H_FAULT]))
        ports = None
        moved = 0
        for c, h in zip(self.cabs, heads):
            for sock, addr, data in c.take_sends(h):
                self.sent[c.index] += 1
                port = struct.unpack_from('<H', addr, 2)[0]
                dest = addr[4:12]
                source = bytes([0x10, 0x3C]) + struct.pack('<H', c.socket_port(sock)) + c.label
                if ports is None:
                    ports = {d.index: d.bound_ports() for d in self.cabs}
                for d in self.cabs:
                    if d is c or port not in ports[d.index]:
                        continue
                    if dest == BROADCAST or dest == d.label:
                        q = self.pending[d.index]
                        if self.latest and len(q) >= self.latest:
                            del q[0]           # the oldest goes; the newest is what counts
                            self.dropped[d.index] += 1
                        if len(q) >= self.backlog:
                            self.dropped[d.index] += 1
                        else:
                            q.append((source, data))
                moved += 1
        for d, h in zip(self.cabs, heads):
            q = self.pending[d.index]
            if not q:
                continue
            room = d.room(h)
            if self.latest:
                room = max(0, room - (SLOTS - self.latest))
            n = min(room, len(q))
            for source, data in q[:n]:
                d.put(source, data)
            if n:
                d.publish()
                del q[:n]
                self.delivered[d.index] += n
                moved += n
        return moved

    def stats(self):
        order = [c.index for c in self.cabs]
        return dict(sent=[self.sent[i] for i in order], delivered=[self.delivered[i] for i in order],
                    dropped=[self.dropped[i] for i in order], backlog=[len(self.pending[i]) for i in order])
