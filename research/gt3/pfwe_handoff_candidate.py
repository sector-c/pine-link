"""Experimental offline PFWE handoff build and read-only primitive audit.

No installer or activation entry point. Only separately authorized disposable
research may evaluate the candidate; stock PINE does not supply an exclusive
execution boundary for loading it. The working managed build is unchanged.
"""
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile

from research.gt3.adapter_preparation import InstallRejected, _paused
from research.gt3.build_guest import load_segment
from research.gt3.reloc_hooks import guest_symbols

# Exact original USA 1.10 CORE.GT3 function ranges, independently disassembled.
PRIMITIVES = (
    (0x289028, 88, '46a42faef4dc965d8c6220121721f23b93fe4393f42f5b90ecdd545a2f4a9cf7'),
    (0x289080, 456, '49f7abf04f8306487e0c86521957d52cea72215f3a4fb80e7ac0cdea01504c0f'),
    (0x289248, 64, '5fea139c74bab445de88dd44205ed0d4f3faa420f12d85b314f40e70fae2f7c7'),
    (0x28d6a0, 72, 'd2433f385a6542199667cf451b5d91cc5b288e22fbaa46560c2b9851e4e9d1d7'),
    (0x28d6e8, 24, '0ae1b531ea66b2f56c5dc4b333b43b68dd1ea993259b0767becf89dafcb6e73c'),
)


def verify_native_primitives(peer):
    """Two bounded readback passes. Not a continuous pause/cache guarantee."""
    for _ in range(2):
        _paused(peer)
        for address, size, digest in PRIMITIVES:
            words = peer.words(tuple(range(address, address + size, 4)))
            if (len(words) != size // 4 or any(type(w) is not int or not 0 <= w <= 0xffffffff for w in words)
                    or hashlib.sha256(struct.pack('<' + 'I' * len(words), *words)).hexdigest() != digest):
                raise InstallRejected('original PFWE synchronization primitive differs')
    _paused(peer)


def build_handoff_guest(arena, *, clang='clang', linker='ld.lld', generation=None):
    """Offline separate build for late registration, never selected by default."""
    flags = []
    if generation is not None:
        if type(generation) is not int or not 0 < generation <= 0xffffffff:
            raise ValueError('nonzero u32 experimental generation required')
        flags = ['-DGT3_EXPERIMENTAL_PFWE_ACK=1',
                 f'-DGT3_GENERATION_HI={generation >> 16:#x}',
                 f'-DGT3_GENERATION_LO={generation & 0xffff:#x}']
    guest = Path(__file__).with_name('guest')
    with tempfile.TemporaryDirectory(prefix='gt3-pfwe-handoff-') as directory:
        src, obj, elf = (Path(directory) / name for name in ('combined.S', 'native.o', 'native.elf'))
        src.write_text('\n'.join((guest / name).read_text() for name in (
            'native_adapter.S', 'rpc_passthrough.inc.S', 'pfwe_handoff.inc.S',
            'pfwe_ack.inc.S', 'late_worker_pfim.inc.S')))
        mb = arena.mailbox
        subprocess.run([clang, '-target', 'mipsel-none-elf', '-march=mips3',
                        '-mabi=32', '-mno-abicalls', '-fno-pic',
                        '-DGT3_COOPERATIVE_STOP=1', '-DGT3_EXPERIMENTAL_PFWE_HANDOFF=1', *flags,
                        f'-DMAILBOX_HI={mb >> 16:#x}', f'-DMAILBOX_LO={mb & 0xffff:#x}',
                        '-c', str(src), '-o', str(obj)], check=True)
        subprocess.run([linker, '-m', 'elf32ltsmip', f'--defsym=GUEST_BASE={arena.base:#x}',
                        '-T', str(guest / 'native.ld'), str(obj), '-o', str(elf)], check=True)
        raw = elf.read_bytes()
    _, code = load_segment(raw, arena)
    symbols = guest_symbols(raw, required=('native_worker', 'pfwe_handoff_once',
                                           'pfwe_handoff_wait', 'native_ignore'))
    if any(not arena.base <= value < arena.base + len(code) or value % 4
           for value in (symbols[k] for k in ('native_worker', 'pfwe_handoff_once',
                                             'pfwe_handoff_wait', 'native_ignore'))):
        raise InstallRejected('candidate handoff entry outside owned code')
    return raw
