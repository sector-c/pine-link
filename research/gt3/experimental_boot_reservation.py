"""GT3 USA v1.10 research-only cold-boot heap reservation + dormant i.LINK hook.

Works only for original boot ELF and decompressed CORE hashes below.
Generates a .pnach for a disposable emulator profile, NEVER installs by default.
Do not use as a production patch: if the menu is selected before the separate
post-initialization shim upload, its JAL target has no executable code.
"""
import argparse
import hashlib
import struct
from pathlib import Path

BOOT_SHA = "00a9bec4b54ff2557c3f362de935d4416456f6a979bcd15db94ca500720c7d3b"
CORE_SHA = "e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645"
BOOT_BASE = 0x01000000
BOOT_CALL = 0x01000650
BOOT_ORIGINAL = 0x0C405BDC
BOOT_DELAY = 0x24050002
CAVE = 0x0101B78C
TEXT_END = 0x010269E8
CORE_BASE = 0x00100000
ORIGINAL_HEAP_START = 0x004B2C0C
RESERVED_HEAP_START = 0x004BAC0C
RESERVED_START = 0x004B2C10
RESERVED_END = 0x004BAC10
CORE_HEAP_START_WORD = 0x003531D0
CORE_HEAP_LIMIT_WORD = 0x003531D4
LINK_JAL = 0x001152CC
LINK_DELAY = 0x001152D0


def u32(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


def jword(op, pc, target):
    if target & 3 or (target >> 28) != ((pc + 4) >> 28):
        raise ValueError("invalid MIPS jump target")
    return (op << 26) | ((target >> 2) & 0x03FFFFFF)


def stub():
    # Leaves a0/a1/a2/s0/sp/gp/ra intact and tail-continues through ExecPS2.
    # Original JAL delay slot at 0x01000654 continues to set a1=2.
    return [
        0x3C080035, 0x350831D0,  # t0 = &CORE heap_start
        0x3C09004B, 0x3529AC0C,  # t1 = _end + 0x8000
        0xAD090000,              # sw t1,0(t0)
        0x3C080011, 0x350852CC,  # t0 = &Arcade i.LINK JAL
        0x3C090C12, 0x3529CB04,  # t1 = JAL 0x004B2C10
        0xAD090000,              # sw t1,0(t0)
        jword(2, CAVE + 40, 0x01016F70),  # original ExecPS2 cleanup wrapper
        0x00000000,
    ]


def validate(boot, core):
    if hashlib.sha256(boot).hexdigest() != BOOT_SHA:
        raise ValueError("unexpected boot ELF SHA-256")
    if hashlib.sha256(core).hexdigest() != CORE_SHA:
        raise ValueError("unexpected decoded CORE SHA-256")
    if boot[:4] != b"\x7fELF" or u32(boot, 24) != 0x01000008:
        raise ValueError("unexpected ELF entry")
    phoff = u32(boot, 28)
    if struct.unpack_from("<H", boot, 44)[0] != 1:
        raise ValueError("unexpected boot segment count")
    typ, foff, vaddr, _, _, memsz, _, _ = struct.unpack_from("<8I", boot, phoff)
    if typ != 1 or vaddr != BOOT_BASE or vaddr + memsz != 0x0104DE94:
        raise ValueError("unexpected boot PT_LOAD")
    if CAVE + len(stub()) * 4 > 0x0101B7C0:
        raise ValueError("code cave overflow")
    cave_offset = foff + CAVE - BOOT_BASE
    if boot[cave_offset:cave_offset + len(stub()) * 4] != b"\x00" * (len(stub()) * 4):
        raise ValueError("code cave is not original NOP padding")
    call_offset = foff + BOOT_CALL - BOOT_BASE
    if (u32(boot, call_offset), u32(boot, call_offset + 4)) != (BOOT_ORIGINAL, BOOT_DELAY):
        raise ValueError("boot handoff or delay slot mismatch")
    if u32(core, CORE_HEAP_START_WORD - CORE_BASE) != ORIGINAL_HEAP_START:
        raise ValueError("original heap boundary mismatch")
    if u32(core, CORE_HEAP_LIMIT_WORD - CORE_BASE) != 0x01F00000:
        raise ValueError("original heap limit mismatch")
    if (u32(core, LINK_JAL - CORE_BASE), u32(core, LINK_DELAY - CORE_BASE)) != (0x0C0453F0, 0x0200202D):
        raise ValueError("original i.LINK call/delay slot mismatch")
    if RESERVED_END - RESERVED_START != 0x8000:
        raise ValueError("incorrect reserved area")
    # Refuse if any ORIGINAL direct control flow references the cave.
    for offset in range(0, TEXT_END - BOOT_BASE, 4):
        pc = BOOT_BASE + offset
        word = u32(boot, foff + offset)
        op = word >> 26
        target = None
        if op in (2, 3):
            target = ((pc+4) & 0xF0000000) | ((word & 0x3FFFFFF) << 2)
        elif op in (1, 4, 5, 6, 7, 20, 21, 22, 23):
            displacement = word & 0xFFFF
            if displacement & 0x8000:
                displacement -= 0x10000
            target = pc + 4 + displacement * 4
        if target is not None and CAVE <= target < CAVE + len(stub())*4:
            raise ValueError("original control flow enters code cave")


def generate(boot, core):
    validate(boot, core)
    lines = [
        "// EXPERIMENTAL GT3 USA v1.10 boot proof only, no normal use.",
        "// Reserved region is NOT populated until PINE uploads it after CORE init.",
        "// Selecting i.LINK before upload is unsafe. No race/EE-JIT proof.",
        f"patch=0,EE,{BOOT_CALL:08X},word,{jword(3, BOOT_CALL, CAVE):08X}",
    ]
    lines.extend(f"patch=0,EE,{CAVE + i*4:08X},word,{word:08X}"
                 for i, word in enumerate(stub()))
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original_boot_elf", type=Path)
    parser.add_argument("original_decoded_core", type=Path)
    parser.add_argument("--out-dir", type=Path,
                        help="explicit disposable directory only; never auto-install")
    args = parser.parse_args()
    text = generate(args.original_boot_elf.read_bytes(),
                    args.original_decoded_core.read_bytes())
    if args.out_dir is None:
        print(text, end="")
    else:
        if not args.out_dir.is_dir() or args.out_dir.is_symlink():
            parser.error("out-dir must be an existing non-symlink directory")
        path = args.out_dir / "8AA991B0.pnach"
        if path.exists():
            parser.error("refusing to overwrite patch file")
        path.write_text(text, encoding="ascii")
        print(path)


if __name__ == "__main__":
    main()
