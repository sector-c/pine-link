"""Read-only compile and original-CORE admission of a no-pnach four-span ABI-preserving gate.

Retains distinct guest malloc RESULT and host-controlled READY pointers. Not a
production installer: original CORE padding ownership and EE JIT coherency
remain research-qualified. No host guest memory writes in this module.
"""
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile
from functools import lru_cache

from research.gt3.late_native_allocator_gate import (
    BOOTLESS_HEAD, BOOTLESS_BODY, POINTER, DISPATCH,
    DISPATCH_ORIGINAL, DISPATCH_DELAY, MEMALIGN, RUN_ILINK,
    IMAGE_SHA256, original_core_admission, jump)
from research.gt3.permanent_gate_admission import direct_references

READY_GATE = 0x00308100
READY_POINTER = 0x00308124
RESUME_GATE = 0x00308080
READY_RESERVED = None
SOURCE = Path(__file__).with_name('guest') / 'fileless_late_gate_v3.S'
SOURCE_SHA256 = 'fcb5965f8f143ab1701114e8485eddbf21f076b4a26535910bedea6658c22e47'


def admission(original_core):
    original_core_admission(original_core)
    if hashlib.sha256(original_core).hexdigest() != IMAGE_SHA256:
        raise ValueError('original CORE digest mismatch')
    offset = READY_GATE - 0x00100000
    if (struct.unpack_from('<II', original_core, offset - 8) !=
            (0x03e00008, 0x8f5d6c50) or
            original_core[offset:offset+40] != bytes(40)):
        raise ValueError('additional ready gate cave changed')
    refs = direct_references(original_core, READY_GATE, READY_GATE+40,
                             scan_end=READY_GATE)
    if any(refs.values()):
        raise ValueError('ready gate CORE cave statically referenced')
    resume_offset = RESUME_GATE - 0x00100000
    if (struct.unpack_from('<II',original_core,resume_offset-8) !=
            (0x03e00008,0x27bd00b0) or
            original_core[resume_offset:resume_offset+24] != bytes(24)):
        raise ValueError('ABI restoring stock resume CORE cave changed')
    resume_refs = direct_references(original_core,RESUME_GATE,RESUME_GATE+24,scan_end=RESUME_GATE)
    if any(resume_refs.values()):
        raise ValueError('ABI restoring resume cave statically referenced')
    return True


@lru_cache(maxsize=1)
def compile_gate():
    pinned_source = SOURCE.read_bytes()
    if hashlib.sha256(pinned_source).hexdigest() != SOURCE_SHA256:
        raise ValueError('source for the verified original CORE gate has changed')
    with tempfile.TemporaryDirectory(prefix='gt3-fileless-gate-') as t:
        tmp = Path(t)
        linker = tmp/'gate.ld'
        linker.write_text('ENTRY(late_head)\nPHDRS { code PT_LOAD FLAGS(5); }\n'
            'SECTIONS {\n'
            ' .late_head 0x00285824 : { KEEP(*(.late_head)) } :code\n'
            ' .late_body 0x0028e760 : { KEEP(*(.late_body)) } :code\n'
            ' .late_resume 0x00308080 : { KEEP(*(.late_resume)) } :code\n'
            ' .late_ready 0x00308100 : { KEEP(*(.late_ready)) } :code\n'
            ' /DISCARD/ : { *(.MIPS.abiflags) *(.reginfo) *(.pdr) *(.comment) *(.got*) }\n}\n')
        obj, elf = tmp/'gate.o',tmp/'gate.elf'
        verified_source = tmp/'verified_gate.S'
        verified_source.write_bytes(pinned_source)
        subprocess.run(['clang','-target','mipsel-none-elf','-march=mips3',
                        '-mabi=32','-mno-abicalls','-fno-pic','-c',str(verified_source),'-o',str(obj)],
                       check=True,capture_output=True)
        subprocess.run(['ld.lld','-m','elf32ltsmip','-T',str(linker),str(obj),'-o',str(elf)],
                       check=True,capture_output=True)
        blocks=[]
        for section,address,n in (('.late_head',BOOTLESS_HEAD,28),
                                  ('.late_body',BOOTLESS_BODY,32),
                                  ('.late_ready',READY_GATE,40),
                                  ('.late_resume',RESUME_GATE,24)):
            outfile=tmp/(section[1:]+'.bin')
            subprocess.run(['llvm-objcopy','-O','binary','--only-section='+section,
                            str(elf),str(outfile)],check=True,capture_output=True)
            code=outfile.read_bytes()
            if len(code)!=n:
                raise ValueError('CORE gate code exceeds verified original padding')
            blocks.append((address,code))
    words=lambda b: tuple(w for (w,) in struct.iter_unpack('<I',b))
    head,body,ready,resume=(words(code) for _,code in blocks)
    if (head[-1]!=0 or ready[-1]!=0 or
            head[4]!=jump(2,BOOTLESS_HEAD+16,READY_GATE) or
            head[2] & 0xffff != ((BOOTLESS_BODY-(BOOTLESS_HEAD+12))//4)&0xffff or
            ready[5]!=0x01000008 or  # jr t9
            ready[6]!=0x02002025 or  # move a0,s0
            body[4]!=jump(2,BOOTLESS_BODY+16,RESUME_GATE) or
            ready[7]!=jump(2,READY_GATE+28,RESUME_GATE) or
            resume[2]!=jump(2,RESUME_GATE+8,RUN_ILINK) or
            resume[3]!=0x8f8595d4):
        # The ABI-restoring delay-slot instruction is the original GP-relative
        # load at 0x001152C8. Avoid silently rebinding GT3's i.LINK mode.
        raise ValueError('unexpected gate flow or ready pointer encoding')
    return {'spans':tuple(blocks), 'native_pointer_address':POINTER,
            'ready_pointer_address':READY_POINTER,
            'dispatch_original':DISPATCH_ORIGINAL,
            'dispatch_address':DISPATCH,
            'dispatch_jal':jump(3,DISPATCH,BOOTLESS_HEAD),
            'status':'offline code only','production_ready':False,
            'sha256':tuple(hashlib.sha256(b).hexdigest() for _,b in blocks)}
