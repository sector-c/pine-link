"""Research-only post-CORE i.LINK marker shim for GT3 USA v1.10.

Companion to experimental_boot_reservation.py. Writes 12 guest instructions only
after strict live-memory preflight and an explicit --install flag. NEVER called
by normal PiNE.LINK. Readback does not establish dynarec/JIT execution.
"""
import argparse
import json
import socket
import struct
from pathlib import Path

BASE = 0x004B2C10
MARKER = 0x004BAC00
EXPECTED = {
    0x003531D0: 0x004BAC0C,  # modified heap_start
    0x003531C8: 0x004BAC10,  # initialized heap base
    0x003531CC: 0x01A453F0,  # initialized heap size
    0x001152CC: 0x0C12CB04,  # dormant i.LINK JAL set at cold boot
    0x001152D0: 0x0200202D,  # original delay slot: move a0,s0
    0x00100008: 0x3C020035,  # original CORE entry signature
}
# Calling convention: a0 supplied by original JAL delay slot. Restore RA
# across call to original ArcadeControl::runILink. No callee-saved registers
# are touched by this shim.
SHIM_WORDS = (
    0x27BDFFE0,  # addiu sp,sp,-32
    0xFFBF0010,  # sd ra,16(sp)
    0x3C08004B,  # lui t0,0x004B
    0x3508AC00,  # ori t0,t0,0xAC00
    0x3C09DEAD,  # lui t1,0xDEAD
    0x3529BEEF,  # ori t1,t1,0xBEEF
    0xAD090000,  # sw t1,0(t0), marker
    0x0C0453F0,  # jal original runILink 0x00114FC0
    0x00000000,  # nop
    0xDFBF0010,  # ld ra,16(sp)
    0x03E00008,  # jr ra
    0x27BD0020,  # addiu sp,sp,32 (delay slot)
)


def _packet(sock, command):
    sock.sendall(struct.pack("<I", len(command)+4)+command)

    def exact(count):
        out = b""
        while len(out) != count:
            part = sock.recv(count-len(out))
            if not part:
                raise EOFError("PINE disconnected")
            out += part
        return out

    size = struct.unpack("<I", exact(4))[0]
    if size < 5 or size > 1024:
        raise ValueError("bad PINE reply length")
    return exact(size - 4)


def read32(sock, addr):
    reply = _packet(sock, b"\x02" + struct.pack("<I", addr))
    if len(reply) != 5 or reply[0] != 0:
        raise ValueError("PINE Read32 failed")
    return struct.unpack_from("<I", reply, 1)[0]


def write32(sock, addr, value):
    reply = _packet(sock, b"\x06" + struct.pack("<II", addr, value))
    if reply != b"\x00":
        raise ValueError(f"PINE Write32 failed at {addr:#x}")


def inspect(sock):
    return {f"0x{a:08X}": f"0x{read32(sock, a):08X}" for a in EXPECTED}


def install(sock):
    actual = {a: read32(sock, a) for a in EXPECTED}
    if actual != EXPECTED:
        raise ValueError("wrong CORE/boot/heap epoch; refusing to install")
    current = [read32(sock, BASE + i*4) for i in range(len(SHIM_WORDS))]
    if any(current) or read32(sock, MARKER) != 0:
        raise ValueError("reserved region not empty, refusing overwrite")
    for i, word in enumerate(SHIM_WORDS):
        addr = BASE + i*4
        write32(sock, addr, word)
        if read32(sock, addr) != word:
            raise ValueError(f"readback mismatch at {addr:#x}")
    return {
        "installed_bytes": 4*len(SHIM_WORDS),
        "guest_address": f"0x{BASE:08X}",
        "marker": f"0x{MARKER:08X}",
        "all_words_match": [read32(sock, BASE+i*4) for i in range(len(SHIM_WORDS))] == list(SHIM_WORDS),
        "execution_confirmed": False,
        "limitation": "PINE Read32 confirms RAM bytes only, not JIT compilation or execution",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--socket", type=Path, required=True)
    p.add_argument("--install", action="store_true",
                   help="perform writes in a disposable research emulator ONLY")
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(4)
        sock.connect(str(args.socket))
        result = install(sock) if args.install else {"preflight": inspect(sock),
                                                      "marker": f"0x{read32(sock, MARKER):08X}"}
    output = json.dumps(result, indent=2) + "\n"
    print(output, end="")
    if args.out:
        args.out.write_text(output, encoding="utf8")


if __name__ == "__main__":
    main()
