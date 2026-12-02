"""Read-only GT3 USA v1.10 global heap allocation-chain audit via PCSX2 PINE.

Start an unmodified game in PCSX2 and run e.g.:
  python research/gt3/global_heap_chain_probe.py --socket /run/user/1000/pcsx2.sock --seconds 20 --out heap.json
or use --port 28011 for a TCP PINE service.

This tool never writes EE memory. Polling a live allocator is not atomic, and
unchanged allocations do not establish ownership by a new adapter.
"""
import argparse
import hashlib
import json
from pathlib import Path
import socket
import struct
import time

OBJ = 0x004A9EC0
START = 0x004B2C10
END = 0x01F00000
VPTR = 0x00346098
ALLOCATED = 0xFFFFFFFF


def receive(sock, count):
    out = b""
    while len(out) < count:
        data = sock.recv(count - len(out))
        if not data:
            raise EOFError("PINE disconnected")
        out += data
    return out


def read32(sock, address):
    command = bytes([2]) + struct.pack("<I", address)
    sock.sendall(struct.pack("<I", len(command) + 4) + command)
    packet = struct.unpack("<I", receive(sock, 4))[0]
    if packet != 9:
        raise ValueError("unexpected PINE reply size")
    data = receive(sock, 5)
    if data[0] != 0:
        raise ValueError("PINE Read32 error")
    return struct.unpack("<I", data[1:])[0]


def inspect_chain(read, cap=20000):
    before = [read(OBJ + 4 * i) for i in range(6)]
    first, end, head, freelist, fit, vptr = before
    if first != START or end != END or vptr != VPTR:
        return {"initialized": False, "object": [hex(x) for x in before]}
    cur, prev, seen = head, 0, set()
    allocated, free = [], []
    errors = []
    while START <= cur < END and len(seen) < cap:
        if cur in seen:
            errors.append("cycle in address chain")
            break
        seen.add(cur)
        p, nxt, prev_free, next_free = [read(cur + 4 * i) for i in range(4)]
        if p != prev:
            errors.append(f"bad previous block pointer at {cur:#x}")
            break
        if not cur < nxt <= END or nxt % 16:
            errors.append(f"invalid next block pointer at {cur:#x}")
            break
        if prev_free == ALLOCATED and next_free == ALLOCATED:
            allocated.append((cur + 16, nxt - cur - 16))
        elif prev_free != ALLOCATED and next_free != ALLOCATED:
            free.append((cur + 16, nxt - cur - 16))
        else:
            errors.append(f"inconsistent free marker at {cur:#x}")
            break
        prev, cur = cur, nxt
    if len(seen) == cap:
        errors.append("block limit reached")
    if cur != END:
        errors.append("address chain did not reach heap end")
    after = [read(OBJ + 4 * i) for i in range(6)]
    if after != before:
        errors.append("allocator object changed during non-atomic sampling")
    canonical = [[address, read(address + 4), read(address + 8), read(address + 12)]
                 for address in sorted(seen)]
    chain_fingerprint = hashlib.sha256(json.dumps(canonical, separators=(",", ":")).encode("ascii")).hexdigest()
    return {
        "initialized": True,
        "chain_sha256": chain_fingerprint,
        "object": [hex(x) for x in before],
        "blocks": len(seen),
        "allocated_count": len(allocated),
        "free_count": len(free),
        "allocated_first_32": [[hex(p), n] for p, n in allocated[:32]],
        "free_first_32": [[hex(p), n] for p, n in free[:32]],
        "errors": errors,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    connection = parser.add_mutually_exclusive_group(required=True)
    connection.add_argument("--socket")
    connection.add_argument("--port", type=int)
    parser.add_argument("--seconds", type=float, default=30)
    parser.add_argument("--interval", type=float, default=3)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("refusing to overwrite existing report")
    started, samples = time.monotonic(), []
    while time.monotonic() - started < args.seconds:
        try:
            with socket.socket(socket.AF_UNIX if args.socket else socket.AF_INET) as conn:
                conn.settimeout(3)
                conn.connect(args.socket if args.socket else ("127.0.0.1", args.port))
                snapshot = inspect_chain(lambda address: read32(conn, address))
            snapshot["elapsed_s"] = round(time.monotonic() - started, 3)
            samples.append(snapshot)
            print(json.dumps({k: v for k, v in snapshot.items()
                              if k not in ("allocated_first_32", "free_first_32")}), flush=True)
        except (OSError, EOFError, ValueError) as exc:
            samples.append({"error": str(exc), "elapsed_s": round(time.monotonic() - started, 3)})
        time.sleep(max(0.1, args.interval))
    args.out.write_text(json.dumps({
        "samples": samples,
        "limitations": "Read-only, non-atomic snapshots; no adapter allocations or executable tests performed.",
    }, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
