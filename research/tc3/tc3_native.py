"""Native i.LINK link for arcade Time Crisis 3 (NM00012 JP, EX, US), non-blocking.

TC3 links over i.LINK through Namco's nmILsock wrapper around Sony's IOP
ILSOCK server: one sceSifCallRpc per socket call, each to its own RPC ID
(0x76550724..0x76550741). On stock PCSX2x6 the IOP never delivers a datagram,
so the link never comes up. This reuses the RRV shim (research/rrv/
ilsock_shim.S) and its host router unchanged in design: the nine library calls
are pointed at the shim, which answers every socket call inside the game, and
the host only moves datagrams between the cabinets' rings over PINE.

What TC3 does with its sockets (JP addresses; EX +0x2C0, US +0x220 in the
library, the link code at 0x250C00..0x251470 likewise relocated):

- link init 0x251070: nmILsockInit (binds the RPC servers, then RPC 0x724),
  local address (0x740), three sockets (0x728): socket 0 bound to port
  0x3412 and used only to receive, socket 1 to send once a peer is known,
  socket 2 connected to the broadcast address. Then it starts the receive
  thread 0x250C00.
- every frame 0x251130: node info (0x741, no-wait), then one batched send
  (0x730, no-wait) of the three 492-byte records of the frame: on socket 2
  (broadcast) until a peer is known, on socket 1 after.
- receive thread: recvfrom (0x72F) on socket 0 until a full first record
  arrives from another address, then connect(socket 1, that address) (0x72B);
  after that recv (0x72E) on socket 0. It is the only caller of recv and
  recvfrom, so it is the only thread that ever sleeps in the shim.

The node word the shim returns for 0x741 is the cabinet's index, so player
1's cabinet is i.LINK node 0 and player 2's node 1: the old relay's node
getter patch is not needed. LINK AS (which side a cabinet plays) is still the
cabinet's I/O switch: PCSX2x6's "Link as 2P" on player 2's emulator.
"""
import hashlib
import struct

from research.rrv.rrv_native import (A, ADDR, BIND, CONNECT, NODE, OK0, RECV, RECVFROM, SENDN,
                                     SOCKET, WAKE_CALLS, Revision, _a1_id, _words, jal)

SERIAL = 'nm00012'
ELF_DELTA = 0xFFF00  # TC3LOAD: VA = file offset + 0xFFF00

# nmILsock RPC ID -> shim operation. 0x725, 0x729, 0x72C, 0x72D and 0x738 are
# bound at init but never called; any call to them would fault the shim.
RPC_TC3 = ((0x76550724, OK0), (0x76550728, SOCKET), (0x7655072A, BIND), (0x7655072B, CONNECT),
           (0x7655072E, RECV), (0x7655072F, RECVFROM), (0x76550730, SENDN), (0x76550740, ADDR),
           (0x76550741, NODE))
ORDER = (0x76550724, 0x76550728, 0x7655072A, 0x7655072B, 0x76550730, 0x7655072E, 0x7655072F,
         0x76550740, 0x76550741)
SITES_JP = (0x207974, 0x207A00, 0x207A94, 0x207B24, 0x207C48, 0x207D58, 0x207EAC, 0x207F80, 0x208054)
LIBRARY_JP = (0x2073C0, 0x208080)   # nmILsockInit .. end of the node getter


def _sites(shift):
    return tuple((a + shift, rid) for a, rid in zip(SITES_JP, ORDER))


def _make(region, elf, shift, call_rpc, digest, gp, state, io_shift):
    return Revision('TC3 ' + region, elf, call_rpc, _sites(shift), 0,
                    (LIBRARY_JP[0] + shift, LIBRARY_JP[1] + shift, digest), game='tc3',
                    ids=RPC_TC3, started=(gp - 0x7458,), state=state, wake=WAKE_CALLS), io_shift


