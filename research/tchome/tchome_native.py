"""Native i.LINK link for retail PS2 Time Crisis II and Time Crisis 3 (USA), non-blocking.

Both discs link over i.LINK through the same Namco nmILsock wrapper as arcade
TC3 (research/tc3/tc3_native.py) on top of Sony's ILSOCK IOP server: nine
sceSifCallRpc sites, one RPC ID each (0x76550724..0x76550741), in the same
order and with the same buffer layouts. On stock PCSX2 the IOP never delivers
a datagram, so the shared shim (research/rrv/ilsock_shim.S) answers every
socket call inside the game and the host router only moves datagrams.

What the games do with their sockets (TC2 addresses, TC3 in brackets):

- boot 0x100368 [0x140610] calls link init 0x215190 [0x2388D0] once, after
  the other subsystems: nmILsockInit (binds the servers, then RPC 0x724 and
  sets its "initialized" word gp-0x2238 [gp-0x6FEC]), local address (0x740),
  three sockets (0x728) and binds (0x72A) in 0x214FE8 [0x2386C0], then the
  receive thread 0x214D70 [0x238400].
- every frame 0x2152C8 [0x2389A0]: node info (0x741, no-wait; the node is
  reply word 0 & 0x3F), then the batched no-wait send (0x730) in 0x215558
  [0x238C90].
- receive thread: recvfrom (0x72F) until a peer is heard, connect (0x72B),
  then recv (0x72E). It is the only caller of recv and recvfrom.
- terminate (0x725) and the other wrapper entries (close 0x729, blocking
  send 0x72C, sendto 0x72D, 0x738) have no callers.

The shim returns the cabinet index as the node, so the first port is node 0
(player 1) and the second node 1 (player 2): the relay's node getter patch
(protocols/tc2.u.protocol, tc3.u.protocol) is not used, and nothing here reads
a .protocol file. Wake mode is WAKE_CALLS (no BIOS alarms), as for arcade TC3:
the main thread's per-frame node and send calls signal the receiver.
"""
from research.rrv.rrv_native import WAKE_CALLS, Revision
from research.tc3.tc3_native import RPC_TC3, ORDER, scan as _scan

# PINE game IDs as PCSX2 reports them (lower case).
SERIAL_TC2 = 'slus-20219'
SERIAL_TC3 = 'slus-20645'

def _rev(name, game, elf, call_rpc, sites, span, digest, started, state):
    return Revision(name, elf, call_rpc, tuple(zip(sites, ORDER)), 0, (span[0], span[1], digest),
                    game=game, ids=RPC_TC3, started=(started,), state=state, wake=WAKE_CALLS)

# Pinned from scan() on the disc ELFs (tests re-derive them with TCHOME_ELFS).
# Span: nmILsockInit .. end of the node getter (andi v0,v0,0x3F; jr ra).
TC2_US = _rev('TC2 USA', 'tc2', '4083da84f2b5f02fde91771a1f5a5cef676ca4c2da663581049b4f33cd53f899', 0x2C9128,
              (0x2AAA2C, 0x2AAB38, 0x2AAC0C, 0x2AAC94, 0x2AAFA0, 0x2AB154, 0x2AB288, 0x2AB35C, 0x2AB424),
              (0x2AA4F8, 0x2AB458), '49a830098d83b4a867bfd6a3abd865916008bd1380a591b139bb16e02404a49a',
              0x484270 - 0x2238, 0x019C8BF8)
TC3_US = _rev('TC3 USA', 'tc3ps2', '0ca01ce87668c84acbc012262435e6f7a4d722418d690647dc834409916beb83', 0x25DF48,
              (0x1D0980, 0x1D0A24, 0x1D0AD4, 0x1D0B84, 0x1D0CD8, 0x1D0DDC, 0x1D0F38, 0x1D1034, 0x1D1118),
              (0x1D0440, 0x1D1150), '0c1d79fcec009ff0aab3d20b320acdd556a749cae94c1aa4a564c80589be7eae',
              0x4420F0 - 0x6FEC, 0x0043B3B4)

# One table per game (keyed like rrv_native.REVISIONS).
TC2 = {TC2_US.sha256: TC2_US}
TC3 = {TC3_US.sha256: TC3_US}

def program(elf):
    """(VA of the first loadable byte, file offset) of a disc ELF."""
    import struct
    phoff = struct.unpack_from('<I', elf, 0x1C)[0]
    _, off, va = struct.unpack_from('<III', elf, phoff)
    return va, off

def scan(elf):
    va, off = program(elf)
    return _scan(elf, va - off)
