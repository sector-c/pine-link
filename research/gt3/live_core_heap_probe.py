"""Read-only PCSX2 PINE polling of GT3 CORE's global allocator state.

Launch PCSX2 and GT3 separately, then run:
  python research/gt3/live_core_heap_probe.py --socket /run/user/1000/pcsx2.sock --seconds 20 --out heap.json
Use --port 28011 for platforms exposing a TCP PINE port.
No RAM writes, no injection, no execution guarantee.
"""
import argparse
import json
from pathlib import Path
import socket
import struct
import time

ADDRESSES = {
    "boot_entry": 0x01000008,
    "core_entry": 0x00100008,
    "heap_base": 0x003531C8,
    "heap_size": 0x003531CC,
    "heap_start": 0x003531D0,
    "heap_limit": 0x003531D4,
    "heap_allocator_object": 0x004A9EC0,
    "arcade_ilink_dispatch": 0x001152CC,
}


def recv_exact(sock, length):
    result = b""
    while len(result) < length:
        chunk = sock.recv(length - len(result))
        if not chunk:
            raise EOFError("PINE disconnected")
        result += chunk
    return result


def read32(sock, address):
    payload = b"\x02" + struct.pack("<I", address)
    sock.sendall(struct.pack("<I", 4 + len(payload)) + payload)
    size = struct.unpack("<I", recv_exact(sock, 4))[0]
    if size != 9:
        raise ValueError("unexpected Read32 packet length")
    body = recv_exact(sock, 5)
    if body[0] != 0:
        raise ValueError("PINE Read32 failure")
    return struct.unpack("<I", body[1:])[0]


def observe(sock):
    return {name: f"0x{read32(sock, addr):08X}"
            for name, addr in ADDRESSES.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--socket")
    group.add_argument("--port", type=int)
    ap.add_argument("--seconds", type=float, default=20)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if args.out.exists():
        ap.error("refusing to overwrite existing report")
    started = time.monotonic()
    samples = []
    last = None
    while time.monotonic() - started < args.seconds:
        try:
            with socket.socket(socket.AF_UNIX if args.socket else socket.AF_INET) as sock:
                sock.settimeout(1)
                sock.connect(args.socket if args.socket else ("127.0.0.1", args.port))
                values = observe(sock)
            if values != last:
                samples.append({"elapsed_s": round(time.monotonic() - started, 3),
                                "values": values})
                last = values
        except (OSError, EOFError, ValueError):
            pass
        time.sleep(0.2)
    result = {
        "samples": samples,
        "limitation": "PINE readback shows data values, not actual allocator ownership, execution, or JIT cache coherence.",
    }
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Captured {len(samples)} transitions")


if __name__ == "__main__":
    main()