# Region, TC3LOAD sha256 (the files engines/system2x6_tc3.py names), library
# shift, sceSifCallRpc, library hash, gp, global link state, settings shift.
# gp-0x7458 is nmILsockInit's "initialized" word: zero until RPC 0x724 has
# returned, which is before any socket exists.
_BUILDS = [_make(*b) for b in (
    ('JP', '738827047343a17ff63e977310afd832af77b24a7aacd98e9f95c33d44bc6272', 0, 0x21E1C8,
     '5de3d53a466d64bab6bfa02719b5c453f3413d385930fcb5e62f024871cffc26', 0x37F1F0, 0x377F40, 0),
    ('EX', 'b025691a8bd275553a4a834daba5fa2af22dd37fddc64bb684f31f963f2dc7c7', 0x2C0, 0x21E488,
     '1b1b611ce2038b0a0edf3ef2ab770b7e3641a98d921c79a303fd9259fa538bb5', 0x381C70, 0x37A9C4, 0x2B00),
    ('US', '35c08b7a7a18b52963072d8bdbf00d5252ce5d80f817a8ca668872ba7e95986d', 0x220, 0x21E408,
     '6053520691d0a565987a058d032c84642be5c55c1f53bd17d34170c501862c06', 0x3810F0, 0x379E44, 0x1F00),
)]
# The running-game table (keyed like rrv_native.REVISIONS) and settings shifts.
REVISIONS = {rev.sha256: rev for rev, _ in _BUILDS}
_IO_SHIFT = {rev.name: io for rev, io in _BUILDS}

# TEST MODE settings, JP addresses (EX +0x2B00, US +0x1F00).
CABINET = 0x01923A36       # u16: 0 LINKED (factory default), 1 SINGLE
IO_BOARD = 0x01923BA8      # pointer to the I/O board input words
IO_TYPE = 0x01923BAC       # low byte: I/O board type
IO_INDEX = 0x01923BB0      # which input slot the cabinet reads


def scan(elf, delta=ELF_DELTA):
    """sceSifCallRpc and the nine nmILsock calls into it, from a TC3LOAD image.

    The wrapper loads each ID with lui v0,0x7655 / ori a1,v0,ID; bind and call
    take the same IDs, and bind has the lower address (it runs first)."""
    W = _words(elf)
    ids = dict(RPC_TC3)
    targets = {}
    for i, w in enumerate(W):
        if (w >> 26) == 3:
            rid = _ori_id(W, i)
            if rid in ids:
                targets.setdefault((w & 0x3FFFFFF) << 2, set()).add(rid)
    full = sorted(t for t, s in targets.items() if len(s) >= len(ids))
    if len(full) != 2:
        raise ValueError('nmILsock RPC calls not found')
    call = full[1]
    sites = []
    for i, w in enumerate(W):
        if w == jal(call):
            rid = _ori_id(W, i)
            if rid in ids:
                sites.append((i * 4 + delta, rid))
    return call, tuple(sites)


def _ori_id(W, i, back=16):
    """RPC ID in a1 from lui rX,hi / ori a1,rX,lo before instruction i, or None."""
    for j in range(i - 1, max(0, i - back), -1):
        x = W[j]
        if (x >> 26) == 0xD and ((x >> 16) & 31) == 5:
            rs = (x >> 21) & 31
            for k in range(j - 1, max(0, j - 12), -1):
                y = W[k]
                if (y >> 26) == 0xF and ((y >> 16) & 31) == rs:
                    return ((y & 0xFFFF) << 16) | (x & 0xFFFF)
            return None
    return _a1_id(W, i, back)


def library_digest(elf, rev):
    lo, hi, _ = rev.code
    return hashlib.sha256(elf[lo - ELF_DELTA:hi - ELF_DELTA]).hexdigest()


def settings(p, rev):
    """(LINK AS 1 or 2, CABINET LINKED?) as the running game sees them, or None
    while its I/O board is not up yet. Read-only; for a hint to the player."""
    s = _IO_SHIFT[rev.name]
    base, kind, index = p.words((A + IO_BOARD + s, A + IO_TYPE + s, A + IO_INDEX + s))
    cab = p.words((A + ((CABINET + s) & ~3),))[0]
    linked = ((cab >> (8 * ((CABINET + s) & 3))) & 0xFFFF) == 0
    kind &= 0xFF
    if kind not in (1, 2, 3) or not 0x00100000 <= base < 0x02000000 or index > 16:
        return None
    addr = base + index * 8 + 0x12
    word = p.words((A + (addr & ~3),))[0] >> (8 * (addr & 3)) & 0xFFFF
    bit = 6 if kind == 1 else 7
    return 1 + ((word >> bit) & 1), linked
