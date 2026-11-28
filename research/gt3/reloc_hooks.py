"""Compute an OFFLINE-ONLY, symbol-derived GT3 driver RPC hook manifest.

No emulator connection or memory writes. The active game hook boundary, guest
thread lifetime, cache synchronization and native allocator remain unqualified.
"""
import argparse
import json
from pathlib import Path
import struct
import sys

# Support both direct script invocation and python -m research.gt3.reloc_hooks.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from research.gt3.build_guest import Arena, load_segment
from research.gt3.hook_audit import AuditRejected, RPC_TARGETS, _jal, _original_word

REQUIRED = ('rpc_call', 'rpc_check', 'callback_pump', 'native_ignore', 'native_bind', 'native_worker')


def guest_symbols(raw, required=REQUIRED):
    required = tuple(required)
    if not required or len(required) != len(set(required)):
        raise AuditRejected('invalid required guest symbol set')
    if len(raw) < 52 or raw[:6] != b'\x7fELF\x01\x01':
        raise AuditRejected('expected little-endian ELF32')
    if struct.unpack_from('<HH', raw, 16) != (2, 8):
        raise AuditRejected('expected ET_EXEC MIPS')
    e_shoff = struct.unpack_from('<I', raw, 32)[0]
    e_shentsize, e_shnum = struct.unpack_from('<HH', raw, 46)
    if e_shentsize < 40 or not 1 <= e_shnum < 256 or e_shoff + e_shnum * e_shentsize > len(raw):
        raise AuditRejected('invalid ELF section table')
    headers = [struct.unpack_from('<10I', raw, e_shoff + i * e_shentsize)
               for i in range(e_shnum)]
    found = {}
    for hdr in headers:
        _, typ, _, _, offset, size, link, _, _, entsize = hdr
        if typ != 2:
            continue
        if not 0 <= link < e_shnum or entsize < 16 or size % entsize or offset + size > len(raw):
            raise AuditRejected('invalid ELF symbol table')
        st = headers[link]
        if st[1] != 3 or st[4] + st[5] > len(raw):
            raise AuditRejected('invalid ELF symbol strings')
        names = raw[st[4]:st[4]+st[5]]
        for pos in range(offset, offset+size, entsize):
            name_offset, value, _, _, _, section_index = struct.unpack_from('<IIIBBH', raw, pos)
            if name_offset >= len(names):
                raise AuditRejected('invalid ELF symbol name offset')
            end = names.find(b'\0', name_offset)
            if end == -1:
                raise AuditRejected('unterminated ELF symbol name')
            name = names[name_offset:end].decode('utf-8')
            if name not in required:
                continue
            if name in found or section_index == 0:
                raise AuditRejected(f'duplicate or undefined guest symbol {name}')
            found[name] = value
    if set(found) != set(required):
        raise AuditRejected(f'missing guest symbols {sorted(set(required)-set(found))}')
    return found


def proposed_rpc_hooks(raw, plan):
    if type(plan) is not dict or not isinstance(plan.get('changes'), list):
        raise AuditRejected('invalid patch plan')
    if len(raw) < 84:
        raise AuditRejected('truncated guest executable')
    phoff, = struct.unpack_from('<I', raw, 28)
    if phoff + 32 > len(raw):
        raise AuditRejected('truncated guest program header')
    base, = struct.unpack_from('<I', raw, phoff+8)
    arena = Arena(base, 0x8000)
    entry, code = load_segment(raw, arena)
    symbols = guest_symbols(raw)
    if symbols['native_bind'] != entry or any(not base <= value < base + len(code) for value in symbols.values()):
        raise AuditRejected('guest symbols outside executable segment')
    hooks = []
    for row in plan['changes']:
        if row.get('reason') not in ('rpc_call', 'rpc_check'):
            continue
        where = _original_word(row, 'address')
        original = _original_word(row, 'original')
        if not 0x0026E800 <= where < 0x0026ED00:
            raise AuditRejected('RPC hook outside native GT3 driver')
        if original != _jal(RPC_TARGETS[row['reason']], where):
            raise AuditRejected('original RPC call target does not match GT3 1.10')
        replacement = _jal(symbols[row['reason']], where)
        if replacement == original:
            raise AuditRejected('hook would not redirect the native RPC call')
        hooks.append({'address': f'0x{where:08x}',
                      'original': f'0x{original:08x}',
                      'proposed': f'0x{replacement:08x}',
                      'symbol': row['reason']})
    if len(hooks) != 11 or len({h['address'] for h in hooks}) != 11:
        raise AuditRejected('expected 11 distinct original GT3 driver hook sites')
    return {
        'mode': 'OFFLINE DRY RUN; never apply without native allocation, safe execution and restoration',
        'guest_base': hex(base),
        'guest_entry': hex(entry),
        'guest_symbols': {k: hex(v) for k, v in sorted(symbols.items())},
        'scoped_rpc_hooks': hooks,
        'not_included': 'global SIF, heap patch, callback suppression, worker bootstrap',
        'safe_to_install': False,
    }


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('elf', type=Path, help='offline-built GT3 guest ELF')
    p.add_argument('--plan', type=Path, default=Path(__file__).with_name('native-patch-plan.json'))
    args=p.parse_args(argv)
    try:
        result=proposed_rpc_hooks(args.elf.read_bytes(), json.loads(args.plan.read_text()))
    except (OSError, ValueError, KeyError, struct.error) as exc:
        p.error(str(exc))
    print(json.dumps(result,indent=2))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
