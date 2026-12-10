"""Native i.LINK link for Silent Scope 2: Dark Silhouette (USA, SLUS-20243), non-blocking.

Silent Scope 2 links over i.LINK through Sony's EE socket library (libilsock,
"PsIIilsock 2100", socketee.c) and the IOP ILSOCK server it loads from the
disc: one sceSifCallRpc per socket call, each to its own RPC ID. These are the
2000-era IDs (0x80000B84..0x80000BC1) and buffer layouts that Ridge Racer V
uses, so the shared shim (research/rrv/ilsock_shim.S) and host router serve
it unchanged; only the revision below is SS2's. On stock PCSX2 the IOP never
delivers a datagram, so without this the title screen stays at SOLO PLAY.

What the game does with its sockets (USA addresses, gp = 0x24D5F0):

- main 0x119570 calls link init 0x196F10 (0x1195E8) after the other
  subsystems: it loads ILINK.IRX and ILSOCK.IRX, then sceILsockInit 0x197780
  (binds the servers, RPC 0xB84, then sets its "initialized" word gp-0x6C34
  = 0x2469BC) and the local address (0xBC0, kept at gp-0x6C48/-0x6C44).
- right after, 0x196FF0 (0x1195F0) opens three sockets (0xB88): socket 0
  bound to port 0x3412 (receive only), sockets 1 and 2 on port 0; socket 2
  is connected (0xB8B) to the broadcast address. It stores the receive
  thread's entry 0x1971F0 at 0x3AD884 and starts it (priority 10).
- the frame sender 0x197510 (from 0x190FA0 and 0x191404) cuts each 744-byte
  message into two 492-byte records and sends them (0xB8C, 0x197E30).
- receive thread 0x1971F0: recvfrom (0xB8F) on socket 0 until a record
  comes from an address other than its own, then connect(socket 1, that
  address) and sets the connected word gp-0x6C60 = 0x246990 to 1; after
  that recv (0xB8E) on socket 0, into the 16-entry ring 0x3AD8B0. It is the
  only caller of recv and recvfrom, so it is the only thread that ever
  sleeps in the shim.
- 0x1971B0 (from 0x1976C0) closes the three sockets (0xB89) and 0x196FF0
  opens them again (0x1976C8): the game's own link reset.
- terminate (0xB85), sendto (0xB8D) and node info (0xBC1) are bound but
  never called.

The shim answers every call inside the game; the host only moves datagrams
between the two consoles' rings over PINE. Each console reports the same
local address (DEFAULT_ADDR) and the host labels a datagram with the sending
console's own address, so each game sees a peer that is not itself and
connects. Which side a console plays is the game's own Link ID setting
(Options > System Settings > Link ID: Player1 on one console, Player2 on the
other), which PiNE.LINK does not change. Wake mode is WAKE_ALARM (as RRV):
SS2 does not patch the kernel's alarm code, so a BIOS alarm every 8 hblanks
wakes the receive thread as soon as a datagram is there.

Nothing here reads a .protocol file; protocols/ss2.u.protocol (the old
relay) is not used.
"""
import hashlib
import struct

from research.rrv.rrv_native import RPC_2000, WAKE_ALARM, Revision, _words

SERIAL = 'slus-20243'          # PINE game ID as PCSX2 reports it (lower case)
TITLE = 'SILENT SCOPE 2'
GP = 0x24D5F0
INIT_WORD = GP - 0x6C34        # sceILsockInit's "initialized" word
THREAD_ENTRY = 0x3AD884        # receive thread entry in its ee_thread_t
CONNECTED = GP - 0x6C60        # 1 once the receive thread has connected to a peer

# In call order: init, socket, close, bind, connect, send, recv, recvfrom, local address.
ORDER = (0x80000B84, 0x80000B88, 0x80000B89, 0x80000B8A, 0x80000B8B, 0x80000B8C,
         0x80000B8E, 0x80000B8F, 0x80000BC0)

# The game reads only its newest message (the reassembler scans its ring
# backwards from the producer index), and in play the receive thread can run
# less often than the peer sends. Keep at most 4 datagrams (2 messages, about
# 2 frames) waiting per console, so a slow receiver drops old frames instead
# of running a second or more behind.
LATEST = 4

# Pinned from scan() on the disc ELF (the tests re-derive them with SS2_ELF).
# Span: link init 0x196F10 .. end of the library's local-address call; it
# holds the game's link code, the receive thread and every call site.
SS2_US = Revision(
    'SS2 USA', '43aa127051bbb0b88210dac0f0ad6df4af5c256ac0843e13543afad818abefed', 0x106098,
    tuple(zip((0x197BB4, 0x197C50, 0x197CC0, 0x197D54, 0x197DF4, 0x197EEC, 0x197FF8, 0x198150,
               0x198230), ORDER)),
    0, (0x196F10, 0x1982D0, '420c35b6964b72a9bdf3120722525ae7180d2e53c48ecd23ffc92740ddcf7b0b'),
    game='ss2', started=(INIT_WORD, THREAD_ENTRY), state=CONNECTED, wake=WAKE_ALARM, latest=LATEST)

# The running-game table (keyed like rrv_native.REVISIONS).
REVISIONS = {SS2_US.sha256: SS2_US}


def program(elf):
    """(VA of the first loadable byte, file offset) of the disc ELF."""
    phoff = struct.unpack_from('<I', elf, 0x1C)[0]
    _, off, va = struct.unpack_from('<III', elf, phoff)
    return va, off


def _a1_id(W, i, back=24):
    """RPC ID in a1 before instruction i. This library builds it with
    lui v0,0x8000 / ori a1,v0,ID, so the lui may target any register."""
    for j in range(i - 1, max(0, i - back), -1):
        x = W[j]
        if (x >> 26) == 0xD and ((x >> 16) & 31) == 5:
            rs = (x >> 21) & 31
            for k in range(j - 1, max(0, j - 12), -1):
                y = W[k]
                if (y >> 26) == 0xF and ((y >> 16) & 31) == rs:
                    return ((y & 0xFFFF) << 16) | (x & 0xFFFF)
            return None
    return None


def scan(elf, ids=RPC_2000):
    """(sceSifCallRpc, ((site, RPC ID), ...)) of the disc ELF.

    Every ID appears at sceSifBindRpc (init, the lower libkernel address) and
    at sceSifCallRpc; a printf after some calls also follows an ID load, so
    only targets that take nearly every ID count."""
    va, off = program(elf)
    delta = va - off
    W = _words(elf)
    targets = {}
    for i, w in enumerate(W):
        if (w >> 26) == 3:
            rid = _a1_id(W, i, back=10)
            if rid in ids:
                targets.setdefault((w & 0x3FFFFFF) << 2, set()).add(rid)
    full = sorted(t for t, s in targets.items() if len(s) >= len(ids) - 4)
    if len(full) != 2:
        raise ValueError('library RPC calls not found')
    call = full[1]
    jal = (3 << 26) | (call >> 2)
    sites = tuple((i * 4 + delta, rid) for i, w in enumerate(W)
                  if w == jal and (rid := _a1_id(W, i)) in ids)
    return call, sites


def code_digest(elf, rev=SS2_US):
    va, off = program(elf)
    lo, hi, _ = rev.code
    return hashlib.sha256(elf[lo - va + off:hi - va + off]).hexdigest()
