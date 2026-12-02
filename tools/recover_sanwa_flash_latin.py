#!/usr/bin/env python3
"""Inspect the Latin bitmap bank in a locally supplied Sanwa flash dump.

This script distributes no ROM data. It requires the exact verified 1 MiB
MBM29F800BA.BIN, either directly or inside MBM29F800BA.zip.
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import zipfile

FLASH_MEMBER = "MBM29F800BA.BIN"
FLASH_SIZE = 1_048_576
EXPECTED_SHA256 = "98517b360b4dc75e25dcfe755a587ae128c8ac1d50410f22b2718154c2ea33a3"
CELL_SIZE = 128
BANKS = (
    ("digits", "0123456789", 0x0590),
    ("uppercase", "ABCDEFGHIJKLMNOPQRSTUVWXYZ", 0x0981),
    ("lowercase", "abcdefghijklmnopqrstuvwxyz", 0x0D81),
)


def read_flash(path: Path) -> bytes:
    """Open and hash-check the exact reference dump, not arbitrary ROM images."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            data = archive.read(FLASH_MEMBER)
    else:
        data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != FLASH_SIZE or digest != EXPECTED_SHA256:
        raise ValueError(
            f"Unrecognized flash dump: size={len(data)}, SHA256={digest}; "
            f"expected {FLASH_SIZE} bytes / {EXPECTED_SHA256}"
        )
    return data


def cell_for_character(character: str) -> int:
    """Return the physical 128-byte cell index for a mapped Latin glyph."""
    if len(character) != 1:
        raise ValueError("Expected one character")
    for _, letters, start in BANKS:
        index = letters.find(character)
        if index != -1:
            return start + index
    raise ValueError(f"Not mapped: {character!r}")


def decode_cell(flash: bytes, cell: int) -> list[list[int]]:
    """Read 24x24 pixels: 32 physical rows of 4 bytes, 24 active pixels.

    Source bits are LSB-first within each source byte. Reversing the *entire*
    24-pixel row yields the readable Latin orientation. Reversing each source
    byte separately does NOT produce the same bitmap.
    """
    if cell < 0 or (cell + 1) * CELL_SIZE > len(flash):
        raise ValueError("Cell outside flash")
    record = flash[cell * CELL_SIZE:(cell + 1) * CELL_SIZE]
    return [
        list(reversed([
            (record[row * 4 + x // 8] >> (x % 8)) & 1
            for x in range(24)
        ]))
        for row in range(24)
    ]


def ink_bounds(bitmap: list[list[int]]) -> tuple[int, int, int, int] | None:
    positions = [(x, y) for y, row in enumerate(bitmap) for x, bit in enumerate(row) if bit]
    if not positions:
        return None
    return (
        min(x for x, _ in positions), min(y for _, y in positions),
        max(x for x, _ in positions), max(y for _, y in positions),
    )


def save_preview_pbm(flash: bytes, destination: Path) -> None:
    """Write a 5-row contact sheet as plain PBM; no imaging dependency.

    Glyph order per row: 0123456789, ABCDEFGHIJKLM, NOPQRSTUVWXYZ,
    abcdefghijklm, nopqrstuvwxyz. The generated glyph artwork is for
    private examination; it is NOT included with PiNE.LINK.
    """
    rows = ("0123456789", "ABCDEFGHIJKLM", "NOPQRSTUVWXYZ",
            "abcdefghijklm", "nopqrstuvwxyz")
    scale, columns, pitch = 2, 13, 26
    width, height = columns * pitch * scale, len(rows) * pitch * scale
    bitmaps = [[decode_cell(flash, cell_for_character(ch)) for ch in label] for label in rows]
    with destination.open("w", encoding="ascii", newline="\n") as output:
        output.write(f"P1\n{width} {height}\n")
        for bank in bitmaps:
            for sy in range(pitch * scale):
                src_y = sy // scale
                scan = []
                for index in range(columns):
                    if index < len(bank) and src_y < 24:
                        bits = bank[index][src_y] + [0, 0]
                    else:
                        bits = [0] * pitch
                    scan.extend(bit for bit in bits for _ in range(scale))
                output.write(" ".join(map(str, scan)) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("flash", type=Path, help="Local MBM29F800BA.BIN or ZIP")
    parser.add_argument("--preview", type=Path, help="Save a local 62-glyph PBM contact sheet")
    args = parser.parse_args()
    flash = read_flash(args.flash)
    print(f"Verified supplementary flash: SHA256 {EXPECTED_SHA256}")
    for name, chars, start in BANKS:
        nonempty = all(ink_bounds(decode_cell(flash, start + i)) for i in range(len(chars)))
        if not nonempty:
            raise ValueError(f"Missing glyph in {name} bank")
        print(f"{name}: {len(chars)} glyphs; slots 0x{start:04X}-0x{start+len(chars)-1:04X}; "
              f"start 0x{start*CELL_SIZE:06X}")
    for character in "M0Aa":
        cell = cell_for_character(character)
        print(f"{character}: cell 0x{cell:04X}, offset 0x{cell*CELL_SIZE:06X}, "
              f"ink bounds {ink_bounds(decode_cell(flash, cell))}")
    if args.preview:
        save_preview_pbm(flash, args.preview)
        print(f"Wrote local preview: {args.preview}")


if __name__ == "__main__":
    main()
