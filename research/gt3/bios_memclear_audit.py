"""Locate the standard EE user memory initialization call in an original BIOS image.

Read-only; reports matching source bytes, not evidence of execution.
Reference: PS2SDK sbv_patch_user_mem_clear, ee/sbv/src/patch_user_mem_clear.c.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path


def find_sites(blob: bytes):
    sites = []
    for offset in range(0, len(blob) - 11, 4):
        first, second, third = struct.unpack_from("<III", blob, offset)
        if first != 0x3C040008 or (second & 0xFC000000) != 0x0C000000 or third != 0x34842000:
            continue
        sites.append({
            "rom_offset": f"0x{offset:08X}",
            "instructions": [f"0x{word:08X}" for word in (first, second, third)],
            "jal_target_low_28": f"0x{(second & 0x03FFFFFF) << 2:08X}",
            "clear_start": "0x00082000",
        })
    return sites


def audit(path: Path):
    data = path.read_bytes()
    return {
        "bios_size": len(data),
        "bios_sha256": hashlib.sha256(data).hexdigest(),
        "matched_sites": find_sites(data),
        "limitation": "BIOS ROM signatures do not prove runtime execution or memory ownership.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bios", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.bios), indent=2))


if __name__ == "__main__":
    main()
