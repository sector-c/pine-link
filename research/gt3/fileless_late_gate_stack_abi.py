"""Original-CORE admitted, ABI-corrected four-span late allocator gate.

Corrects v2's missing restoration of the *second* runILink argument a1.
Still research-only: no PINE writes, no runtime ownership guarantee for the
CORE after-return padding, no automatic normal startup.
"""
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile
from functools import lru_cache

from research.gt3.fileless_late_gate_v2 import (
    admission as v2_admission, READY_GATE, READY_POINTER,
    BOOTLESS_HEAD, BOOTLESS_BODY, POINTER, DISPATCH, DISPATCH_ORIGINAL,
    DISPATCH_DELAY, MEMALIGN, RUN_ILINK, jump)
from research.gt3.permanent_gate_admission import direct_references

ALLOC_RETURN = 0x00308080
SOURCE = Path(__file__).with_name('guest')/'fileless_late_gate_stack_abi.S'
SOURCE_SHA256 = '05f8405d27b394412f5b5723ccc08d59868e09d6aff04688a7fd76869f9a118a'


def admission(original_core):
    v2_admission(original_core)
    start = ALLOC_RETURN-0x00100000
    if (struct.unpack_from('<II',original_core,start-8) != (0x03e00008,0x27bd00b0)
            or original_core[start:start+24] != bytes(24)):
        raise ValueError('additional ABI return cave was modified')
    refs = direct_references(original_core,ALLOC_RETURN,ALLOC_RETURN+24,scan_end=ALLOC_RETURN)
    if any(refs.values()):
        raise ValueError('original game has static reference into ABI return cave')
    return True


@lru_cache(maxsize=1)
def compile_gate():
    original_source=SOURCE.read_bytes()
    if hashlib.sha256(original_source).hexdigest()!=SOURCE_SHA256:
        raise ValueError('verified stack-preserving original CORE gate source changed')
    with tempfile.TemporaryDirectory(prefix='gt3-fileless-abi-gate-') as t:
        root=Path(t)
        ld=root/'gate.ld'
        ld.write_text('ENTRY(late_head)\nPHDRS { code PT_LOAD FLAGS(5); }\n'
            'SECTIONS {\n'
            f' .late_head {BOOTLESS_HEAD:#x} : {{ KEEP(*(.late_head)) }} :code\n'
            f' .late_body {BOOTLESS_BODY:#x} : {{ KEEP(*(.late_body)) }} :code\n'
            f' .late_return {ALLOC_RETURN:#x} : {{ KEEP(*(.late_return)) }} :code\n'
            f' .late_ready {READY_GATE:#x} : {{ KEEP(*(.late_ready)) }} :code\n'
            ' /DISCARD/ : { *(.MIPS.abiflags) *(.reginfo) *(.pdr) *(.comment) *(.got*) }\n}\n')
        obj,elf=root/'gate.o',root/'gate.elf'
        pinned=root/'verified_stack_gate.S'
        pinned.write_bytes(original_source)
        subprocess.run(['clang','-target','mipsel-none-elf','-march=mips3',
                        '-mabi=32','-mno-abicalls','-fno-pic','-c',str(pinned),'-o',str(obj)],
                       check=True,capture_output=True)
        subprocess.run(['ld.lld','-m','elf32ltsmip','-T',str(ld),str(obj),'-o',str(elf)],
                       check=True,capture_output=True)
        blocks=[]
        for section,address,n in (('.late_head',BOOTLESS_HEAD,28),('.late_body',BOOTLESS_BODY,32),
                                  ('.late_return',ALLOC_RETURN,24),('.late_ready',READY_GATE,40)):
            dest=root/(section[1:]+'.bin')
            subprocess.run(['llvm-objcopy','-O','binary','--only-section='+section,
                            str(elf),str(dest)],check=True,capture_output=True)
            code=dest.read_bytes()
            if len(code)!=n:
                raise ValueError('ABI gate exceeds original padding')
            blocks.append((address,code))
    words=lambda data: tuple(i for (i,) in struct.iter_unpack('<I',data))
    head,body,tail,ready=(words(data) for _,data in blocks)
    # ABI-critical complete instruction sequence, verified by emitted words.
    expected_body=(0x27bdfff0,0xffa50000,jump(3,BOOTLESS_BODY+8,MEMALIGN),
                   0x34058000,0xdfa50000,0x27bd0010,
                   jump(2,BOOTLESS_BODY+24,ALLOC_RETURN),0)
    expected_tail=(0x3c080028,0xad02583c,0x3c1f0011,0x37ff52d4,
                   jump(2,ALLOC_RETURN+16,RUN_ILINK),0x02002025)
    if body!=expected_body or tail!=expected_tail:
        raise ValueError('guest a1/SP/RA restoration ABI instructions changed')
    if (head[-1]!=0 or ready[-1]!=0 or
            head[4]!=jump(2,BOOTLESS_HEAD+16,READY_GATE) or
            head[2]&0xffff!=((BOOTLESS_BODY-(BOOTLESS_HEAD+12))//4)&0xffff or
            ready[5]!=0x01000008 or ready[6]!=0x02002025):
        raise ValueError('unexpected guard flow or readiness invariant')
    return {'spans':tuple(blocks),'native_pointer_address':POINTER,
            'ready_pointer_address':READY_POINTER,'dispatch_original':DISPATCH_ORIGINAL,
            'dispatch_address':DISPATCH,'dispatch_jal':jump(3,DISPATCH,BOOTLESS_HEAD),
            'guest_a1_preserved_across_allocator':True,
            'cache_visibility_runtime_verified':False,'production_ready':False,
            'sha256':tuple(hashlib.sha256(data).hexdigest() for _,data in blocks)}
