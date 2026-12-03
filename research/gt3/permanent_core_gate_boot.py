"""Verified candidate CORE-gate constants, not a production boot patch.

No patch is generated or applied on import. Gate bytes are built from the
committed MIPS candidate and checked against the live readback SHA-256.
"""
from functools import lru_cache
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile

GATE = 0x0028E760
DISPATCH = 0x001152CC
GATE_SHA256 = '9790add573e0336a00935959646a14ef71ade3dc54f79191de2d7ba82cae52d6'
_SOURCE = Path(__file__).with_name('guest') / 'permanent_gate_candidate.S'


def jump(op, pc, target):
    if (type(op) is not int or op not in (2, 3) or type(pc) is not int or
            type(target) is not int or pc & 3 or target & 3 or
            (pc + 4) >> 28 != target >> 28):
        raise ValueError('invalid MIPS direct jump geometry')
    return (op << 26) | ((target >> 2) & 0x03FFFFFF)


@lru_cache(maxsize=1)
def gate_words():
    with tempfile.TemporaryDirectory(prefix='gt3-core-gate-') as temp:
        obj = Path(temp) / 'gate.o'
        raw = Path(temp) / 'gate.bin'
        subprocess.run(['clang', '-target', 'mipsel-none-elf', '-march=mips4',
                        '-mabi=32', '-mno-abicalls', '-fno-pic',
                        '-c', str(_SOURCE), '-o', str(obj)], check=True)
        subprocess.run(['llvm-objcopy', '-O', 'binary', '--only-section=.text',
                        str(obj), str(raw)], check=True)
        code = raw.read_bytes()
    if len(code) != 32 or hashlib.sha256(code).hexdigest() != GATE_SHA256:
        raise ValueError('candidate CORE gate compilation differs from live image')
    return tuple(w for (w,) in struct.iter_unpack('<I', code))
