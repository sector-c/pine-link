# SPDX-License-Identifier: GPL-3.0-only
"""Read-only authenticated Cobra EX/JP 0x53 staging-buffer recovery.

No guest opcode modifications, no emulator modifications. The 69-byte source
is located by revision-specific original MIPS instructions; all output bytes originate
from guest RAM and the standard Sanwa frame envelope. Fail closed on ambiguity.
"""
from . import stock_uart_bridge_probe as b

STAGING_SOURCE = 0x00CF6270  # EX
WRITE_HEADER = bytes.fromhex('024e53000000303130')
WRITE_BODY_SIZE = 69
WRITE_TOTAL_SIZE = 80
CODE = {
    0x002eb250: 0x2402004e,
    0x002eb25c: 0x24020053,
    0x002eb280: 0x24020030,
    0x002eb28c: 0x24020031,
    0x002eb298: 0x24020030,
    0x002eb2ac: 0x24060045,
    0x002eb2b0: 0x0c0619ae,
    0x002eb2c8: 0x2484d570,
    0x002eb2cc: 0x0c0bb464,
}

# Independently observed CBR1 original MIPS words, not assumed EX relocation.
# JP code is +0x180; the original EE write-frame destination is +0x200.
JP_CODE = {0x002eb3d0:0x2402004e, 0x002eb3dc:0x24020053,
           0x002eb400:0x24020030, 0x002eb40c:0x24020031,
           0x002eb418:0x24020030, 0x002eb42c:0x24060045,
           0x002eb430:0x0c0619fe, 0x002eb448:0x2484d770,
           0x002eb44c:0x0c0bb4c4}
# The JP staging source is guarded by exact code, packet header, CRC and
# agreement with the torn frame. Never write from an unverified source.
REVISION_LAYOUT = {'cobra.ex': (CODE, STAGING_SOURCE),
                   'cobra.jp': (JP_CODE, 0x00CF6470)}

def make_frame_from_guest(header, data):
    if header != WRITE_HEADER or len(data) != WRITE_BODY_SIZE:
        return None
    frame = bytearray(header + data + b'\x03\x00')
    crc=0
    for byte in frame[1:-1]:crc ^= byte
    frame[-1]=crc
    return bytes(frame)

def recover_frame(peer, torn, *, profile_id="cobra.ex"):
    if len(torn) != WRITE_TOTAL_SIZE or torn[:9] != WRITE_HEADER or torn[-2:] != b'\x03\x85':
        return None
    layout = REVISION_LAYOUT.get(profile_id)
    if layout is None:
        return None
    code, source = layout
    actual = peer.words(code)
    if dict(zip(code,actual)) != code:
        return None
    body = peer.block(source,72)[:WRITE_BODY_SIZE]
    frame=make_frame_from_guest(torn[:9],body)
    if frame is None or not b._packet_ok(frame) or frame[-2:]!=torn[-2:]:
        return None
    mismatches=[i for i,(observed,staged) in enumerate(zip(torn,frame)) if observed!=staged]
    if not mismatches or len(mismatches)>2 or any(i<9 or i>=78 for i in mismatches):
        return None
    return frame, mismatches
