"""Offline-only native-reserved GT3 PINE bootstrap builder.

The returned 1 KiB image is never written by this module. Execution of
the original malloc hook and PCSX2 safe-point lease remain separately
unauthorized for user-owned VMs. The resident bootstrap allocation must
not be released while execution can still enter it.
"""
from pathlib import Path
import struct
import subprocess
import tempfile

_ROOT = Path(__file__).resolve().parent
_GUEST = _ROOT / 'guest'
_BOOTSTRAP_BYTES = 1024
_STATE_OFFSET = 0x2C0


def build_reserved_bootstrap(base, *, clang='clang', linker='ld.lld'):
    """Build the prior guest-owned allocator/commit bootstrap in owned RAM.

    Only a candidate for a separately verified 32 KiB native reservation.
    The state/control mailbox is now inside that block (base + 0x2C0).
    This builder cannot establish ownership, safe-point or reset exclusion.
    """
    if type(base) is not int or base % 64 or not 0x004B2C40 <= base <= 0x01EF8000:
        raise ValueError('invalid aligned native allocation candidate')
    state = base + _STATE_OFFSET
    with tempfile.TemporaryDirectory(prefix='gt3-reserved-bootstrap-') as d:
        d = Path(d)
        obj, elf = d/'boot.o', d/'boot.elf'
        subprocess.run([
            clang, '-target', 'mipsel-none-elf', '-march=mips3', '-mabi=32',
            '-mno-abicalls', '-fno-pic',
            f'-DSTATE_HI={state >> 16:#x}',
            f'-DSTATE_LO={state & 0xffff:#x}', '-c',
            str(_GUEST / 'native_alloc_reserved_pineonly.S'), '-o', str(obj),
        ], check=True)
        subprocess.run([
            linker, '-m', 'elf32ltsmip',
            f'--defsym=BOOT_BASE={base:#x}', '-T',
            str(_GUEST / 'native_reserved_bootstrap_marker.ld'),
            str(obj), '-o', str(elf),
        ], check=True)
        raw = elf.read_bytes()
    if raw[:6] != b'\x7fELF\x01\x01':
        raise ValueError('invalid ELF32 little-endian guest bootstrap')
    offph = struct.unpack_from('<I', raw, 28)[0]
    typ, off, vaddr, paddr, length, memsize, flags, align = (
        struct.unpack_from('<8I', raw, offph))
    if (typ, vaddr, paddr, length, memsize, flags) != (
            1, base, base, _BOOTSTRAP_BYTES, _BOOTSTRAP_BYTES, 5):
        raise ValueError('unexpected native-reserved ELF image')
    code = raw[off:off + length]
    if len(code) != _BOOTSTRAP_BYTES or struct.unpack_from('<I', code)[0] != 0xFFB00000:
        raise ValueError('invalid original malloc prologue replay')
    if struct.unpack_from('<I', code, _STATE_OFFSET + 0x10)[0] != 0x47543341:
        raise ValueError('missing native bootstrap state marker')
    return code
