"""GT3 USA v1.10: audit CORE global heap using original unmodified bytes.

This tool does not modify a game image or running memory.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

BASE = 0x00100000
LINKER_END = 0x004B2C0C
HEAP_TOP = 0x01F00000
CHECKS = {
    "heap_base": (0x003531C8, 0x00000000),
    "heap_size": (0x003531CC, 0x00000000),
    "heap_start": (0x003531D0, LINKER_END),
    "heap_limit": (0x003531D4, HEAP_TOP),
    "heap_init_once": (0x0026C228, 0x27BDFFC0),
    "heap_init_memset_call": (0x0026C270, 0x0C09F6CE),
    "heap_init_assign_call": (0x0026C284, 0x0C09AA7C),
    "malloc": (0x0026C3A8, 0x27BDFFE0),
    "malloc_init_call": (0x0026C3B4, 0x0C09B08A),
    "malloc_allocate_call": (0x0026C3C8, 0x0C09AA9A),
    "free": (0x0026C380, 0x27BDFFF0),
    "memalign": (0x0026C428, 0x27BDFFD0),
    "arcade_ilink_dispatch": (0x001152CC, 0x0C0453F0),
}


def audit_bytes(core):
    observed = {}
    errors = []
    for name, (address, expected) in CHECKS.items():
        off = address - BASE
        if off < 0 or off + 4 > len(core):
            errors.append(f"{name}: out of range")
            continue
        actual = struct.unpack_from("<I", core, off)[0]
        observed[name] = {
            "address": f"0x{address:08X}",
            "expected": f"0x{expected:08X}",
            "actual": f"0x{actual:08X}",
            "match": actual == expected,
        }
        if actual != expected:
            errors.append(f"{name}: expected 0x{expected:08X}, got 0x{actual:08X}")
    heap_base = (LINKER_END + 15) & ~15
    return {
        "sha256": hashlib.sha256(core).hexdigest(),
        "bytes": len(core),
        "heap_base": f"0x{heap_base:08X}",
        "heap_limit_exclusive": f"0x{HEAP_TOP:08X}",
        "heap_size_bytes": HEAP_TOP - heap_base,
        "checks": observed,
        "errors": errors,
        "limitation": "Static binary signatures do not prove runtime allocator ownership.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("decoded_core", type=Path)
    args = parser.parse_args()
    result = audit_bytes(args.decoded_core.read_bytes())
    print(json.dumps(result, indent=2))
    if result["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
