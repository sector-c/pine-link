"""Offline integration admission for GT3 automatic i.LINK bootstrap.

Builds the EXISTING 14-hook adapter at a protected 64-byte-aligned arena,
with the verified 48-byte i.LINK shim just before it. Does not install hooks,
modify a VM, or authorize an unpaused live adapter installation.
"""
import argparse
import hashlib
import json
from pathlib import Path

from research.gt3.build_guest import Arena, load_segment
from research.gt3.managed_install import build_late_guest
from research.gt3.full_driver_plan import integration_plan

ORIGINAL_CORE_SHA256 = 'e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645'
ORIGINAL_BOOT_SHA256 = '00a9bec4b54ff2557c3f362de935d4416456f6a979bcd15db94ca500720c7d3b'
GUEST_SHIM = 0x004B2C10
GUEST_BASE = 0x004B2C40
ADAPTER_SIZE = 0x8000
NEW_HEAP_START = 0x004BAC3C
NEW_HEAP_BASE = 0x004BAC40
HEAP_TOP = 0x01F00000
ORIGINAL_HEAP_START = 0x004B2C0C
HEAP_START_GLOBAL = 0x003531D0
BOOT_CAVE = 0x0101B78C
BOOT_HANDOFF = 0x01000650
DISPATCH = 0x001152CC
ORIGINAL_DELAY_SLOT = 0x0200202D
ORIGINAL_DISPATCH_JAL = 0x0C0453F0
MARKER = GUEST_BASE + ADAPTER_SIZE - 0x10


def assert_layout():
    arena = Arena(GUEST_BASE, ADAPTER_SIZE)
    if GUEST_SHIM + 12 * 4 != arena.base:
        raise ValueError('48-byte shim collides with aligned adapter')
    if NEW_HEAP_BASE != arena.base + arena.size:
        raise ValueError('new game heap overlaps adapter')
    if (NEW_HEAP_START + 15) & ~15 != NEW_HEAP_BASE:
        raise ValueError('heap_init_once alignment incorrect')
    if arena.mailbox + 0x7000 != NEW_HEAP_BASE:
        raise ValueError('mailbox/stack layout outside reserved arena')
    return arena


def patch_words(boot, core):
    """Produce replacement for original 12-word handoff stub (offline only).

    The original stock bootstrap is version-locked and verified by caller.
    The original shim JAL remains at 0x004B2C10. Only the computed heap
    start changes from 0x004BAC0C to 0x004BAC3C.
    """
    import importlib.util
    # Reuse the checked-in original-release admission verifier on research
    # branch once available; the local repository checkout may not contain it.
    if hashlib.sha256(boot).hexdigest() != ORIGINAL_BOOT_SHA256:
        raise ValueError('unrecognized boot ELF')
    if hashlib.sha256(core).hexdigest() != ORIGINAL_CORE_SHA256:
        raise ValueError('unrecognized CORE image')
    import struct
    def u32(binary, off): return struct.unpack_from('<I', binary, off)[0]
    ph = u32(boot, 28)
    typ, offset, addr, _, _, _, _, _ = struct.unpack_from('<8I', boot, ph)
    if typ != 1 or addr != 0x01000000:
        raise ValueError('unexpected boot segment')
    if u32(boot, offset+BOOT_HANDOFF-addr) != 0x0C405BDC or u32(boot, offset+BOOT_HANDOFF-addr+4) != 0x24050002:
        raise ValueError('unrecognized original boot handoff')
    if boot[offset+BOOT_CAVE-addr:offset+BOOT_CAVE-addr+48] != bytes(48):
        raise ValueError('bootstrap cave not empty')
    if u32(core, HEAP_START_GLOBAL - 0x00100000) != ORIGINAL_HEAP_START:
        raise ValueError('unexpected initial heap')
    if (u32(core, DISPATCH-0x00100000),u32(core, DISPATCH-0x00100000+4)) != (ORIGINAL_DISPATCH_JAL,ORIGINAL_DELAY_SLOT):
        raise ValueError('original dispatch bytes differ')
    words = [
        0x3C080035, 0x350831D0,   # t0 = &heap_start
        0x3C09004B, 0x3529AC3C,   # t1 = aligned arena end minus 4
        0xAD090000,                # sw t1,0(t0)
        0x3C080011, 0x350852CC,   # t0 = &i.LINK JAL
        0x3C090C12, 0x3529CB04,   # t1 = JAL 0x004B2C10
        0xAD090000,                # sw t1,0(t0)
        0x08405BDC, 0x00000000,   # j original ExecPS2 wrapper; nop
    ]
    assert_layout()
    return [(BOOT_HANDOFF,0x0C406DE3)] + [(BOOT_CAVE + i*4,w) for i,w in enumerate(words)]


def build_plan():
    arena=assert_layout()
    elf=build_late_guest(arena)
    entry,code=load_segment(elf,arena)
    stock=json.loads(Path(__file__).with_name('native-patch-plan.json').read_text())
    manifest=integration_plan(elf,stock,worker_entry='late-pfim')
    hooks=manifest['hooks']
    if len(hooks)!=14 or len({int(row['address'],16) for row in hooks})!=14:
        raise ValueError('expected fourteen separate integration sites')
    # Binding was initialized at boot. An i.LINK menu-triggered install is
    # necessarily too late for this site; the late PFIM worker is required.
    binding=[r for r in hooks if int(r['address'],16)==0x00102AC8]
    if len(binding)!=1 or int(binding[0]['original'],16)!=0x0C09B94C:
        raise ValueError('missing original early-binding hook')
    if any(int(h['address'],16)==DISPATCH for h in hooks):
        raise ValueError('dispatch trampoline conflicts with a relay hook')
    return {
        'status':'OFFLINE_VALIDATED_ONLY',
        'adapter_base':f'0x{arena.base:08X}',
        'shim_base':f'0x{GUEST_SHIM:08X}',
        'adapter_size':arena.size,
        'heap_start':f'0x{NEW_HEAP_START:08X}',
        'new_heap_base':f'0x{NEW_HEAP_BASE:08X}',
        'adapter_sha256':hashlib.sha256(code).hexdigest(),
        'elf_sha256':hashlib.sha256(elf).hexdigest(),
        'entry':f'0x{entry:08X}',
        'code_bytes':len(code),
        'mailbox':f'0x{arena.mailbox:08X}',
        'hook_count':len(hooks),
        'early_binding_already_executed_on_menu_entry':True,
        'worker_entry':'late-pfim',
        'hooks':hooks,
        'blocking_gates':['live original guest hook installation atomicity',
                         'EE recompiler coherency for 14 precompiled sites',
                         'guest/host READY handshake before i.LINK dispatch',
                         'two-console PFIM/PFIS/PFWE real race qualification'],
        'ready_for_race':False,
    }


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path)
    p.add_argument('--original-boot',type=Path)
    p.add_argument('--original-core',type=Path)
    args=p.parse_args()
    result=build_plan()
    if args.original_boot or args.original_core:
        if args.original_boot is None or args.original_core is None:
            p.error('both original binaries required')
        result['boot_pnach_words']=[{'address':f'0x{a:08X}','word':f'0x{w:08X}'} for a,w in patch_words(args.original_boot.read_bytes(),args.original_core.read_bytes())]
    data=json.dumps(result,indent=2)+'\n'
    if args.out:args.out.write_text(data)
    print(data,end='')

if __name__=='__main__':main()
