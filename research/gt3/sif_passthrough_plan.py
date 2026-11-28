"""Static GT3 US 1.10 SIF pass-through manifest derived from real ELF symbols.

Read-only. This does NOT install hooks, establish JIT cache coherency, or
claim that an instrumented site was executed by the stock game.
"""
import argparse
import json
from pathlib import Path
import struct
from research.gt3.build_guest import Arena, load_segment
from research.gt3.hook_audit import AuditRejected, RPC_TARGETS, _jal, _original_word
from research.gt3.reloc_hooks import guest_symbols

STUBS = tuple(f'gt3_sif_passthrough_{i:02d}' for i in range(11))


def manifest(raw, plan):
    if type(plan) is not dict or type(plan.get('changes')) is not list:
        raise AuditRejected('invalid GT3 original-core manifest')
    if len(raw) < 84:
        raise AuditRejected('truncated MIPS guest executable')
    phoff = struct.unpack_from('<I', raw, 28)[0]
    if phoff + 32 > len(raw):
        raise AuditRejected('invalid ELF program header')
    base = struct.unpack_from('<I', raw, phoff + 8)[0]
    entry, code = load_segment(raw, Arena(base, 0x8000))
    syms = guest_symbols(raw, required=STUBS)
    rows = [r for r in plan['changes'] if r.get('reason') in ('rpc_call', 'rpc_check')]
    if len(rows) != 11 or len(set(r['address'] for r in rows)) != 11:
        raise AuditRejected('expected eleven distinct GT3 SIF calls')
    patches = []
    kinds = []
    for n, (row, sym) in enumerate(zip(rows, STUBS)):
        kind = row['reason']
        where = _original_word(row, 'address')
        old = _original_word(row, 'original')
        if kind not in ('rpc_call', 'rpc_check') or not 0x0026e800 <= where < 0x0026ed00:
            raise AuditRejected('out-of-driver SIF call')
        if old != _jal(RPC_TARGETS[kind], where):
            raise AuditRejected('incorrect original SIF target')
        dest = syms[sym]
        if not base <= dest < base + len(code) or dest % 4:
            raise AuditRejected('stub outside owned executable segment')
        new = _jal(dest, where)
        if new == old:
            raise AuditRejected('no-op SIF trampoline')
        patches.append({'address':f'0x{where:08x}',
                        'original':f'0x{old:08x}',
                        'proposed':f'0x{new:08x}',
                        'symbol':kind,
                        'stub_symbol':sym,
                        'counter_offset':f'0x{0xb90+n*4:03x}'})
        kinds.append(kind)
    if kinds.count('rpc_call') != 7 or kinds.count('rpc_check') != 4:
        raise AuditRejected('wrong GT3 driver call/check split')
    return {'scope':'offline pass-through only, not production RPC redirection',
            'base':hex(base), 'code_bytes':len(code),
            'site_count':len(patches), 'sites':patches,
            'safe_to_install':False, 'observed_live_site_count':0}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('elf', type=Path)
    p.add_argument('--plan', type=Path, default=Path(__file__).with_name('native-patch-plan.json'))
    args = p.parse_args()
    print(json.dumps(manifest(args.elf.read_bytes(), json.loads(args.plan.read_text())), indent=2))


if __name__ == '__main__':
    main()
