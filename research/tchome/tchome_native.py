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
from dataclasses import dataclass
import struct
import time
from pathlib import Path

from research.rrv import rrv_native as rn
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


# ------------------------------------------------- hooking at the main menu
#
# Once a game has run its link setup (PiNE.LINK started after the game reached
# its title or menus), its three sockets were made on the IOP and its receive
# thread sleeps inside an IOP recvfrom that never completes on stock PCSX2.
# install_late() writes the shim region as at boot, plus late_restart.S after
# the receive ring, and points the per-frame node call at that stub. The next
# frame the main thread stops the sleeping receive thread and re-runs the
# game's own socket setup and thread start, now answered by the shim; then the
# host points the node call at the shim like the other eight. On the PS2
# discs the LINK option stays greyed until a peer is heard, so a hook any time
# before a linked game starts is enough.

@dataclass(frozen=True)
class Late:
    thread: int     # receive thread id word
    connected: int  # receive thread's "peer known" flag (must still be zero)
    sockets: int    # the game's socket setup (three sockets, bind, connect)
    start: int      # the game's receive thread create + start

# From the disc ELFs: link init TC2 0x215190 [TC3 0x2388D0] calls the socket
# setup, then the thread start; the receive thread 0x214D70 [0x238400] tests
# the connected flag before each receive.
LATE = {TC2_US.name: Late(0x484270 - 0x27D0, 0x484270 - 0x1B30, 0x214FE8, 0x214F38),
        TC3_US.name: Late(0x4420F0 - 0x6CD0, 0x4420F0 - 0x6D00, 0x2386C0, 0x238630)}

STUB = 0x5600            # late_restart.S, after the receive ring
STUB_STATE = 0x5700      # 1 requested, 3 running, 2 done
STUB_DATA = 0x5704       # thread id word, socket setup, thread start
STUB_RESULTS = 0x5710    # TerminateThread, DeleteThread results
REQUESTED, DONE = 1, 2
RESTART_SECONDS = 3.0


def stub_code():
    return bytes.fromhex((Path(__file__).parent / 'late_restart.hex').read_text(encoding='ascii').strip())


def late_image(rev, node, late):
    img = bytearray(rn.region_image(rev.rpc, node=node, wake=rev.wake))
    code = stub_code()
    if len(code) > STUB_STATE - STUB or len(img) != rn.REGION_BYTES:
        raise ValueError('late stub does not fit')
    img[STUB:STUB + len(code)] = code
    struct.pack_into('<4I', img, STUB_STATE, REQUESTED, late.thread, late.sockets, late.start)
    return bytes(img)


def node_site(rev):
    return next(va for va, rid in rev.sites if rev.rpc[rid] == rn.NODE)


def late_ready(p, rev, late):
    """The game finished its link setup and no peer was heard: (True, '') or (False, why)."""
    tid, connected = p.words((rn.A + late.thread, rn.A + late.connected))
    if not 0 < tid < 0x100:
        return False, 'receive thread not started yet'
    if connected:
        return False, 'the game is already linked'
    return True, ''


def install_late(p, rev, node, late, *, check=lambda: None, clock=time.monotonic, sleep=time.sleep):
    """Hook a game that already ran its link setup. Returns an attached Cabinet."""
    def cold_check():
        check()
        if not rn.code_matches(p, rev):
            raise rn.AttachFailed(2, 'original library code changed')
        ok, why = late_ready(p, rev, late)
        if not ok:
            raise rn.AttachFailed(1, why)
    cold_check()
    image = late_image(rev, node, late)
    n = len(image) // 4
    want = struct.unpack('<%dI' % n, image)
    have = struct.unpack('<%dI' % n, rn._read(p, rn.REGION, len(image)))
    if (any(have) or any(rn._read(p, rn.REGION - rn.REGION_MARGIN, rn.REGION_MARGIN))
            or any(rn._read(p, rn.REGION + rn.REGION_BYTES, rn.REGION_MARGIN))):
        raise rn.AttachFailed(3, 'shim region or margin is in use')
    writes = [(rn.A + rn.REGION + 4 * i, w) for i, w in enumerate(want) if i and w]
    for off in range(0, len(writes), 1024):
        check()
        p.write_words(writes[off:off + 1024])
    check()
    p.write_words([(rn.A + rn.REGION, want[0])])  # magic last
    if rn._read(p, rn.REGION, len(image)) != image:
        raise rn.AttachFailed(3, 'shim region did not read back')
    cold_check()
    node_va = node_site(rev)
    # Node call last: the stub must find every other call already on the shim.
    p.write_words([(rn.A + va, rn.jal(rn.ENTRY)) for va, _ in rev.sites if va != node_va])
    p.write_words([(rn.A + node_va, rn.jal(rn.REGION + STUB))])
    check()
    deadline = clock() + RESTART_SECONDS
    while True:
        state = p.words((rn.A + rn.REGION + STUB_STATE,))[0]
        if state == DONE:
            break
        if clock() >= deadline:
            # A paused or stalled game: the stub stays armed and finishes the
            # restart on its next frame, but this attempt cannot verify it.
            raise rn.AttachFailed(2, 'receive thread restart did not run (state %d)' % state)
        sleep(.01)
    p.write_words([(rn.A + node_va, rn.jal(rn.ENTRY))])
    check()
    if not rn.hooked_code_matches(p, rev):
        raise rn.AttachFailed(2, 'call sites did not read back')
    terminated, deleted = p.words((rn.A + rn.REGION + STUB_RESULTS, rn.A + rn.REGION + STUB_RESULTS + 4))
    if terminated & 0x80000000 or deleted & 0x80000000:
        raise rn.AttachFailed(2, 'old receive thread was not stopped (%d, %d)'
                              % (struct.unpack('<i', struct.pack('<I', terminated))[0],
                                 struct.unpack('<i', struct.pack('<I', deleted))[0]))
    cab = rn.Cabinet(p, node, rn.region_image(rev.rpc, node=node, wake=rev.wake))
    cab.attach()
    return cab
