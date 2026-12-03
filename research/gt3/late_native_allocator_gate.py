"""Research-only, fileless GT3 late native allocation *candidate*.

Compiles two bounded instruction spans for original CORE after-return padding.
This is deliberately NOT an installer. Neither import nor build touches GT3,
PCSX2 or any saved game. Actual PINE injection/recompiler coherence and
persistent allocator ownership still require live owned-disposable testing.
"""
from pathlib import Path
from functools import lru_cache
import hashlib
import struct
import subprocess
import tempfile

BASE = 0x00100000
BOOTLESS_HEAD = 0x00285824
BOOTLESS_BODY = 0x0028E760
HEAD_WORDS = 7
BODY_WORDS = 8
POINTER = BOOTLESS_HEAD + 24
DISPATCH = 0x001152CC
DISPATCH_ORIGINAL = 0x0C0453F0
DISPATCH_DELAY = 0x0200202D
RUN_ILINK = 0x00114FC0
MEMALIGN = 0x0026C428
HEAP_FIRST = 0x004B2C10
HEAP_END = 0x01F00000
IMAGE_SHA256 = 'e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645'
SOURCE = Path(__file__).with_name('guest') / 'late_native_allocator_gate.S'


def jump(opcode, pc, addr):
    if opcode not in (2, 3) or pc & 3 or addr & 3 or (pc+4)>>28 != addr>>28:
        raise ValueError('invalid jump geometry')
    return opcode << 26 | ((addr >> 2) & 0x3ffffff)


def _word(code, address):
    offset = address - BASE
    if offset < 0 or offset + 4 > len(code) or offset % 4:
        raise ValueError('CORE address outside image')
    return struct.unpack_from('<I', code, offset)[0]


def references(image, start, end):
    """Reject any apparent direct control flow OR literal pointers to a cave.

    Conservative static scan: it may reject data resembling an instruction,
    but cannot prove absence of indirect control flow or computed pointers.
    """
    found = []
    for off in range(0, len(image) - 3, 4):
        pc = BASE + off
        w = struct.unpack_from('<I', image, off)[0]
        op = w >> 26
        if start <= w < end:
            found.append(('literal', pc))
        dest = None
        if op in (2, 3):
            dest = ((pc + 4) & 0xf0000000) | ((w & 0x3ffffff) << 2)
        elif op in (1, 4, 5, 6, 7, 20, 21, 22, 23):
            imm = w & 0xffff
            dest = pc + 4 + 4 * (imm - 65536 if imm & 0x8000 else imm)
        if dest is not None and start <= dest < end:
            found.append(('branch', pc))
    return found


def original_core_admission(image):
    if hashlib.sha256(image).hexdigest() != IMAGE_SHA256:
        raise ValueError('unexpected original CORE image')
    if (_word(image, DISPATCH), _word(image, DISPATCH+4)) != (DISPATCH_ORIGINAL, DISPATCH_DELAY):
        raise ValueError('original i.LINK dispatch differs')
    if _word(image, MEMALIGN) != 0x27BDFFD0:
        raise ValueError('original memalign entry differs')
    for base, count, prior in (
            (BOOTLESS_HEAD, HEAD_WORDS, (0x03E00008, 0x27BD0020)),
            (BOOTLESS_BODY, BODY_WORDS, (0x03E00008, 0x27BD0050))):
        if tuple(_word(image, base - 8 + 4*i) for i in range(2)) != prior:
            raise ValueError('code cave is not after the original function return')
        if any(image[base-BASE:base-BASE + count*4]):
            raise ValueError('original code cave not blank')
        if references(image, base, base + count*4):
            raise ValueError('original code or literal references the cave')
    return True


@lru_cache(maxsize=1)
def compile_candidate():
    with tempfile.TemporaryDirectory(prefix='gt3-late-native-') as directory:
        tmp = Path(directory)
        (tmp/'late.ld').write_text(
            'ENTRY(late_gate_head)\nPHDRS { code PT_LOAD FLAGS(5); }\n'
            'SECTIONS {\n'
            ' .late_gate_head 0x00285824 : { KEEP(*(.late_gate_head)) } :code\n'
            ' .late_gate_body 0x0028e760 : { KEEP(*(.late_gate_body)) } :code\n'
            ' /DISCARD/ : { *(.MIPS.abiflags) *(.reginfo) *(.pdr) *(.comment) *(.got*) }\n}\n')
        obj, elf = tmp/'gate.o', tmp/'gate.elf'
        subprocess.run(['clang', '-target', 'mipsel-none-elf', '-march=mips3',
                        '-mabi=32', '-mno-abicalls', '-fno-pic', '-c', str(SOURCE),
                        '-o', str(obj)], check=True, capture_output=True)
        subprocess.run(['ld.lld', '-m', 'elf32ltsmip', '-T', str(tmp/'late.ld'),
                        str(obj), '-o', str(elf)], check=True, capture_output=True)
        spans=[]
        for section in ('.late_gate_head', '.late_gate_body'):
            output=tmp / (section[1:]+'.bin')
            subprocess.run(['llvm-objcopy', '-O', 'binary', '--only-section='+section,
                            str(elf), str(output)], check=True, capture_output=True)
            spans.append(output.read_bytes())
    head, body = spans
    if len(head) != 28 or len(body) != 32:
        raise ValueError('late gate exceeds a verified original cave')
    if struct.unpack_from('<I', head, 24)[0] != 0:
        raise ValueError('pointer mailbox is not initially zero')
    if struct.unpack_from('<I', body, 28)[0] != 0x02002025:
        # move a0,s0 = or a0,s0,zero, which is the original JAL delay ABI.
        raise ValueError('original i.LINK argument not restored in tail slot')
    return {'head': head, 'body': body,
            'head_sha256': hashlib.sha256(head).hexdigest(),
            'body_sha256': hashlib.sha256(body).hexdigest(),
            'address': BOOTLESS_HEAD, 'body_address': BOOTLESS_BODY,
            'pointer_address': POINTER, 'dispatch_jal': jump(3,DISPATCH,BOOTLESS_HEAD),
            'requires_unchanged_iso': True, 'safe_for_production': False,
            'live_execution_verified': False}


def verify_native_allocation(pointer, header):
    """Validate one native Rep header; not a full ownership/lifetime proof."""
    if (type(pointer) is not int or pointer % 64 or
            not HEAP_FIRST + 16 <= pointer <= HEAP_END - 0x8000 or
            len(header) != 4):
        raise ValueError('invalid candidate native allocation')
    prev, successor, pf, nf = header
    if ((pf, nf) != (0xffffffff, 0xffffffff) or
            successor < pointer + 0x8000 or successor > HEAP_END or
            successor % 16 or not (prev == 0 or HEAP_FIRST <= prev < pointer-16)):
        raise ValueError('native allocated Rep header disagrees')
    return True
