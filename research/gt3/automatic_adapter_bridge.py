"""Offline GT3 original-adapter layout bridge for the no-debugger boot hook.

No PINE writes or live hot-hook installation. Based on the working
managed_install.build_late_guest and full_driver_plan.integration_plan.
"""
import hashlib
import json
from pathlib import Path

from research.gt3.build_guest import Arena, load_segment
from research.gt3.managed_install import build_late_guest
from research.gt3.full_driver_plan import integration_plan

SHIM=0x004B2C10
ADAPTER=0x004B2C40
LENGTH=0x8000
HEAP_START=0x004BAC3C
HEAP_BASE=0x004BAC40
BOOT_HEAP_START_IMMEDIATE=0x3529AC3C
DISPATCH=0x001152CC
DISPATCH_WORD=0x0C12CB04
DISPATCH_DELAY_SLOT=0x0200202D
EARLY_BINDING=0x00102AC8


def admission():
    arena=Arena(ADAPTER,LENGTH)
    if SHIM+48!=ADAPTER or ADAPTER+LENGTH!=HEAP_BASE:
        raise ValueError('shim/adapter/heap overlap')
    if ((HEAP_START+15)&~15)!=HEAP_BASE:
        raise ValueError('heap_init_once would overlap adapter')
    if arena.mailbox != 0x004B3C40 or arena.stack + 0x4000 > HEAP_BASE:
        raise ValueError('guest worker mailbox/stack outside reservation')
    return arena


def build_manifest():
    arena=admission()
    elf=build_late_guest(arena)
    entry,code=load_segment(elf,arena)
    plan=json.loads(Path(__file__).with_name('native-patch-plan.json').read_text())
    hooks=integration_plan(elf,plan,worker_entry='late-pfim')['hooks']
    addresses=[int(row['address'],16) for row in hooks]
    if len(addresses)!=14 or len(set(addresses))!=14 or DISPATCH in addresses:
        raise ValueError('hook conflict with original i.LINK dispatch')
    if addresses.count(EARLY_BINDING)!=1:
        raise ValueError('missing early native bind hook')
    return {
        'mode':'OFFLINE_ONLY',
        'adapter_base':hex(arena.base),
        'shim_base':hex(SHIM),
        'new_game_heap_base':hex(HEAP_BASE),
        'heap_start_word_address':hex(0x003531D0),
        'new_heap_start':hex(HEAP_START),
        'boot_stub_replacement_heap_immediate':hex(BOOT_HEAP_START_IMMEDIATE),
        'adapter_bytes':LENGTH,
        'adapter_code_bytes':len(code),
        'adapter_code_sha256':hashlib.sha256(code).hexdigest(),
        'adapter_elf_sha256':hashlib.sha256(elf).hexdigest(),
        'adapter_entry':hex(entry),
        'mailbox':hex(arena.mailbox),
        'worker_entry':'late-pfim',
        'hook_count':len(hooks),
        'hooks':hooks,
        'early_bind_was_already_executed_at_menu':True,
        'safe_to_hot_install':False,
        'safe_to_race':False,
    }


if __name__=='__main__':
    print(json.dumps(build_manifest(),indent=2))
