"""Offline machine-code audit for per-site GT3 native-owned SIF argument tracing.

Only a trace of original game calls: a successful audit does NOT authorize
running hooks, executing native code, redirecting RPC, or freeing memory.
The exact register writes and final ORIGINAL SIF jump must match the
compiled ELF. Never use it to infer a coherent, atomic guest frame.
"""
import argparse
import json
from pathlib import Path
import struct

from research.gt3.build_guest import Arena, load_segment
from research.gt3.hook_audit import AuditRejected, _jal
from research.gt3.reloc_hooks import guest_symbols
from research.gt3.sif_passthrough import SITES, _elf_base, FIRST_COUNTER_OFFSET

NAMES=tuple(f'gt3_sif_trace_{i:02d}' for i in range(11))
TRACE_START=0xC00
TRACE_STRIDE=0x40


def trace_manifest(raw, plan):
    base=_elf_base(raw)
    arena=Arena(base,0x8000)
    _, code=load_segment(raw,arena)
    symbols=guest_symbols(raw,required=NAMES)
    if type(plan) is not dict or type(plan.get('changes')) is not list:
        raise AuditRejected('invalid GT3 patch plan')
    originals={}
    for row in plan['changes']:
        if type(row) is not dict or row.get('reason') not in ('rpc_call','rpc_check'):
            continue
        try:
            a=int(row['address'],16)
            v=int(row['original'],16)
        except (KeyError,TypeError,ValueError) as exc:
            raise AuditRejected('invalid original GT3 SIF word') from exc
        if a in originals:
            raise AuditRejected('duplicate original SIF site')
        originals[a]=(row['reason'],v)
    if set(originals) != {a for a,_,_ in SITES}:
        raise AuditRejected('incorrect original GT3 driver scope')
    out=[]
    for i,(address,reason,target) in enumerate(SITES):
        if originals[address] != (reason,_jal(target,address)):
            raise AuditRejected(f'wrong original native SIF target {address:#x}')
        at=TRACE_START+TRACE_STRIDE*i
        counter=FIRST_COUNTER_OFFSET+4*i
        ins=[0x3C0C0000 | (arena.mailbox>>16)]
        if arena.mailbox&0xffff:
            ins.append(0x358C0000 | (arena.mailbox&0xffff))
        ins.extend(0xAD800000 | (reg<<16) | (at+4*(reg-4))
                   for reg in range(4,12))
        ins.extend((0x0000000F, 0x8D8D0000|counter,
                    0x25AD0001, 0xAD8D0000|counter,
                    0x08000000|((target>>2)&0x03FFFFFF), 0))
        landing=symbols[NAMES[i]]
        offset=landing-base
        if landing%4 or not 0<=offset<=len(code)-4*len(ins):
            raise AuditRejected(f'trace landing outside executable {NAMES[i]}')
        actual=struct.unpack_from('<'+'I'*len(ins),code,offset)
        if actual != tuple(ins):
            raise AuditRejected(f'unexpected trace MIPS machine words at {NAMES[i]}')
        out.append({'original_call':f'0x{address:08x}',
                    'original_word':f'0x{originals[address][1]:08x}',
                    'trace_landing':f'0x{landing:08x}',
                    'proposed_word':f'0x{_jal(landing,address):08x}',
                    'original_sif':f'0x{target:08x}',
                    'count_word':f'0x{arena.mailbox+counter:08x}',
                    'last_reg_args':f'0x{arena.mailbox+at:08x}',
                    'reason':reason})
    return {'mode':'OFFLINE AUDIT; original SIF preserved, last-call args only',
            'arena':hex(arena.base),'original_rpc_sites':len(out),
            'hooks':out,'safe_for_production':False,
            'guest_jit_coherence_verified':False,
            'live_write_authorized':False}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('elf',type=Path)
    p.add_argument('--plan',type=Path,default=Path(__file__).with_name('native-patch-plan.json'))
    a=p.parse_args(argv)
    try:
        v=trace_manifest(a.elf.read_bytes(),json.loads(a.plan.read_text()))
    except (OSError,KeyError,ValueError,struct.error) as exc:
        p.error(str(exc))
    print(json.dumps(v,indent=2))


if __name__=='__main__':
    main()
