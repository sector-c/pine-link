"""Native i.LINK link for Gran Turismo 3 A-spec (USA 1.10), non-blocking.

GT3 runs its own transport (Polyphony's PDI1394.IRX on top of Sony's
ILINK.IRX), not the socket stack of RRV and Time Crisis, so it has its own
shim. The game's EE driver makes two kinds of calls that need a peer:

* the per-frame race exchange (pdi1394_exchange, 'PFIS'), called only from
  the race's link thread. Each console sends its controller frame and gets
  every node's frame of the same exchange back; both consoles simulate both
  cars from them, so they must step on identical frames.
* 8-byte lobby messages (pdi1394_send_msg, 'PFIM'), which the IOP hands to
  the peer's EE driver through its 'PFWE' server.

gt3_shim.S answers both inside the guest (see its header). The link thread
waits in the shim for the peer's frame of the same exchange, as it waited
in the RPC on real hardware; the race loop only polls that thread and never
waits, so the frame rate does not depend on PiNE.LINK. A shim thread hands
incoming messages to the game's own PFWE server function.

The host (Router) only moves frames and messages between the consoles' rings
over PINE and writes the bus status block (own GUID first, then the peer's),
which the game reads to show Console IDs 1 and 2. Nothing is staged on disk:
the hook is written into memory while the game runs, at any moment outside a
linked race (the patched calls are only made in the i.LINK menus and races).

Addresses come from the gt3-decomp sources (pdi1394_rpc.c,
T473_link_session.cpp) and are pinned to the disc's CORE.GT3 by hashes of the
two code units; tests re-derive them from the disc when GT3_CORE is set.
"""
from dataclasses import dataclass
import hashlib
import struct
from pathlib import Path

HERE = Path(__file__).parent
A = 0x80000000

SERIAL = 'pbpx-95503'
IDENTITY = ('pbpx-95503', '8aa991b0', '1.10')

REGION = 0x000C0000
REGION_BYTES = 0x1900
REGION_MARGIN = 0x1000
CODE = 0x100
CODE_END = 0x800
TXF, RXF, FSLOTS, FSLOT = 0x800, 0xC00, 8, 0x80
TXM, RXM, MSLOTS, MSLOT = 0x1000, 0x1080, 16, 8
STACK, STACK_BYTES = 0x1100, 0x800
FRAME = 0x7C
MAGIC = 0x4E335447  # 'GT3N'
VERSION = 1

H_TXF_HEAD, H_TXF_TAIL, H_RXF_HEAD, H_RXF_TAIL = 0x08, 0x0C, 0x10, 0x14
H_TXM_HEAD, H_TXM_TAIL, H_RXM_HEAD, H_RXM_TAIL = 0x18, 0x1C, 0x20, 0x24
H_SEMF, H_SEMM, H_FAULT, H_NODE, H_GONE, H_STARTED = 0x28, 0x2C, 0x30, 0x34, 0x38, 0x3C
H_XCHG, H_WAITS, H_MSGS, H_DELIV, H_FDROP, H_MDROP, H_QUIT, H_ALARMS = range(0x40, 0x60, 4)
H_WAITF, H_MPOST, H_TID, H_LASTSEQ = 0x60, 0x64, 0x68, 0x6C
H_HANDLER, H_DELIVER, H_QUIT_ADDR, H_GOSEMA_ADDR, H_RPCSERVER, H_GP = range(0x70, 0x88, 4)
SEMA_PARAM, THREAD_PARAM, PACKET = 0x90, 0xA8, 0xD0
HEADER_WORDS = 0x70 // 4
CONFIG = ((H_HANDLER, PACKET), (CODE, CODE_END))   # immutable after staging: configuration, code

ENTRY_EXCHANGE = REGION + CODE
ENTRY_MESSAGE = REGION + CODE + 8
# Offsets in the shim code (checked against the source by the build test).
HANDLER_OFFSET = 0x444
DELIVER_OFFSET = 0x3A4

DELIVER_PRIORITY = 1   # the priority pdi1394_init gives the game's own PFWE server thread


