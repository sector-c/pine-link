"""Relocate the *complete* GT3 native worker + guest-side 13-site transaction.

Offline build only. The allocation address MUST be returned by native GT3
memalign, and its ownership separately verified in the running disposable VM.
No guest writes, pnach generation, or executable injection here.
"""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile

from research.gt3.build_guest import Arena, load_segment
from research.gt3.full_driver_plan import integration_plan
from research.gt3.late_allocator_relocation import (
    SIZE, EARLY_BIND, EARLY_ORIGINAL, LateAllocationRejected)
from research.gt3.managed_install import build_late_guest

SOURCE=Path(__file__).with_name('guest')/'dynamic_transaction_candidate.S'
TRANSACTION_OFFSET=1792
READY_OFFSET=0xff8
STATUS_OFFSET=0xffc
MAILBOX_OFFSET=0x1000


def build_dynamic_guest(native_pointer):
    """Return immutable code+metadata for a specific GT3-owned 32KiB arena."""
    arena=Arena(native_pointer,SIZE)
    if (arena.mailbox!=native_pointer+MAILBOX_OFFSET or
            arena.stack+0x4000>native_pointer+SIZE):
        raise LateAllocationRejected('invalid native arena mailbox/worker layout')
    elf=build_late_guest(arena)
    _,adapter=load_segment(elf,arena)
    if len(adapter)!=TRANSACTION_OFFSET:
        raise LateAllocationRejected('unexpected native PFIM adapter code size')
    stock=json.loads(Path(__file__).with_name('native-patch-plan.json').read_text())
    plan=integration_plan(elf,stock,worker_entry='late-pfim')
    rows=tuple((int(h['address'],16),int(h['original'],16),int(h['proposed'],16))
               for h in plan['hooks'])
    early=tuple(row for row in rows if row[0]==EARLY_BIND)
    hooks=tuple(row for row in rows if row[0]!=EARLY_BIND)
    if len(early)!=1 or early[0][1]!=EARLY_ORIGINAL:
        raise LateAllocationRejected('original early binding changed')
    if len(hooks)!=13 or len({a for a,_,_ in hooks})!=13:
        raise LateAllocationRejected('expected 13 unique guest-runtime code sites')
    entry=native_pointer+TRANSACTION_OFFSET
    ready=native_pointer+READY_OFFSET
    status=native_pointer+STATUS_OFFSET
    with tempfile.TemporaryDirectory(prefix='gt3-fileless-dynamic-') as tmp:
        d=Path(tmp)
        (d/'transaction_rows.inc').write_text(''.join(
            '.word '+','.join(hex(w) for w in row)+'\n' for row in hooks))
        (d/'dynamic_guest_constants.inc').write_text(
            f'#define GT3_STATUS_HI {status>>16:#x}\n'
            f'#define GT3_STATUS_LO {status&0xffff:#x}\n'
            f'#define GT3_ENTRY_HI {entry>>16:#x}\n'
            f'#define GT3_ENTRY_LO {entry&0xffff:#x}\n')
        (d/'layout.ld').write_text(
            'ENTRY(candidate_transaction)\nPHDRS { code PT_LOAD FLAGS(5); }\n'
            f'SECTIONS {{ . = {entry:#x}; .text : {{ *(.text*) }} :code\n'
            '/DISCARD/ : { *(.MIPS.abiflags) *(.reginfo) *(.pdr) *(.comment) *(.got*) } }\n')
        obj,elfp,raw=d/'transaction.o',d/'transaction.elf',d/'transaction.bin'
        subprocess.run(['clang','-target','mipsel-none-elf','-march=mips3','-mabi=32',
            '-mno-abicalls','-fno-pic','-I',str(d),'-c',str(SOURCE),'-o',str(obj)],
            check=True,capture_output=True)
        subprocess.run(['ld.lld','-m','elf32ltsmip','-T',str(d/'layout.ld'),
            str(obj),'-o',str(elfp)],check=True,capture_output=True)
        subprocess.run(['llvm-objcopy','-O','binary','--only-section=.text',
            str(elfp),str(raw)],check=True,capture_output=True)
        transaction=raw.read_bytes()
        if struct.unpack_from('<I',elfp.read_bytes(),24)[0]!=entry:
            raise LateAllocationRejected('unexpected linked transaction entry')
    table=b''.join(struct.pack('<III',*row) for row in hooks)
    if (len(transaction)!=676 or transaction.count(table)!=1 or
            len(adapter)+len(transaction)>=READY_OFFSET or entry>=ready):
        raise LateAllocationRejected('relocated transaction size/table is unexpected')
    code=adapter+transaction
    return {'native_pointer':native_pointer,'arena_bytes':SIZE,
            'code':code,'adapter':adapter,'transaction':transaction,
            'installer':entry,'ready_address':ready,'status_address':status,
            'mailbox':arena.mailbox,'stack':arena.stack,
            'hooks':hooks,'code_sha256':hashlib.sha256(code).hexdigest(),
            'transaction_sha256':hashlib.sha256(transaction).hexdigest(),
            'source_is_original_lost':False,'runtime_execution_verified':False,
            'production_ready':False}
