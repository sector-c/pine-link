"""Read-only scan for PS2SDK's InitializeUserMemory call in a live PCSX2 EE kernel.

Example: python research/gt3/live_kernel_memclear_audit.py --port 28011 --out kernel.json
Or: --socket /run/user/1000/pcsx2.sock
Does not write to emulated RAM or trace execution.
"""
import argparse
import json
from pathlib import Path
import socket
import struct
import time

START = 0x80001000
END = 0x80080000


def recvall(sock, size):
    data = b""
    while len(data) < size:
        part = sock.recv(size - len(data))
        if not part:
            raise ConnectionError("PINE disconnected")
        data += part
    return data


def read32(sock, address):
    command = b"\x02" + struct.pack("<I", address)
    sock.sendall(struct.pack("<I", len(command) + 4) + command)
    packet_size = struct.unpack("<I", recvall(sock, 4))[0]
    if packet_size != 9:
        raise ValueError(f"unexpected PINE packet length {packet_size}")
    reply = recvall(sock, 5)
    if reply[0] != 0:
        raise ValueError(f"PINE Read32 failed at 0x{address:08X}")
    return struct.unpack("<I", reply[1:])[0]


def is_memory_clear_call(words):
    return (len(words) == 3 and words[0] == 0x3C040008 and
            (words[1] & 0xFC000000) == 0x0C000000 and
            words[2] == 0x34842000)


def scan(sock, start=START, end=END):
    if start & 3 or end & 3 or start >= end:
        raise ValueError("unaligned or empty scan range")
    tail = []
    matches = []
    for address in range(start, end, 4):
        tail.append((address, read32(sock, address)))
        if len(tail) > 3:
            tail.pop(0)
        if is_memory_clear_call([word for _, word in tail]):
            matches.append({
                "callsite": f"0x{tail[0][0]:08X}",
                "words": [f"0x{word:08X}" for _, word in tail],
                "jal_target_low_28": f"0x{(tail[1][1] & 0x03FFFFFF) << 2:08X}",
                "clear_start": "0x00082000",
            })
    return {"words_read": (end - start) // 4, "matches": matches}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket", help="PCSX2 Unix-domain PINE socket")
    parser.add_argument("--port", type=int, default=28011)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("refusing to overwrite an existing report")
    sock = socket.socket(socket.AF_UNIX if args.socket else socket.AF_INET)
    try:
        sock.settimeout(5)
        sock.connect(args.socket if args.socket else ("127.0.0.1", args.port))
        started = time.monotonic()
        result = scan(sock)
        result["elapsed_s"] = round(time.monotonic() - started, 3)
        result["range"] = [f"0x{START:08X}", f"0x{END:08X}"]
        result["limitation"] = "A matching kernel call site does not prove that it executes during the observed clear."
    finally:
        sock.close()
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