@dataclass(frozen=True)
class Revision:
    name: str
    identity: tuple
    exchange_sites: tuple   # jal pdi1394_exchange in link_thread_step
    exchange: int
    message_site: int       # jal sceSifCallRpc ('PFIM', fno 0) in pdi1394_send_msg
    call_rpc: int
    code: tuple             # ((start, end, sha256), ...) of the original code units
    pdi: int                # s_pdi (Pdi1394Ctx)
    quit: int               # g_linkThreadQuit
    go_sema: int            # g_linkGoSema (-1 outside a race session)
    reset_nodes: int        # g_linkResetNodes
    rpc_server: int         # pdi1394_rpc_server (the PFWE server function)
    gp: int                 # the game's _gp
    game: str = 'gt3'

    @property
    def sites(self):
        return tuple((a, self.exchange) for a in self.exchange_sites) + ((self.message_site, self.call_rpc),)

    @property
    def status(self):
        return self.pdi + 0xB8


GT3_US_110 = Revision(
    'GT3 USA 1.10', IDENTITY,
    exchange_sites=(0x0022CED0, 0x0022CF30, 0x0022D05C), exchange=0x0026E938,
    message_site=0x0026E8F0, call_rpc=0x00288B68,
    code=((0x0022CB58, 0x0022DA98, '1459155123de4dacebdf606f53a3ee9a3765535400f524baca3aa6d0dc47aeac'),   # T473 link session
          (0x0026E3E0, 0x0026F538, 'e75a1b451614984a1d903f99af1a0c01236bd5e2cb7a27831cc041a999a5537e')),  # pdi1394_rpc.c
    pdi=0x004AB140, quit=0x00352CA4, go_sema=0x00352C98, reset_nodes=0x00352CBC,
    rpc_server=0x0026E5C0, gp=0x003579F0)
REVISIONS = {GT3_US_110.identity: GT3_US_110}

PDI_MAGIC = ((0x000, 0xAC1DCAFE), (0x120, 0xDEADBEAF))   # set by pdi1394_init
NO_SESSION = 0xFFFFFFFF
GUIDS = (bytes.fromhex('0800460000000001'), bytes.fromhex('0800460000000002'))
STATUS_BYTES = 0x4C
END = 0x80


def status_block(me, nodes=2):
    """What the IOP pushes after a bus reset: this console's GUID first.

    The last word (unk48) is the only one the game tests for "the link is
    still up": F_0022CCB0 reads it in RaceLinkBattle's PAUSED and WAITING
    states, which every command exchange (a pause, an end) passes through.
    With 0 there, pressing START in a linked race ends it with a connection
    error. It is 1 while a peer is present and 0 when this console is alone,
    so a peer that leaves during a pause still ends the race."""
    order = [me] + [i for i in range(nodes) if i != me]
    block = b''.join(GUIDS[i] for i in order) + bytes(8 * (8 - nodes))
    return block + struct.pack('<iii', nodes, (1 << nodes) - 1, int(nodes > 1))


def jal(target):
    return (3 << 26) | ((target >> 2) & 0x3FFFFFF)


def shim_code():
    return bytes.fromhex((HERE / 'gt3_shim.hex').read_text(encoding='ascii').strip())


def region_image(rev=GT3_US_110, node=0):
    img = bytearray(REGION_BYTES)
    struct.pack_into('<II', img, 0, MAGIC, VERSION)
    struct.pack_into('<ii', img, H_SEMF, -1, -1)
    struct.pack_into('<I', img, H_NODE, node)
    struct.pack_into('<I', img, H_TID, 0xFFFFFFFF)
    struct.pack_into('<6I', img, H_HANDLER, REGION + CODE + HANDLER_OFFSET, REGION + CODE + DELIVER_OFFSET,
                     rev.quit, rev.go_sema, rev.rpc_server, rev.gp)
    struct.pack_into('<6I', img, SEMA_PARAM, 0, 1, 0, 0, 0, 0)
    struct.pack_into('<9I', img, THREAD_PARAM, 0, REGION + CODE + DELIVER_OFFSET, REGION + STACK, STACK_BYTES,
                     rev.gp, DELIVER_PRIORITY, 0, 0, 0)
    code = shim_code()
    if len(code) > CODE_END - CODE:
        raise ValueError('shim too large')
    img[CODE:CODE + len(code)] = code
    return bytes(img)


# ------------------------------------------------- hooking a running game

class AttachFailed(RuntimeError):
    """2: the hook did not verify; 3: the shim region did not read back."""

    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code


