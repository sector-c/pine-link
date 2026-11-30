"""Research-only PCSX2 EE-thread preconditioned one-shot GT3 hook activation.

This generates patch text; it NEVER writes PINE, modifies a .pnach file or
controls an emulator. Conditional activation is not guest heap ownership,
atomic rollback, IOP exclusion, or a safe unattended non-owned installer.
"""
from dataclasses import dataclass
import struct
from research.gt3.observe_stock import SIGNATURES, WATCHES
from research.gt3.native_boundary import _CONTEXT, _FIELDS, _ORIGINAL_PFWE, _PFWE


class ActivationRejected(ValueError):
    pass


@dataclass(frozen=True)
class ActivationPatch:
    text: str
    marker: int
    hook_count: int
    conditions: int


def render_vsync_activation(prepared, *, watches, stage_count=5):
    """Return opt-in native patch syntax, fail closed for wrong GT3 profile.

    Requires an external exact content verification of the linked stage, plus
    independently verified zero activation marker. The patch checks selected
    bytes/fields at actual EE-thread VSync execution, then writes all hooks
    consecutively and marks completion last. An incomplete/uncertain result
    must NEVER be restored or retried automatically on a non-owned guest.
    """
    allocation = prepared.allocation
    base, code = allocation.base, prepared.code
    if (type(base) is not int or base % 64 or not 0x00400000 <= base <= 0x01eff000 or
            not isinstance(code, bytes) or len(code) != 2736 or
            len(prepared.hooks) != 14 or type(stage_count) is not int or stage_count != 5):
        raise ActivationRejected('unsupported exact GT3 staged adapter build')
    if (not isinstance(watches, (tuple, list)) or len(watches) != len(WATCHES) or
            tuple(watches[0:1] + watches[2:]) != (0, 0, 0, 0) or
            type(watches[1]) is not int or not 0 < watches[1] <= 0xffffffff):
        raise ActivationRejected('original GT3 pre-link state required')
    progress, marker = base + 0xffc, base + 0xff8
    if base + len(code) > marker:
        raise ActivationRejected('linked code overlaps activation marker')
    expected = {}
    def expected_word(addr, value):
        if (type(addr) is not int or addr % 4 or not 0x00100000 <= addr <= 0x01fffffc or
                type(value) is not int or not 0 <= value <= 0xffffffff):
            raise ActivationRejected('invalid EE original/candidate word')
        old = expected.get(addr)
        if old is not None and old != value:
            raise ActivationRejected('conflicting staged activation preconditions')
        expected[addr] = value
    # The two marker words have to be zero at admission; the stage marker must
    # have completed all chunks before the first integration hook is changed.
    expected_word(marker, 0)
    expected_word(progress, stage_count)
    expected_word(_CONTEXT + _FIELDS['server_id'], _PFWE)
    expected_word(_CONTEXT + _FIELDS['server_handler'], _ORIGINAL_PFWE)
    for addr, value in allocation.replacements.items():
        expected_word(addr, value)
    for addr, value in SIGNATURES:
        expected_word(addr, value)
    for (_, addr), value in zip(WATCHES, watches):
        expected_word(addr, value)
    # A small cross-section of the linked image helps reject a stale/missing
    # stage, but is NOT an attested whole-image digest or reset epoch.
    for offset in (0, 4, 0x40, 0x200, 0x600, 0xaac):
        expected_word(base+offset, struct.unpack_from('<I', code, offset)[0])
    hooks = []
    for addr, original, proposed in prepared.hooks:
        expected_word(addr, original)
        if type(proposed) is not int or proposed == original or not 0 <= proposed <= 0xffffffff:
            raise ActivationRejected('invalid or no-op hook')
        hooks.append((addr, proposed))
    if (len({addr for addr, _ in hooks}) != 14 or
            any(addr in (progress, marker) for addr, _ in hooks) or
            set(range(base,base+len(code),4)).intersection(expected.keys()-set((base+off) for off in (0,4,0x40,0x200,0x600,0xaac)))):
        raise ActivationRejected('conflicting native hook or image addresses')
    # D-type conditions compare 16-bit values on the emulator CPU thread.
    conditions = [(addr, value & 0xffff) for addr, value in expected.items()]
    conditions.extend((addr+2,value >> 16) for addr,value in expected.items())
    commands = hooks + [(marker, 1)]
    if len(conditions) + len(commands) > 255:
        raise ActivationRejected('single VSync conditional batch too large')
    lines=['gametitle=GT3 USA 1.10 research conditional 14-hook activation']
    for i, (addr, half) in enumerate(conditions):
        skip = len(conditions)-i-1+len(commands)
        if not 1 <= skip <= 255:
            raise ActivationRejected('D-code skip out of range')
        lines.append(f'patch=1,EE,{0xd0000000|addr:08X},extended,{(skip<<24)|half:08X}')
    lines.extend(f'patch=1,EE,{0x20000000|addr:08X},extended,{word:08X}' for addr,word in commands)
    return ActivationPatch('\n'.join(lines)+'\n',marker,len(hooks),len(conditions))
