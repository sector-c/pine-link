"""Build a research-only stock-PCSX2 GT3 ELF boot rendezvous.

This never patches a live VM, changes an ISO, or connects to PINE. It uses
stock PCSX2's supported -elf override with the original disc. Code and
handshake data occupy two distinct ELF PT_LOAD regions; no GT3 receive-frame
buffer or hot-written original instructions are involved.

WARNING: A GT3 loader later overwrites these high regions when booting the
core. This proves a SAFE boot-time entry/rendezvous, NOT a persistent
native adapter reservation or independent hot-installation solution. It
changes PCSX2's reported ELF CRC, so existing GT3 direct identity gates
must not treat it as the unmodified retail build.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile

ORIGINAL_SHA256 = '00a9bec4b54ff2557c3f362de935d4416456f6a979bcd15db94ca500720c7d3b'
ORIGINAL_ENTRY = 0x01000008
CODE_ADDR = 0x01050000
DATA_ADDR = 0x01052000
STATE_MAGIC = 0x504c4e4b
RELEASE_WORD = 0x41434b21
PAGE = 4096
ORIGINAL_SIZE = 274836


class UnsafeOverride(ValueError):
    pass


def _u32(buf, offset):
    return struct.unpack_from('<I', buf, offset)[0]


def _extract_code(linked):
    """Extract only the exactly-linked, fixed-entry MIPS code PT_LOAD."""
    if linked[:6] != b'\x7fELF\x01\x01' or struct.unpack_from('<HH', linked, 16) != (2, 8):
        raise UnsafeOverride('bootstrap must be little-endian executable MIPS ELF32')
    phoff, phent, n = _u32(linked, 28), *struct.unpack_from('<HH', linked, 42)
    if phent != 32 or n > 16 or phoff + n * phent > len(linked):
        raise UnsafeOverride('malformed bootstrap segments')
    matches = []
    for i in range(n):
        typ, off, addr, phys, sz, size, flags, align = struct.unpack_from('<8I', linked, phoff + i * 32)
        if typ == 1 and addr == CODE_ADDR:
            if phys != CODE_ADDR or not 0 < sz <= PAGE or size != sz or off + sz > len(linked) or not flags & 1:
                raise UnsafeOverride('unexpected bootstrap executable load')
            matches.append(linked[off:off+sz])
    if len(matches) != 1 or _u32(linked, 24) != CODE_ADDR:
        raise UnsafeOverride('bootstrap entry or executable address changed')
    return matches[0]


def augment_original(original, code):
    """Pure binary construction. Caller must first establish source identity.

    Kept pure for synthetic/header tests, NOT an identity-bypass API for
    user-supplied arbitrary ELF files.
    """
    if (len(original) != ORIGINAL_SIZE or original[:6] != b'\x7fELF\x01\x01'
            or struct.unpack_from('<HH', original, 16) != (2, 8)
            or _u32(original, 24) != ORIGINAL_ENTRY
            or _u32(original, 28) != 52
            or struct.unpack_from('<HH', original, 42) != (32, 1)
            or original[84:148] != bytes(64)):
        raise UnsafeOverride('unrecognized GT3 boot ELF header / spare program-header slots')
    typ, off, va, pa, sz, memsz, flags, align = struct.unpack_from('<8I', original, 52)
    if (typ, off, va, pa, sz, memsz, flags, align) != (1, 4096, 0x01000000, 0x01000000, 269931, 319124, 7, 4096):
        raise UnsafeOverride('unrecognized original GT3 PT_LOAD mapping')
    if not isinstance(code, bytes) or not 16 <= len(code) <= PAGE or len(code) % 4:
        raise UnsafeOverride('unexpected guest rendezvous code length')
    if va + memsz > CODE_ADDR or CODE_ADDR + PAGE > DATA_ADDR:
        raise UnsafeOverride('ELF load region collision')
    b = bytearray(original)
    for i, (addr, data, flags) in enumerate(((CODE_ADDR, code, 5), (DATA_ADDR, bytes(PAGE), 6))):
        offset = (len(b) + PAGE - 1) & ~(PAGE - 1)
        b.extend(bytes(offset - len(b)))
        b.extend(data)
        b.extend(bytes(PAGE - len(data)))
        struct.pack_into('<8I', b, 84 + 32 * i, 1, offset, addr, addr, PAGE, PAGE, flags, PAGE)
    struct.pack_into('<H', b, 44, 3)
    struct.pack_into('<I', b, 24, CODE_ADDR)
    return bytes(b)


def build_override(original_path, out_path, *, clang='clang', linker='ld.lld'):
    original_path = Path(original_path)
    out_path = Path(out_path)
    original = original_path.read_bytes()
    if hashlib.sha256(original).hexdigest() != ORIGINAL_SHA256:
        raise UnsafeOverride('original extracted GT3 USA 1.10 PBPX_955.03 SHA-256 mismatch')
    if original_path.resolve() == out_path.resolve():
        raise UnsafeOverride('refusing to overwrite original copyrighted boot ELF')
    guest = Path(__file__).with_name('guest') / 'boot_elf_rendezvous.S'
    with tempfile.TemporaryDirectory(prefix='gt3-elf-rendezvous-') as temp:
        temp = Path(temp)
        obj, elf = temp / 'boot.o', temp / 'boot.elf'
        subprocess.run([clang, '-target', 'mipsel-none-elf', '-march=mips3',
                        '-mabi=32', '-mno-abicalls', '-fno-pic',
                        '-c', str(guest), '-o', str(obj)], check=True)
        subprocess.run([linker, '-m', 'elf32ltsmip', '-Ttext=0x01050000',
                        '--entry=_start', str(obj), '-o', str(elf)], check=True)
        code = _extract_code(elf.read_bytes())
    result = augment_original(original, code)
    out_path.write_bytes(result)
    return {'sha256': hashlib.sha256(result).hexdigest(),
            'bytes': len(result), 'code_bytes': len(code),
            'entry': CODE_ADDR, 'data': DATA_ADDR,
            'original_entry': ORIGINAL_ENTRY,
            'supported_boot_boundary_only': True,
            'native_adapter_installed': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('original_elf', help='exact ELF extracted from your own original GT3 USA 1.10 ISO')
    parser.add_argument('output_elf', help='output research override; never overwrites original')
    args = parser.parse_args(argv)
    import json
    try:
        result = build_override(args.original_elf, args.output_elf)
    except (UnsafeOverride, OSError, subprocess.CalledProcessError) as exc:
        print(json.dumps({'rejected': str(exc), 'native_adapter_installed': False}))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
