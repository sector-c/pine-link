"""Read-only GT3 USA 1.10 late native-heap ownership and relocation preflight.

Uses a *real* GT3 global-allocator block, not an Arcade subheap address or
an assumed free hole. Generates an offline relocated late-PFIM adapter and
13-hook manifest. No PINE writes, guest execution, bootstrap injection,
installation, race certification, or production permission.
"""
import hashlib
import json
from pathlib import Path

from research.gt3.build_guest import Arena, load_segment
from research.gt3.full_driver_plan import integration_plan
from research.gt3.managed_install import build_late_guest

HEAP_START = 0x004B2C10
HEAP_END = 0x01F00000
GLOBAL_VPTR = 0x00346098
ALLOCATED = 0xFFFFFFFF
SIZE = 0x8000
ALIGN = 64
EARLY_BIND = 0x00102AC8
EARLY_ORIGINAL = 0x0C09B94C


class LateAllocationRejected(ValueError):
    pass


def _parse_word(value):
    if type(value) is int and 0 <= value <= 0xffffffff:
        return value
    if isinstance(value, str) and value.startswith('0x'):
        try:
            result = int(value, 16)
        except ValueError:
            pass
        else:
            if 0 <= result <= 0xffffffff:
                return result
    raise LateAllocationRejected('invalid heap metadata value')


def audit_native_snapshot(snapshot, pointer):
    """Confirm a particular returned pointer is allocated in a complete chain.

    This is evidence of ownership *at the snapshot time only*; PINE reads are
    non-atomic. The allocator must have returned pointer in guest execution.
    """
    if (type(pointer) is not int or pointer % ALIGN or
            not HEAP_START + 16 <= pointer or pointer + SIZE > HEAP_END):
        raise LateAllocationRejected('pointer outside aligned global arena')
    if not isinstance(snapshot, dict) or snapshot.get('errors') != []:
        raise LateAllocationRejected('missing/failed allocator survey')
    obj = snapshot.get('object')
    if (not isinstance(obj, list) or len(obj) != 6 or
            tuple(map(_parse_word, obj))[:3] != (HEAP_START, HEAP_END, HEAP_START) or
            tuple(map(_parse_word, obj))[4:] != (0, GLOBAL_VPTR)):
        raise LateAllocationRejected('not GT3 original initialized global allocator')
    rows = snapshot.get('blocks')
    if (not isinstance(rows, list) or not rows or
            len(rows) != snapshot.get('n') or len(rows) > 20000):
        raise LateAllocationRejected('missing complete address-ordered block chain')
    prior = HEAP_START
    owners = []
    free_count = 0
    for row in rows:
        if not isinstance(row, list) or len(row) != 4:
            raise LateAllocationRejected('invalid native block header')
        start, end, pf, nf = (_parse_word(v) for v in row)
        if start != prior or not (start + 16 <= end <= HEAP_END) or end % 16:
            raise LateAllocationRejected('broken native block chain')
        if (pf == ALLOCATED) != (nf == ALLOCATED):
            raise LateAllocationRejected('torn allocated/free marker')
        if pf == ALLOCATED:
            owners.append((start + 16, end - start - 16))
        else:
            free_count += 1
        prior = end
    if prior != HEAP_END or len(owners) != len(snapshot.get('alloc', [])) or free_count != len(snapshot.get('free', [])):
        raise LateAllocationRejected('incomplete or mismatched native heap survey')
    if [list(pair) for pair in owners] != [[_parse_word(p), n] for p, n in snapshot['alloc']]:
        raise LateAllocationRejected('allocation table contradicts header chain')
    matching = [(base, n) for base, n in owners if base == pointer]
    if len(matching) != 1 or matching[0][1] < SIZE:
        raise LateAllocationRejected('returned native block not marked allocated')
    if pointer not in [_parse_word(p) for p, n in snapshot.get('32k', []) if n == SIZE]:
        raise LateAllocationRejected('native allocation size attestation missing')
    fingerprint = hashlib.sha256(json.dumps(rows, separators=(',', ':')).encode('ascii')).hexdigest()
    return {'pointer': f'0x{pointer:08x}', 'bytes': matching[0][1],
            'header': f'0x{pointer-16:08x}', 'block_count': len(rows),
            'allocated_blocks': len(owners), 'chain_sha256': fingerprint,
            'native_allocator_marked_allocated': True,
            'snapshot_is_atomic': False, 'runtime_lifetime_qualified': False,
            'safe_to_install': False}


def audit_arcade_cycle(first, title, second, *, pointer, arcade_backing):
    audits = [audit_native_snapshot(s, pointer) for s in (first, title, second)]
    if (audits[0]['chain_sha256'] != audits[2]['chain_sha256'] or
            audits[0]['chain_sha256'] == audits[1]['chain_sha256']):
        raise LateAllocationRejected('Arcade exit/reentry chain did not match observed lifecycle')
    for i, sample in enumerate((first, title, second)):
        allocated = {_parse_word(p) for p, _ in sample['alloc']}
        if (arcade_backing in allocated) != (i != 1):
            raise LateAllocationRejected('Arcade subheap ownership lifecycle differs')
        if pointer == arcade_backing:
            raise LateAllocationRejected('persistent pointer cannot be menu subheap')
    return {'stages': dict(zip(('arcade_first','title','arcade_second'), audits)),
            'persistent_native_block_survives_one_arcade_cycle': True,
            'arcade_subheap_reallocated': True, 'live_installer_qualified': False,
            'no_pnach_bootstrap_qualified': False}


def build_relocated_adapter(pointer, *, builder=build_late_guest):
    """Compile native EE adapter at a guest-returned pointer, not fixed RAM."""
    if (type(pointer) is not int or pointer % ALIGN or
            pointer < HEAP_START + 16 or pointer + SIZE > HEAP_END):
        raise LateAllocationRejected('invalid proposed native allocation')
    arena = Arena(pointer, SIZE)
    elf = builder(arena)
    entry, code = load_segment(elf, arena)
    stock = json.loads(Path(__file__).with_name('native-patch-plan.json').read_text())
    plan = integration_plan(elf, stock, worker_entry='late-pfim')
    original_binding = [h for h in plan['hooks'] if int(h['address'],16) == EARLY_BIND]
    if (len(original_binding) != 1 or
            int(original_binding[0]['original'],16) != EARLY_ORIGINAL):
        raise LateAllocationRejected('early binding site mismatch')
    hooks = [(int(h['address'],16), int(h['original'],16), int(h['proposed'],16))
             for h in plan['hooks'] if int(h['address'],16) != EARLY_BIND]
    if (len(hooks) != 13 or len({a for a, _, _ in hooks}) != 13 or
            len(code) > 0x1000 or entry < pointer or entry >= pointer + len(code) or
            arena.stack + 0x4000 > pointer + SIZE):
        raise LateAllocationRejected('relocated native adapter violates arena contract')
    return {'arena_base':f'0x{pointer:08x}', 'arena_bytes': SIZE,
            'mailbox':f'0x{arena.mailbox:08x}', 'stack':f'0x{arena.stack:08x}',
            'entry':f'0x{entry:08x}', 'adapter_bytes':len(code),
            'adapter_sha256':hashlib.sha256(code).hexdigest(),
            'preserved_early_binding':f'0x{EARLY_BIND:08x}',
            'hooks':tuple(hooks), 'guest_transaction_relocated': False,
            'no_pnach_bootstrap_qualified':False, 'safe_to_install':False}
