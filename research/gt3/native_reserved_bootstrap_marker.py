"""Offline-only MIPS marker to qualify code-cave-free GT3 trampoline execution.

No PINE connection, no guest writes, no authority to install an adapter.
This is a one-shot disposable VM proof, not a native malloc/guest-commit build.
"""
from pathlib import Path
import struct
import subprocess
import tempfile

_GUEST = Path(__file__).resolve().parent / 'guest'


def build_marker(base, *, clang='clang', linker='ld.lld'):
    """Relocate a 1KiB marker into an explicitly structurally reserved arena.

    The caller must independently establish the ownership and execution
    boundary; this builder does neither. No borrowed i.LINK receive_frames RAM.
    """
    if type(base) is not int or base % 64 or not 0x004B2C10 <= base <= 0x01EF8000:
        raise ValueError('unsupported aligned GT3 native arena')
    state = base + 0x200
    with tempfile.TemporaryDirectory(prefix='gt3-native-marker-') as temp:
        obj, elf = (Path(temp) / name for name in ('marker.o', 'marker.elf'))
        subprocess.run([clang, '-target', 'mipsel-none-elf', '-march=mips3',
                        '-mabi=32', '-mno-abicalls', '-fno-pic',
                        f'-DSTATE_HI={state >> 16:#x}',
                        f'-DSTATE_LO={state & 0xffff:#x}', '-c',
                        str(_GUEST / 'native_reserved_bootstrap_marker.S'),
                        '-o', str(obj)], check=True)
        subprocess.run([linker, '-m', 'elf32ltsmip',
                        f'--defsym=BOOT_BASE={base:#x}', '-T',
                        str(_GUEST / 'native_reserved_bootstrap_marker.ld'),
                        str(obj), '-o', str(elf)], check=True)
        raw = elf.read_bytes()
    if len(raw) < 84 or raw[:6] != b'\x7fELF\x01\x01':
        raise ValueError('unsupported MIPS ELF marker')
    phoff = struct.unpack_from('<I', raw, 28)[0]
    typ, off, va, pa, size, memsize, flags, align = struct.unpack_from('<8I', raw, phoff)
    if (typ, va, pa, size, memsize, flags) != (1, base, base, 1024, 1024, 5):
        raise ValueError('unexpected marker load segment')
    code = raw[off:off + size]
    if len(code) != 1024 or struct.unpack_from('<I', code)[0] != 0xffb00000:
        raise ValueError('invalid original malloc replay')
    return code
