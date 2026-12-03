"""Compile a new offline GT3 guest transaction candidate, never install it.

Entry/layout and failure state are proposed, not the historical lost bytes.
The assembly uses the exact late-PFIM plan from the recovered contract.
"""
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile

from research.gt3.automatic_install_contract import ADAPTER_BASE, STATUS_ADDR, derive_inventory

ENTRY = ADAPTER_BASE + 1792
READY = STATUS_ADDR - 4
SOURCE = Path(__file__).with_name('guest') / 'automatic_transaction_candidate.S'


def build_candidate():
    plan = derive_inventory()
    rows = tuple(tuple(int(h[k],16) for k in ('address','original','proposed')) for h in plan['hooks'])
    if len(rows) != 13 or len({r[0] for r in rows}) != 13:
        raise ValueError('unexpected candidate table')
    with tempfile.TemporaryDirectory(prefix='gt3-transaction-') as temp:
        d = Path(temp)
        (d/'transaction_rows.inc').write_text(''.join('.word '+','.join(hex(w) for w in row)+'\n' for row in rows))
        (d/'layout.ld').write_text('ENTRY(candidate_transaction)\nPHDRS { code PT_LOAD FLAGS(5); }\n'
            'SECTIONS { . = '+hex(ENTRY)+'; .text : { *(.text*) } :code\n'
            '/DISCARD/ : { *(.MIPS.abiflags) *(.reginfo) *(.pdr) *(.comment) *(.got*) } }\n')
        obj, elf, raw = d/'transaction.o', d/'transaction.elf', d/'transaction.bin'
        subprocess.run(['clang','-target','mipsel-none-elf','-march=mips3','-mabi=32',
                        '-mno-abicalls','-fno-pic','-I',str(d),'-c',str(SOURCE),'-o',str(obj)],check=True)
        subprocess.run(['ld.lld','-m','elf32ltsmip','-T',str(d/'layout.ld'),str(obj),'-o',str(elf)],check=True)
        subprocess.run(['llvm-objcopy','-O','binary','--only-section=.text',str(elf),str(raw)],check=True)
        code = raw.read_bytes()
        if struct.unpack_from('<I',elf.read_bytes(),24)[0] != ENTRY:
            raise ValueError('unexpected candidate entry')
    if not code or len(code)%4 or ENTRY+len(code)>READY:
        raise ValueError('candidate overlaps readiness/status or has invalid alignment')
    table = b''.join(struct.pack('<III',*row) for row in rows)
    if code.count(table)!=1:
        raise ValueError('candidate table mismatch')
    return {'entry':ENTRY,'ready_address':READY,'status_address':STATUS_ADDR,
            'code':code,'hooks':rows,'sha256':hashlib.sha256(code).hexdigest(),
            'historical_source_recovered':False,'live_execution_verified':False,
            'safe_to_install':False}
