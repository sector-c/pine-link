"""Build a GT3 research guest ELF for an explicitly owned local EE arena.

This is an offline build tool, not an installer. No emulator connection or
memory writes are performed. The arena is a proposed layout, not proof that
GT3 has allocated it or that the original RPC pathways reach the adapter.
"""
import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile

ARENA_MIN = 0x8000
RAM_END = 0x02000000
LEGACY_CODE_BASE = 0x004C0000
LEGACY_MAILBOX = 0x004D0000
LEGACY_CODE_SHA256 = '2959b1e56f1e78abf4b15dc76c3dd84d9e300b39491b14f5736041907f58a127'
# Conservative lower bound for US 1.10: native heap begins at 0x004b2c10.
# This is only a boundary check; it never proves native allocator ownership.
NATIVE_HEAP_BASE_ALIGNED = 0x004B2C40


@dataclass(frozen=True)
class Arena:
    base: int
    size: int

    def __post_init__(self):
        if (type(self.base) is not int or type(self.size) is not int
                or self.base < NATIVE_HEAP_BASE_ALIGNED or self.base % 64
                or self.size < ARENA_MIN or self.size % 64
                or self.base + self.size > RAM_END):
            raise ValueError('expected a 64-byte-aligned EE arena of at least 0x8000 bytes')

    @property
    def mailbox(self):
        return self.base + 0x1000

    @property
    def stack(self):
        return self.mailbox + 0x2000


def load_segment(raw, arena):
    if len(raw) < 52 or raw[:6] != b'\x7fELF\x01\x01':
        raise ValueError('expected little-endian ELF32')
    if struct.unpack_from('<HH', raw, 16) != (2, 8):
        raise ValueError('expected executable MIPS ELF')
    entry, offset = struct.unpack_from('<II', raw, 24)
    phsize, phnum = struct.unpack_from('<HH', raw, 42)
    if phnum != 1 or phsize != 32 or offset < 52 or offset + phsize > len(raw):
        raise ValueError('expected one complete program header')
    kind, fo, va, pa, filesz, memsz, flags, _ = struct.unpack_from('<8I', raw, offset)
    if (kind != 1 or va != arena.base or pa != va or flags != 5
            or not 0 < filesz == memsz <= 0x1000 or filesz % 4
            or fo < offset + phsize or fo + filesz > len(raw)
            or not va <= entry < va + filesz or entry % 4):
        raise ValueError('unexpected guest executable segment')
    return entry, raw[fo:fo+filesz]


def build(arena, output, clang='clang', linker='ld.lld', guest=None,
          cooperative_stop=False, legacy_modified_core=False):
    if legacy_modified_core and (cooperative_stop or arena.base != LEGACY_CODE_BASE):
        raise ValueError('legacy modified-core layout requires code at 0x004C0000 and no cooperative stop')
    mailbox = LEGACY_MAILBOX if legacy_modified_core else arena.mailbox
    guest = Path(guest) if guest is not None else Path(__file__).resolve().parent / 'guest'
    output = Path(output)
    with tempfile.TemporaryDirectory(prefix='gt3-guest-') as tmp:
        obj, elf = Path(tmp) / 'native.o', Path(tmp) / 'native.elf'
        subprocess.run([clang, '-target', 'mipsel-none-elf', '-march=mips3', '-mabi=32',
                        '-mno-abicalls', '-fno-pic', f'-DMAILBOX_HI={mailbox >> 16:#x}',
                        f'-DMAILBOX_LO={mailbox & 0xffff:#x}',
                        f'-DGT3_COOPERATIVE_STOP={int(cooperative_stop)}', '-c',
                        str(guest / 'native_adapter.S'), '-o', str(obj)], check=True)
        subprocess.run([linker, '-m', 'elf32ltsmip', f'--defsym=GUEST_BASE={arena.base:#x}',
                        '-T', str(guest / 'native.ld'), str(obj), '-o', str(elf)], check=True)
        raw = elf.read_bytes()
        entry, code = load_segment(raw, arena)
        if legacy_modified_core and hashlib.sha256(code).hexdigest() != LEGACY_CODE_SHA256:
            raise ValueError('legacy core adapter does not match the recorded PoC code hash')
        output.write_bytes(raw)
    return {'arena_base': hex(arena.base), 'arena_bytes': arena.size,
            'code_base': hex(arena.base), 'code_bytes': len(code), 'entry': hex(entry),
            'code_sha256': hashlib.sha256(code).hexdigest(), 'mailbox': hex(mailbox),
            'worker_stack': hex(mailbox + 0x2000), 'worker_stack_bytes': 0x4000,
            'legacy_modified_core': bool(legacy_modified_core),
            'ownership': 'private patched-core reservation; not native allocation'
                if legacy_modified_core else 'proposed native arena; ownership unverified',
            'cooperative_stop': bool(cooperative_stop),
            'qualification': 'offline build only; no guest installation'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True, type=lambda s: int(s, 0))
    parser.add_argument('--size', required=True, type=lambda s: int(s, 0))
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--clang', default='clang')
    parser.add_argument('--linker', default='ld.lld')
    parser.add_argument('--cooperative-stop', action='store_true',
                        help='build EXPERIMENTAL draining worker; not safe to uninstall without guest thread reaper')
    parser.add_argument('--legacy-modified-core', action='store_true',
                        help='rebuild the original patched-core PoC layout; NOT dynamic installation')
    args = parser.parse_args()
    print(json.dumps(build(Arena(args.base, args.size), args.output,
                           args.clang, args.linker,
                           cooperative_stop=args.cooperative_stop,
                           legacy_modified_core=args.legacy_modified_core), indent=2))


if __name__ == '__main__':
    main()
