"""Read-only original-media preflight for the lost GT3 permanent CORE gate.

A zero span is a placement lead, not permission to put executable code there.
The scan deliberately does not emit a patch or attach to an emulator.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from research.gt3.automatic_install_contract import derive_inventory
from research.gt3.hook_audit import load_original_core

BASE = 0x00100000
CORE_SHA = 'e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645'
PACKED_SHA = 'fdcea2aa43231873592adee0fb96499f2e40979e0269191af1eafcf95da12b0b'
BOOT_SHA = '00a9bec4b54ff2557c3f362de935d4416456f6a979bcd15db94ca500720c7d3b'
CANDIDATE = (0x0028E760, 0x0028E780)
DISPATCH = 0x001152CC
ORIGINAL_DISPATCH = 0x0C0453F0
DELAY = 0x0200202D
FLUSH_VENEER = (0x00285EE0, (0x24030064, 0x0000000C, 0x03E00008, 0))


def word(image, address):
    offset = address - BASE
    if offset % 4 or not 0 <= offset <= len(image) - 4:
        raise ValueError('word outside decoded CORE')
    return struct.unpack_from('<I', image, offset)[0]


def direct_references(image, start, end, *, scan_end):
    """Conservative aligned scan; data may yield false positives."""
    if not BASE <= start < end <= BASE + len(image) or (start | end | scan_end) & 3:
        raise ValueError('invalid candidate or scan bounds')
    if not BASE <= scan_end <= BASE + len(image):
        raise ValueError('invalid scan end')
    branches, literals = [], []
    for offset, (w,) in enumerate(struct.iter_unpack('<I', image[:len(image)//4*4])):
        pc = BASE + offset * 4
        if start <= w < end:
            literals.append(hex(pc))
        if pc >= scan_end:
            continue
        op = w >> 26
        target = None
        if op in (2, 3):
            target = ((pc + 4) & 0xF0000000) | ((w & 0x3FFFFFF) << 2)
        elif op in (1, 4, 5, 6, 7, 20, 21, 22, 23):
            imm = w & 0xFFFF
            target = pc + 4 + 4 * (imm - 0x10000 if imm & 0x8000 else imm)
        if target is not None and start <= target < end:
            branches.append(hex(pc))
    return {'direct_branch_sources': branches, 'literal_pointer_sources': literals}


def audit(boot, image):
    if hashlib.sha256(boot).hexdigest() != BOOT_SHA:
        raise ValueError('original boot digest mismatch')
    if hashlib.sha256(image).hexdigest() != CORE_SHA:
        raise ValueError('original decoded CORE digest mismatch')
    inventory = derive_inventory()
    entries = inventory['hooks'] + [inventory['preserved_early_binding']]
    for h in entries:
        if word(image, int(h['address'], 16)) != int(h['original'], 16):
            raise ValueError('original hook inventory mismatch')
    if (word(image, DISPATCH), word(image, DISPATCH+4)) != (ORIGINAL_DISPATCH, DELAY):
        raise ValueError('original menu dispatch mismatch')
    address, expected = FLUSH_VENEER
    if tuple(word(image, address+4*i) for i in range(len(expected))) != expected:
        raise ValueError('cache syscall veneer mismatch')
    start, end = CANDIDATE
    if any(image[start-BASE:end-BASE]):
        raise ValueError('candidate is not zero filled')
    # The preceding two words form jr ra + stack restoration. This and the
    # following pointer-like data are clues, not a verified section boundary.
    if (word(image, start-8), word(image, start-4)) != (0x03E00008, 0x27BD0050):
        raise ValueError('candidate predecessor changed')
    references = direct_references(image, start, end, scan_end=start)
    return {'original_boot_verified': True, 'original_core_verified': True,
            'original_hook_words_verified': len(entries),
            'dispatch_and_delay_verified': True, 'cache_veneer_verified': True,
            'cache_execution_verified': False,
            'candidate': {'start': hex(start), 'end_exclusive': hex(end),
                          'bytes': end-start, 'zero_filled': True,
                          'preceding_return_verified': True,
                          'branch_scan_end_exclusive': hex(start), **references,
                          'static_reference_scan_clear': not any(references.values()),
                          'placement_qualified': False},
            'limitations': ['no authenticated section boundary or indirect reference proof',
                            'no runtime ownership or lifetime proof',
                            'no gate byte sequence or cache execution proof'],
            'safe_to_install': False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('boot', type=Path)
    p.add_argument('core', type=Path, help='private original compressed CORE.GT3')
    a = p.parse_args()
    print(json.dumps(audit(a.boot.read_bytes(), load_original_core(a.core, PACKED_SHA)), indent=2))


if __name__ == '__main__':
    main()
