"""Offline gate for 11 GT3 native-owned, original-SIF pass-through hooks.

This deliberately cannot patch memory or turn on the RPC relay. Every landing
increments a per-call-site counter then jumps to the ORIGINAL SIF function.
The original game's driver call sites and every machine word are checked.
"""
import argparse
import json
from pathlib import Path
import struct

from research.gt3.build_guest import Arena, load_segment
from research.gt3.hook_audit import AuditRejected, _jal
from research.gt3.reloc_hooks import guest_symbols

# Original GT3 USA 1.10 i.LINK driver-only SIF call-site inventory.
CALL_SITES = (0x0026E8F0, 0x0026EA00, 0x0026EA68, 0x0026EAC4,
              0x0026EB04, 0x0026EBF0, 0x0026EC90)
CHECK_SITES = (0x0026E8AC, 0x0026E97C, 0x0026EBB4, 0x0026EC60)
SITES = tuple((a, 'rpc_call', 0x00288B68) for a in CALL_SITES) + \
        tuple((a, 'rpc_check', 0x00288D58) for a in CHECK_SITES)
EXPECTED_NAMES = tuple(f'gt3_sif_passthrough_{i:02d}' for i in range(11))
FIRST_COUNTER_OFFSET = 0xB90


def _elf_base(raw):
    if len(raw) < 84:
        raise AuditRejected('truncated guest ELF')
    phoff, = struct.unpack_from('<I', raw, 28)
    if not 52 <= phoff <= len(raw) - 32:
        raise AuditRejected('truncated program header')
    return struct.unpack_from('<I', raw, phoff + 8)[0]


def manifest(raw, plan):
    base = _elf_base(raw)
    arena = Arena(base, 0x8000)
    _, code = load_segment(raw, arena)
    symbols = guest_symbols(raw, required=EXPECTED_NAMES)
    mailbox = arena.mailbox
    originals = {}
    if type(plan) is not dict or type(plan.get('changes')) is not list:
        raise AuditRejected('invalid original GT3 plan')
    for row in plan['changes']:
        if not isinstance(row, dict) or row.get('reason') not in ('rpc_call', 'rpc_check'):
            continue
        if type(row.get('address')) is not str or type(row.get('original')) is not str:
            raise AuditRejected('invalid original patch row')
        addr, orig = int(row['address'], 16), int(row['original'], 16)
        if addr in originals:
            raise AuditRejected('duplicate original driver call site')
        originals[addr] = (row['reason'], orig)
    if set(originals) != {a for a, _, _ in SITES}:
        raise AuditRejected('wrong set of original GT3 driver call sites')
    hooks = []
    for i, (addr, kind, native_target) in enumerate(SITES):
        reason, orig = originals[addr]
        if reason != kind or orig != _jal(native_target, addr):
            raise AuditRejected(f'original SIF target mismatch at {addr:#x}')
        name = EXPECTED_NAMES[i]
        dest = symbols[name]
        if dest % 4 or not base <= dest < base + len(code):
            raise AuditRejected(f'bad landing address {name}')
        offset = FIRST_COUNTER_OFFSET + 4*i
        instructions = [0x3C0C0000 | (mailbox >> 16)]
        if mailbox & 0xFFFF:
            instructions.append(0x358C0000 | (mailbox & 0xFFFF))
        instructions.extend((0x8D8D0000 | offset, 0x25AD0001,
                             0xAD8D0000 | offset,
                             0x08000000 | ((native_target >> 2) & 0x3FFFFFF), 0))
        start = dest - base
        end = start + 4*len(instructions)
        if end > len(code) or tuple(struct.unpack_from('<'+'I'*len(instructions), code, start)) != tuple(instructions):
            raise AuditRejected(f'pass-through landing machine code mismatch for {name}')
        hooks.append({'address':f'0x{addr:08x}', 'original':f'0x{orig:08x}',
                      'proposed':f'0x{_jal(dest, addr):08x}', 'landing':f'0x{dest:08x}',
                      'counter':f'0x{mailbox+offset:08x}',
                      'original_sif':f'0x{native_target:08x}', 'reason':kind})
    return {'mode':'DRY RUN; stock EE INTERPRETER pass-through observability only',
            'native_arena_base':hex(base),'mailbox':hex(mailbox),
            'driver_sites_verified':len(hooks), 'hooks':hooks,
            'original_sif_preserved':True,'safe_for_production':False,
            'live_write_approved':False, 'native_free_verified':False}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('elf', type=Path, help='combined native_adapter + pass-through ELF')
    parser.add_argument('--plan', type=Path, default=Path(__file__).with_name('native-patch-plan.json'))
    args=parser.parse_args(argv)
    try:
        report=manifest(args.elf.read_bytes(),json.loads(args.plan.read_text()))
    except (OSError, ValueError, KeyError, struct.error) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