def _read(p, address, n):
    """n bytes from kseg0, in PINE batches."""
    out = []
    for off in range(0, n, 4096):
        k = min(4096, n - off) // 4
        out.extend(p.words(tuple(A + address + off + 4 * i for i in range(k))))
    return struct.pack('<%dI' % len(out), *out)


def site_words(p, rev):
    return p.words(tuple(A + a for a, _ in rev.sites))


def running_revision(p, table=None):
    """(revision, 'original' | 'hooked') if GT3's link code is in memory, else (None, None)."""
    for rev in (REVISIONS if table is None else table).values():
        words = site_words(p, rev)
        if all(w == jal(t) for w, (_, t) in zip(words, rev.sites)):
            return rev, 'original'
        if all(w == jal(e) for w, e in zip(words, entries(rev))):
            return rev, 'hooked'
    return None, None


def entries(rev):
    return (ENTRY_EXCHANGE,) * len(rev.exchange_sites) + (ENTRY_MESSAGE,)


def _units(p, rev, hooked):
    ok = True
    for lo, hi, digest in rev.code:
        span = bytearray(_read(p, lo, hi - lo))
        if hooked:
            for (va, target), entry in zip(rev.sites, entries(rev)):
                if lo <= va < hi:
                    if struct.unpack_from('<I', span, va - lo)[0] != jal(entry):
                        return False
                    struct.pack_into('<I', span, va - lo, jal(target))
        ok = ok and hashlib.sha256(span).hexdigest() == digest
    return ok


def code_matches(p, rev):
    """Both original code units are loaded (not mid-copy)."""
    return _units(p, rev, False)


def hooked_code_matches(p, rev):
    return _units(p, rev, True)


def driver_ready(p, rev):
    """pdi1394_init has run: the driver context and its queues exist."""
    return p.words(tuple(A + rev.pdi + o for o, _ in PDI_MAGIC)) == tuple(w for _, w in PDI_MAGIC)


def in_session(p, rev):
    """A linked race session exists (its link thread may be in an exchange)."""
    return p.words((A + rev.go_sema,))[0] != NO_SESSION


