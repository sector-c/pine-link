"""Opt-in, offline ONLY research plan for native PFWE MESSAGE/RESET calling ABI.

For a fresh, *owned/disposable* GT3 USA v1.10 native STATUS-ACK resident before
its worker starts. The existing verified resident deliberately rejects every
selector except STATUS. For a controlled experimental two-peer race, this plan
identifies four exact MIPS instruction sites in the already built 3952-byte
retirement image: two STATUS-only branches and two hardcoded handler args.

Applying these four words during a specially controlled, truly pre-worker
experimental installation permits the *original GT3 handler* to see a mailbox
selector/length (STATUS=-1/76, MESSAGE=-4/12, RESET=-2/0). The host must still
strictly validate these selectors, exact sizes, generation and sequential ACK,
and never forward unsupported kinds. This builder DOES NOT inspect or write
an emulator, patch a live worker, authorize non-owned installation, or qualify
VM reset/JIT/IOP atomicity. Do not enable automatic production writes.
"""
from dataclasses import dataclass
import struct


class UnsafeNativeCandidate(ValueError):
    """No unique, exact verified four-word disposable research plan exists."""


@dataclass(frozen=True)
class NativeCodeEdit:
    address: int
    original: int
    proposed: int


# MIPS lw $4,0xA04($12) and lw $6,0xA08($12), respectively.
_SELECTOR_ARG = (0x2404FFFF, 0x8D840A04)
_LENGTH_ARG = (0x2406004C, 0x8D860A08)


def plan_original_callback_args(image, base, *, confirm_disposable=False):
    """Return precisely four offline code edits after strict source matching.

    Require a unique original STATUS-only ACK assembly shape. The returned
    addresses are coordinates in the independent guest arena, *not* permission
    for PINE writes or hot patching. A separate runtime-specific safe boundary
    remains unqualified for arbitrary non-owned emulator processes.
    """
    if confirm_disposable is not True:
        raise UnsafeNativeCandidate('explicit owned/disposable test required')
    if (type(image) is not bytes or len(image) != 3952 or
            type(base) is not int or base < 0x100000 or base >= 0x1FF0000 or base % 64):
        raise UnsafeNativeCandidate('exact aligned 3952-byte resident image required')
    words = struct.unpack('<988I', image)
    guards = []
    for n in range(2, len(words) - 5):
        if ((words[n-2], words[n-1], words[n+1], words[n+2],
             words[n+3], words[n+5]) ==
            (0x8D8D0A04, 0x240EFFFF, 0, 0x8D8D0A08,
             0x240E004C, 0)
            and (words[n] & 0xFFFF0000) == 0x15AE0000
            and (words[n+4] & 0xFFFF0000) == 0x15AE0000):
            guards.append((n, n+4))
    call = []
    for n in range(len(words) - 4):
        if tuple(words[n:n+5]) == (0x2404FFFF, 0x25850A10,
                                   0x2406004C, 0x0320F809, 0):
            call.append((n, n+2))
    if len(guards) != 1 or len(call) != 1 or not 0 < call[0][0]-guards[0][0] < 32:
        raise UnsafeNativeCandidate('STATUS guards/call shape not unique and proximal')
    edits = ((guards[0][0], words[guards[0][0]], 0),
             (guards[0][1], words[guards[0][1]], 0),
             (call[0][0], _SELECTOR_ARG[0], _SELECTOR_ARG[1]),
             (call[0][1], _LENGTH_ARG[0], _LENGTH_ARG[1]))
    if (len({n for n, _, _ in edits}) != 4 or
            any(words[n] != old or old == new for n, old, new in edits)):
        raise UnsafeNativeCandidate('code edits collide or source changed')
    return tuple(NativeCodeEdit(base+n*4, old, new)
                 for n, old, new in sorted(edits))


def offline_image_with_edits(image, base, edits):
    """Build local bytes for an auditor; never interacts with PCSX2/PINE."""
    if (type(image) is not bytes or type(base) is not int or
            type(edits) is not tuple or len(edits) != 4 or
            any(type(e) is not NativeCodeEdit for e in edits)):
        raise UnsafeNativeCandidate('invalid audited offline image or edit list')
    buf = bytearray(image)
    addresses = set()
    for edit in edits:
        offset = edit.address-base
        if (offset in addresses or offset < 0 or offset+4 > len(image) or offset % 4 or
                struct.unpack_from('<I', image, offset)[0] != edit.original):
            raise UnsafeNativeCandidate('partial, duplicate or unexpected original code')
        addresses.add(offset)
        struct.pack_into('<I', buf, offset, edit.proposed)
    return bytes(buf)
