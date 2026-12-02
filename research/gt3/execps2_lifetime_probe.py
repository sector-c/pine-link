"""Read-only PCSX2 PINE probe for GT3 bootloader/CORE memory lifetime.

Example:
 python research/gt3/execps2_lifetime_probe.py --boot PBPX_955.03 \
   --core GT3-EE-original.bin --seconds 15 --out lifecycle.json

Start PCSX2 separately, with PINE enabled. The script does not launch
PCSX2, write game RAM, or assert allocator ownership.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import struct
import time

BOOT_BASE = 0x01000000
CORE_BASE = 0x00100000
BOOT_FILE_OFFSET = 0x1000
ADDRESSES = {
    "boot_entry": 0x01000008,
    "boot_exec_wrapper": 0x01016F70,
    "core_entry": 0x00100008,
    "core_ilink_dispatch": 0x001152CC,
}


def receive_exact(sock, count):
    data = bytearray()
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            raise ConnectionError("PINE connection closed")
        data.extend(chunk)
    return bytes(data)


def read32(sock, addr):
    command = bytes([2]) + struct.pack("<I", addr)
    sock.sendall(struct.pack("<I", len(command) + 4) + command)
    size = struct.unpack("<I", receive_exact(sock, 4))[0]
    if size != 9:
        raise ValueError(f"unexpected PINE Read32 response length {size}")
    result = receive_exact(sock, 5)
    if result[0] != 0:
        raise ValueError(f"PINE Read32 failed at 0x{addr:08X}")
    return result[1:]


def connect(path=None, port=28011):
    if os.name != "nt":
        paths = [path] if path else [
            os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/run/user/" + str(os.getuid())), "pcsx2.sock"),
            "/tmp/pcsx2.sock",
        ]
        for candidate in paths:
            try:
                client = socket.socket(socket.AF_UNIX)
                client.settimeout(2)
                client.connect(candidate)
                return client
            except OSError:
                client.close()
    return socket.create_connection(("127.0.0.1", port), timeout=2)


def expected_bytes(boot, core):
    return {
        "boot_entry": boot[BOOT_FILE_OFFSET + 8:BOOT_FILE_OFFSET + 12],
        "boot_exec_wrapper": boot[BOOT_FILE_OFFSET + 0x16F70:BOOT_FILE_OFFSET + 0x16F74],
        "core_entry": core[8:12],
        "core_ilink_dispatch": core[0x152CC:0x152D0],
    }


def observe(sock, expected):
    result = {}
    for name, address in ADDRESSES.items():
        try:
            data = read32(sock, address)
            result[name] = {"bytes_le": data.hex(), "matches_original": data == expected[name]}
        except (OSError, ValueError) as exc:
            result[name] = {"error": str(exc)}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boot", type=Path, required=True)
    parser.add_argument("--core", type=Path, required=True, help="decoded unmodified CORE.GT3 EE image")
    parser.add_argument("--seconds", type=float, default=15)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--socket", type=str, default=None)
    parser.add_argument("--port", type=int, default=28011)
    args = parser.parse_args()
    boot, core = args.boot.read_bytes(), args.core.read_bytes()
    if boot[:4] != b"\\x7fELF":
        raise ValueError("boot must be an ELF")
    expected = expected_bytes(boot, core)
    if not all(len(data) == 4 for data in expected.values()):
        raise ValueError("boot/core file too short")
    report = {
        "boot_sha256": hashlib.sha256(boot).hexdigest(),
        "core_sha256": hashlib.sha256(core).hexdigest(),
        "samples": [],
        "limitation": "Readback shows memory contents, not allocator ownership or executed-instruction coherence.",
    }
    with connect(args.socket, args.port) as sock:
        started = time.monotonic()
        last = None
        while time.monotonic() - started < args.seconds:
            sampled = observe(sock, expected)
            fingerprint = json.dumps(sampled, sort_keys=True)
            if fingerprint != last:
                report["samples"].append({"elapsed_s": round(time.monotonic() - started, 3), "values": sampled})
                last = fingerprint
            time.sleep(0.2)
    if args.out.exists():
        raise FileExistsError("refusing to overwrite an existing observation")
    args.out.write_text(json.dumps(report, indent=2) + "\\n", encoding="utf-8")


if __name__ == "__main__":
    main()