def install_running(p, rev, node, *, check=lambda: None):
    """Hook a running game in memory: write the shim region, then point the
    exchange and message calls at it. Only outside a race session, which is
    checked before and after each step. Returns an attached Console."""
    def cold_check():
        check()
        if not code_matches(p, rev):
            raise AttachFailed(2, 'original driver code changed')
        if not driver_ready(p, rev) or in_session(p, rev):
            raise AttachFailed(2, 'the driver state changed while hooking')
    cold_check()
    image = region_image(rev, node=node)
    want = struct.unpack('<%dI' % (len(image) // 4), image)
    if (any(_read(p, REGION, len(image))) or any(_read(p, REGION - REGION_MARGIN, REGION_MARGIN))
            or any(_read(p, REGION + REGION_BYTES, REGION_MARGIN))):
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
    p.write_words([(A + va, jal(e)) for (va, _), e in zip(rev.sites, entries(rev))])
    check()
    if not hooked_code_matches(p, rev):
        raise AttachFailed(2, 'call sites did not read back')
    console = Console(p, node, rev, image)
    console.attach()
    return console


def still_hooked(p, rev):
    """Region and hooked calls still in place (a reset or reload clears them)."""
    if p.words((A + REGION, A + REGION + 4)) != (MAGIC, VERSION):
        return False
    return tuple(site_words(p, rev)) == tuple(jal(e) for e in entries(rev))


# ---------------------------------------------------------------- host side

class Console:
    """One hooked console's rings and bus status, read and written over PINE."""

    def __init__(self, p, index, rev=GT3_US_110, image=None):
        self.p, self.index, self.rev = p, index, rev
        self.image = image if image is not None else region_image(rev, node=index)
        self.txf_tail = self.rxf_head = self.txm_tail = self.rxm_head = None
        self.nodes = None      # node count last written to the status block

    def attach(self):
        if self.p.words((A + REGION, A + REGION + 4)) != (MAGIC, VERSION):
            raise RuntimeError('console %d: shim region not found' % (self.index + 1))
        self.check_code()
        h = self.header()
        self.txf_tail, self.rxf_head = h[H_TXF_TAIL], h[H_RXF_HEAD]
        self.txm_tail, self.rxm_head = h[H_TXM_TAIL], h[H_RXM_HEAD]
        self.p.write_words([(A + REGION + H_NODE, self.index)])

    def check_code(self):
        for lo, hi in CONFIG:
            if self.p.block(A + REGION + lo, hi - lo) != self.image[lo:hi]:
                raise RuntimeError('console %d: shim code or configuration changed' % (self.index + 1))
        if self.p.words((A + REGION + H_NODE,))[0] != self.index:
            raise RuntimeError('console %d: node word changed' % (self.index + 1))

    def header(self):
        v = self.p.words(tuple(A + REGION + o for o in range(0, HEADER_WORDS * 4, 4)))
        return dict(zip(range(0, HEADER_WORDS * 4, 4), v))

    def _ring(self, h, head_off, tail, slots, what):
        head = h[head_off]
        if (head - tail) & 0xFFFFFFFF > slots:
            raise RuntimeError('console %d: %s counters out of range' % (self.index + 1, what))
        return head

    def take(self, h):
        """Frames and messages this console sent since the last pass."""
        if h[H_TXF_TAIL] != self.txf_tail or h[H_TXM_TAIL] != self.txm_tail:
            raise RuntimeError('console %d: send tail changed by someone else' % (self.index + 1))
        frames, msgs, writes = [], [], []
        head = self._ring(h, H_TXF_HEAD, self.txf_tail, FSLOTS, 'frame')
        while self.txf_tail != head:
            raw = self.p.block(A + REGION + TXF + (self.txf_tail % FSLOTS) * FSLOT, FSLOT)
            frames.append((struct.unpack_from('<I', raw)[0], raw[4:4 + FRAME]))
            self.txf_tail = (self.txf_tail + 1) & 0xFFFFFFFF
        if frames:
            writes.append((A + REGION + H_TXF_TAIL, self.txf_tail))
        head = self._ring(h, H_TXM_HEAD, self.txm_tail, MSLOTS, 'message')
        while self.txm_tail != head:
            msgs.append(self.p.block(A + REGION + TXM + (self.txm_tail % MSLOTS) * MSLOT, MSLOT))
            self.txm_tail = (self.txm_tail + 1) & 0xFFFFFFFF
        if msgs:
            writes.append((A + REGION + H_TXM_TAIL, self.txm_tail))
        if writes:
            self.p.write_words(writes)
        return frames, msgs

    def room(self, h):
        if h[H_RXF_HEAD] != self.rxf_head or h[H_RXM_HEAD] != self.rxm_head:
            raise RuntimeError('console %d: receive head changed by someone else' % (self.index + 1))
        f = (self.rxf_head - h[H_RXF_TAIL]) & 0xFFFFFFFF
        m = (self.rxm_head - h[H_RXM_TAIL]) & 0xFFFFFFFF
        if f > FSLOTS or m > MSLOTS:
            raise RuntimeError('console %d: receive counters out of range' % (self.index + 1))
        return FSLOTS - f, MSLOTS - m

    def put(self, frames, msgs):
        """Write frames and messages into free receive slots, then publish."""
        writes = []
        for seq, data in frames:
            slot = A + REGION + RXF + (self.rxf_head % FSLOTS) * FSLOT
            body = struct.pack('<I', seq) + data
            writes += [(slot + 4 * i, w) for i, (w,) in enumerate(struct.iter_unpack('<I', body))]
            self.rxf_head = (self.rxf_head + 1) & 0xFFFFFFFF
        for msg in msgs:
            slot = A + REGION + RXM + (self.rxm_head % MSLOTS) * MSLOT
            writes += [(slot, struct.unpack_from('<I', msg)[0]), (slot + 4, struct.unpack_from('<I', msg, 4)[0])]
            self.rxm_head = (self.rxm_head + 1) & 0xFFFFFFFF
        if not writes:
            return
        self.p.write_words(writes)
        heads = []
        if frames:
            heads.append((A + REGION + H_RXF_HEAD, self.rxf_head))
        if msgs:
            heads.append((A + REGION + H_RXM_HEAD, self.rxm_head))
        self.p.write_words(heads)   # published after the data

    def topology(self, nodes, force=False):
        """The bus status the game polls: both consoles (2), or only itself (1)."""
        want = status_block(self.index if nodes == 2 else 0, nodes)
        if force or self.nodes != nodes or self.p.block(A + self.rev.status, STATUS_BYTES) != want:
            self.p.write_words([(A + self.rev.status + o, struct.unpack_from('<I', want, o)[0])
                                for o in range(0, STATUS_BYTES, 4)] + [(A + self.rev.reset_nodes, nodes)])
            self.nodes = nodes
            return True
        return False

    def gone(self, flag):
        self.p.write_words([(A + REGION + H_GONE, 1 if flag else 0)])


class Router:
    """Moves frames and messages between the two hooked consoles.

    A frame or message from a console whose peer is not hooked is dropped,
    as on an unplugged cable; the consoles' own rings hold the rest until
    there is room. While only one console is hooked, its status block says
    it is alone; once both are, each sees itself first and the other second."""

    def __init__(self, consoles=()):
        self.cons = []
        self.sent = {}
        self.delivered = {}
        self.dropped = {}
        self.pending = {}
        self.backlog = 64
        self.lost = set()     # indexes whose peer left mid-session (END sent)
        for c in consoles:
            self.add(c)

    def add(self, console):
        if any(c.index == console.index for c in self.cons):
            raise ValueError('console %d is already routed' % (console.index + 1))
        self.cons.append(console)
        self.cons.sort(key=lambda c: c.index)
        for t in (self.sent, self.delivered, self.dropped):
            t[console.index] = [0, 0]
        self.pending[console.index] = ([], [])
        self.topology()

    def remove(self, index):
        self.cons = [c for c in self.cons if c.index != index]
        for i, (f, m) in self.pending.items():
            self.dropped[i][0] += len(f)
            self.dropped[i][1] += len(m)
            f.clear(); m.clear()
        for c in self.cons:
            try:
                c.gone(True)       # a race in progress ends as on a cable pull
                self.lost.add(c.index)
            except (OSError, EOFError, RuntimeError, ValueError):
                pass
        self.topology()

    def topology(self, force=False):
        nodes = 2 if len(self.cons) == 2 else 1
        changed = []
        for c in self.cons:
            try:
                if nodes == 2 and c.index in self.lost:
                    c.gone(False)
                    self.lost.discard(c.index)
                if c.topology(nodes, force):
                    changed.append(c.index)
            except (OSError, EOFError, RuntimeError, ValueError):
                pass
        return changed

    def tick(self):
        heads = [c.header() for c in self.cons]
        for c, h in zip(self.cons, heads):
            if (h[0], h[4]) != (MAGIC, VERSION) or h[H_NODE] != c.index:
                raise RuntimeError('console %d: shim header changed' % (c.index + 1))
            if h[H_FAULT]:
                raise RuntimeError('console %d: shim fault %d' % (c.index + 1, h[H_FAULT]))
        moved = 0
        for c, h in zip(self.cons, heads):
            frames, msgs = c.take(h)
            self.sent[c.index][0] += len(frames)
            self.sent[c.index][1] += len(msgs)
            for d in self.cons:
                if d is c:
                    continue
                f, m = self.pending[d.index]
                for kind, items, q in ((0, frames, f), (1, msgs, m)):
                    room = self.backlog - len(q)
                    q.extend(items[:room])
                    self.dropped[d.index][kind] += max(0, len(items) - room)
            if len(self.cons) < 2:
                self.dropped[c.index][0] += len(frames)
                self.dropped[c.index][1] += len(msgs)
            moved += len(frames) + len(msgs)
        for d, h in zip(self.cons, heads):
            f, m = self.pending[d.index]
            if not f and not m:
                continue
            rf, rm = d.room(h)
            nf, nm = min(rf, len(f)), min(rm, len(m))
            if nf or nm:
                d.put(f[:nf], m[:nm])
                del f[:nf]; del m[:nm]
                self.delivered[d.index][0] += nf
                self.delivered[d.index][1] += nm
                moved += nf + nm
        return moved

    def stats(self):
        order = [c.index for c in self.cons]
        return dict(frames_sent=[self.sent[i][0] for i in order], frames_delivered=[self.delivered[i][0] for i in order],
                    messages_sent=[self.sent[i][1] for i in order], messages_delivered=[self.delivered[i][1] for i in order],
                    dropped=[self.dropped[i] for i in order],
                    backlog=[[len(q) for q in self.pending[i]] for i in order])
