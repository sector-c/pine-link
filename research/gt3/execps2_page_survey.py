"""Read-only PINE survey of high EE memory during the GT3 boot-to-CORE transition.

Launch PCSX2 independently. The script NEVER writes emulated memory.
This samples one word per address; it cannot demonstrate allocator ownership.
"""
import argparse
import json
import socket
import struct
import time
from pathlib import Path

BOOT_ENTRY = 0x01000008
CORE_ENTRY = 0x00100008
BOOT_SIG = bytes.fromhex("0401023c")
CORE_SIG = bytes.fromhex("3500023c")
ADDRESSES = sorted(set(
    [BOOT_ENTRY, 0x01016F70, 0x01041F00, CORE_ENTRY, 0x001152CC]
    + list(range(0x01000000, 0x01200000, 0x8000))
    + list(range(0x01200000, 0x02000000, 0x40000))
))


def recvall(sock, length):
    data = b""
    while len(data) < length:
        part = sock.recv(length - len(data))
        if not part:
            raise ConnectionError("PINE closed connection")
        data += part
    return data


def read32(sock, address):
    payload = b"\x02" + struct.pack("<I", address)
    sock.sendall(struct.pack("<I", len(payload) + 4) + payload)
    size = struct.unpack("<I", recvall(sock, 4))[0]
    if size != 9:
        raise ValueError("invalid PINE Read32 reply size")
    reply = recvall(sock, size - 4)
    if reply[0] != 0:
        raise ValueError("PINE Read32 failure")
    return reply[1:]


def stage_for(boot, core):
    if boot == BOOT_SIG and core != CORE_SIG:
        return "boot_only"
    if boot == BOOT_SIG and core == CORE_SIG:
        return "both_loaded"
    if boot == b"\x00" * 4 and core == CORE_SIG:
        return "boot_cleared"
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--socket", default=None, help="PCSX2 Unix-domain PINE socket")
    ap.add_argument("--port", type=int, default=28011, help="PCSX2 TCP PINE port")
    ap.add_argument("--seconds", type=float, default=20)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if args.out.exists():
        ap.error("refusing to overwrite existing output")
    report = {
        "sampling": "Read32-only, 32KiB and 256KiB strides; no writes",
        "addresses": len(ADDRESSES),
        "stages": {},
    }
    started = time.monotonic()
    while time.monotonic() - started < args.seconds and len(report["stages"]) < 3:
        try:
            if args.socket:
                sock = socket.socket(socket.AF_UNIX)
                sock.settimeout(1)
                sock.connect(args.socket)
            else:
                sock = socket.create_connection(("127.0.0.1", args.port), 1)
            with sock:
                boot = read32(sock, BOOT_ENTRY)
                core = read32(sock, CORE_ENTRY)
                stage = stage_for(boot, core)
                if stage and stage not in report["stages"]:
                    values = {f"0x{address:08x}": read32(sock, address).hex()
                              for address in ADDRESSES}
                    report["stages"][stage] = {
                        "elapsed_s": round(time.monotonic() - started, 3),
                        "values": values,
                    }
        except (OSError, ValueError):
            pass
        time.sleep(0.08)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"addresses": len(ADDRESSES), "stages": list(report["stages"])}))


if __name__ == "__main__":
    main()
