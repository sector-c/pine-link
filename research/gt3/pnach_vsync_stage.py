"""Research-only chained PCSX2 VSync patch text for prepared GT3 native code.

No emulator, file or guest writes. The original five independent chunks had
an unsafe completion-marker race: skipping a middle chunk could still allow
the last chunk to write a completed first instruction. Chained markers ensure
that a later chunk cannot run unless its predecessor committed. They are NOT
an atomic native-heap reservation, host/IOP quiescence or recovery contract.

D-code predicates and writes must be EXTENDED instructions on stock PCSX2
2.9.129. Each failing predicate skips <=255 following EXTENDED operations.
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
    progress_marker: int
    completed_stage: int


def render_vsync_stage(prepared, *, watches):
    """Render a *candidate* EE CPU-thread stage; never authorize its use.

    The caller must independently verify that the proposed arena and progress
    marker start zero. A successful marker only reports all chunks were
    attempted; exact code, metadata and hook readback remains mandatory.
    An inconsistent partial stage is quarantined, NEVER rolled back or
    reactivated automatically on a non-owned VM.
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
    # The ELF load segment is <=0x1000 bytes. This unused final code-page word
    # is inside the proposed arena, *outside* the linked instruction image.
    # The guest cannot use it; admission must separately verify it is zero.
    marker = base + 0xffc
    if base + len(code) > marker or base + 0x1000 > 0x02000000:
        raise PnachRejected('linked code overlaps native staging progress marker')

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
    if (base in original or marker in original or
            code_addrs.intersection(original) or
            code_addrs.intersection(allocation.replacements) or
            marker in allocation.replacements or
            len({a for a, _, _ in prepared.hooks}) != 14):
        raise PnachRejected('native image or progress marker overlaps original metadata or hooks')

    rows = [(base+off, word[0]) for off, word in zip(
        range(4, len(code), 4), struct.iter_unpack('<I', code[4:]))]
    rows += list(allocation.replacements.items())
    rows.append((base, sentinel_word))
    if len(rows) != 695 or len({a for a, _ in rows}) != 695:
        raise PnachRejected('unexpected GT3 linked image layout')

    original_checks = [(base, 0)]
    for a, value in original.items():
        original_checks.extend(((a, value & 0xffff), (a+2, value >> 16)))
    # Two more checks for the per-chunk progress marker. The marker is set
    # LAST in each chunk, after all of that chunk's data writes.
    nchecks = len(original_checks) + 2
    limit = 250 - nchecks - 1  # the extra write is the marker commit
    if not 30 <= limit <= 240:
        raise PnachRejected('precondition count exceeds bounded skip capacity')
    chunks = [rows[i:i+limit] for i in range(0, len(rows), limit)]
    if not 2 <= len(chunks) < 0x10000:
        raise PnachRejected('unsupported native patch stage count')
    lines = ['gametitle=GT3 USA v1.10 research chained native stage']
    for index, chunk in enumerate(chunks):
        checks = original_checks + [(marker, index), (marker+2, 0)]
        writes = chunk + [(marker, index+1)]
        for i, (addr, halfword) in enumerate(checks):
            skip = len(checks) - i - 1 + len(writes)
            if not 1 <= skip <= 255:
                raise PnachRejected('extended conditional skip counter overflow')
            lines.append(f'patch=1,EE,{0xd0000000|addr:08X},extended,{(skip<<24)|halfword:08X}')
        lines.extend(f'patch=1,EE,{0x20000000|addr:08X},extended,{word:08X}'
                     for addr, word in writes)
    return PnachStage('\n'.join(lines)+'\n', len(original), len(chunks),
                      len(rows), base, sentinel_word, marker, len(chunks))
