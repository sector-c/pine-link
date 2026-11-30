"""Produce *research-only* PCSX2 native VSync patch text for a Prepared GT3 guest.

No PINE writes, file writes, emulator controls or installation authority.
All 43 source-profile preconditions are checked on the PCSX2 EE CPU thread
before every <=163-command chunk. The first adapter word is committed last,
so later VSyncs skip the entire batch. The code is a demonstrated alternative
to the previous repeating raw pnach, not transactional heap allocation.

Stock 2.9.129 Patch.cpp uses D-code comparisons to skip EXTENDED commands,
not plain WORD commands. Each skip is <=255, matching the live experiment.
"""
from dataclasses import dataclass
import struct

from research.gt3.observe_stock import SIGNATURES, WATCHES


class PnachRejected(ValueError):
    pass


@dataclass(frozen=True)
class PnachStage:
    text: str
    precondition_words: int
    guarded_chunks: int
    stage_words: int
    sentinel: int
    completed_word: int


def render_vsync_stage(prepared, *, watches):
    """Render verified prelink image/heap edits, never authorize application.

    Preconditions are from the caller's exact paused original guest snapshot.
    The caller must independently verify the source VM/heap/anchors again,
    arrange an emulator-native patch reload and verify the post-load state.
    An external PINE snapshot and these checks are not an atomic lease.
    """
    allocation = prepared.allocation
    base, code = allocation.base, prepared.code
    if (type(base) is not int or base % 64 or not 0x00400000 <= base <= 0x01f00000
            or not isinstance(code, bytes) or len(code) != 2736 or len(code) % 4
            or len(prepared.hooks) != 14 or len(watches) != len(WATCHES)):
        raise PnachRejected('exact prepared original GT3 STATUS-ACK profile required')
    sentinel_word = struct.unpack_from('<I', code)[0]
    if (sentinel_word & 0xffff) == 0:
        raise PnachRejected('first linked instruction is not a valid one-shot marker')

    def check_word(addr, value):
        if (type(addr) is not int or addr % 4 or not 0 <= addr <= 0x01fffffc
                or type(value) is not int or not 0 <= value <= 0xffffffff):
            raise PnachRejected('invalid EE word address or value')

    original = {}
    def add_original(a, v):
        check_word(a, v)
        if a in original and original[a] != v:
            raise PnachRejected('contradictory original native state')
        original[a] = v

    if (type(watches[0]) is not int or watches[0] != 0 or
            type(watches[1]) is not int or watches[1] == 0 or
            any(type(v) is not int or v != 0 for v in watches[2:])):
        raise PnachRejected('original initialized, unlinked state required')
    if len(allocation.original) != len(allocation.replacements) or len(allocation.original) != 11:
        raise PnachRejected('expected exact 11-edit native heap candidate')
    if set(allocation.original) != set(allocation.replacements):
        raise PnachRejected('allocator original/update inventory differs')
    for a, v in allocation.original.items():
        add_original(a, v)
    for a, old, new in prepared.hooks:
        add_original(a, old)
        check_word(a, new)
    for a, word in SIGNATURES:
        add_original(a, word)
    for (_, a), value in zip(WATCHES, watches):
        add_original(a, value)
    for a, value in allocation.replacements.items():
        check_word(a, value)

    code_addrs = set(range(base, base+len(code), 4))
    if (base in original or code_addrs.intersection(original)
            or code_addrs.intersection(allocation.replacements)
            or len({a for a, _, _ in prepared.hooks}) != 14):
        raise PnachRejected('native staged image overlaps live original metadata or hooks')
    # No native allocator metadata is touched until the last guarded chunk;
    # no guest EE instruction can execute between commands in a VSync batch.
    # First word remains zero until the *final* write, gating later VSyncs.
    rows = [(base+off, word[0]) for off, word in zip(
        range(4, len(code), 4), struct.iter_unpack('<I', code[4:]))]
    rows += list(allocation.replacements.items())
    rows.append((base, sentinel_word))
    if len(rows) != 695 or len({a for a, _ in rows}) != 695:
        raise PnachRejected('unexpected GT3 linked image layout')

    checks = [(base, 0)]
    for a, value in original.items():
        checks.extend(((a, value & 0xffff), (a+2, value >> 16)))
    # The D code uses an 8-bit skip count for following EXTENDED entries.
    limit = 250 - len(checks)
    if not 30 <= limit <= 240:
        raise PnachRejected('precondition count exceeds bounded skip capacity')
    lines = ['gametitle=GT3 USA v1.10 research one-shot native stage']
    groups = 0
    for offset in range(0, len(rows), limit):
        group = rows[offset:offset+limit]
        for i, (addr, halfword) in enumerate(checks):
            skip = len(checks) - i - 1 + len(group)
            if not 1 <= skip <= 255:
                raise PnachRejected('extended conditional skip counter overflow')
            lines.append(f'patch=1,EE,{0xd0000000|addr:08X},extended,{(skip<<24)|halfword:08X}')
        lines.extend(f'patch=1,EE,{0x20000000|addr:08X},extended,{word:08X}'
                     for addr, word in group)
        groups += 1
    return PnachStage('\n'.join(lines)+'\n', len(original), groups,
                      len(rows), base, sentinel_word)
