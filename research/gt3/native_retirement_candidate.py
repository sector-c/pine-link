"""Offline-only DA02 native-reserved bootstrap retirement/partial-hook recovery builder.

This does not attach to PCSX2, authorize guest writes, synchronize VM reset,
prove JIT invalidation, or own any external guest process. It deliberately
leaves the original PFWE prefix and production managed installation untouched.
"""
from pathlib import Path
import struct
import subprocess
import tempfile

from research.gt3.build_guest import Arena, load_segment
from research.gt3.guest_commit_candidate import (
    ADAPTER_BYTES, COMMIT_ENTRY_OFFSET, HOOK_COUNT, build_commit, fnv1a
)
from research.gt3.reloc_hooks import guest_symbols

ROOT = Path(__file__).resolve().parent
GUEST = ROOT / 'guest'
SOURCES = ('native_adapter.S','rpc_passthrough.inc.S','pfwe_handoff.inc.S',
           'pfwe_ack.inc.S','late_worker_pfim.inc.S')

def _load_executable(raw, address, size):
    if len(raw) < 84 or raw[:6] != b'\x7fELF\x01\x01':
        raise ValueError('not ELF32 little endian')
    phoff = struct.unpack_from('<I', raw, 28)[0]
    typ, off, va, pa, filesz, memsz, flags, _ = struct.unpack_from(
        '<8I', raw, phoff)
    if (typ, va, pa, filesz, memsz, flags) != (
            1, address, address, size, size, 5):
        raise ValueError('unexpected 1 KiB bootstrap ELF segment')
    return raw[off:off+size]

def build_retirement_bootstrap(boot_base, retire_offset,
                               *, clang='clang', linker='ld.lld'):
    if (type(boot_base) is not int or boot_base % 64 or
            not 0x4b2c40 <= boot_base <= 0x01ef8000 or
            type(retire_offset) is not int or
            not 0 < retire_offset < 0x8000):
        raise ValueError('invalid native-reserved bootstrap or retirement offset')
    st = boot_base + 0x2c0
    with tempfile.TemporaryDirectory(prefix='gt3-retire-boot-') as temp:
        tmp = Path(temp)
        obj, elf = tmp/'boot.o', tmp/'boot.elf'
        subprocess.run([clang,'-target','mipsel-none-elf','-march=mips3',
                        '-mabi=32','-mno-abicalls','-fno-pic',
                        f'-DSTATE_HI={st>>16:#x}',f'-DSTATE_LO={st&65535:#x}',
                        f'-DGT3_RETIRE_OFFSET={retire_offset:#x}',
                        '-c',str(GUEST/'native_alloc_retire_on_success.S'),
                        '-o',str(obj)],check=True)
        subprocess.run([linker,'-m','elf32ltsmip',
                        f'--defsym=BOOT_BASE={boot_base:#x}', '-T',
                        str(GUEST/'native_reserved_bootstrap_marker.ld'),
                        str(obj),'-o',str(elf)],check=True)
        code = _load_executable(elf.read_bytes(), boot_base, 1024)
    if struct.unpack_from('<I',code)[0] != 0xffb00000:
        raise ValueError('original GT3 malloc replay missing')
    return code

def build_retiring_commit(arena, generation, bootstrap_base, *,
                          hold_after=-1, clang='clang', linker='ld.lld'):
    """Produce unchanged PFWE adapter + rollback/retirement code and bootstrap.

    `hold_after` controls deliberate research fault injection; -1 means
    positive normal commit. No runtime activation is performed.
    """
    if not isinstance(arena, Arena):
        raise TypeError('native 32 KiB Arena required')
    if (type(bootstrap_base) is not int or bootstrap_base % 64 or
            not 0x4b2c40 <= bootstrap_base <= 0x01ef8000 or
            abs(bootstrap_base-arena.base) < 0x8000):
        raise ValueError('bootstrap and adapter arenas must be distinct')
    if type(hold_after) is not int or hold_after not in (-1,0,1,7,13,14):
        raise ValueError('unsupported isolated hook hold point')
    _, basecode, hooks, _, digest = build_commit(
        arena, generation, clang=clang, linker=linker)
    prefix = basecode[:ADAPTER_BYTES]
    rows = ''.join(f'    .word 0x{a:08x},0x{old:08x},0x{new:08x}\n'
                   for a,old,new in hooks)
    source = ('\n'.join((GUEST/x).read_text() for x in SOURCES)
              + '\n' + (GUEST/'guest_commit_recovery.inc.S').read_text()
              + rows + (GUEST/'guest_boot_retire.inc.S').read_text())
    mb = arena.mailbox
    defs = (
        '-DGT3_COOPERATIVE_STOP=1',
        '-DGT3_EXPERIMENTAL_PFWE_HANDOFF=1',
        '-DGT3_EXPERIMENTAL_PFWE_ACK=1',
        f'-DGT3_GENERATION_HI={generation>>16:#x}',
        f'-DGT3_GENERATION_LO={generation&0xffff:#x}',
        f'-DGT3_COMMIT_HASH_HI={digest>>16:#x}',
        f'-DGT3_COMMIT_HASH_LO={digest&0xffff:#x}',
        f'-DGT3_COMMIT_BYTES={ADAPTER_BYTES}',
        f'-DMAILBOX_HI={mb>>16:#x}',
        f'-DMAILBOX_LO={mb&0xffff:#x}',
        f'-DGT3_INJECT_HOLD_AFTER={hold_after}',
        f'-DGT3_BOOT_BASE_HI={bootstrap_base>>16:#x}',
        f'-DGT3_BOOT_BASE_LO={bootstrap_base&0xffff:#x}',
    )
    with tempfile.TemporaryDirectory(prefix='gt3-retiring-commit-') as temp:
        tmp = Path(temp)
        src,obj,elf = tmp/'combined.S',tmp/'combined.o',tmp/'combined.elf'
        src.write_text(source)
        subprocess.run([clang,'-target','mipsel-none-elf','-march=mips3',
                        '-mabi=32','-mno-abicalls','-fno-pic',
                        *defs,'-c',str(src),'-o',str(obj)],check=True)
        subprocess.run([linker,'-m','elf32ltsmip',
                        f'--defsym=GUEST_BASE={arena.base:#x}', '-T',
                        str(GUEST/'native.ld'),str(obj),'-o',str(elf)],
                       check=True)
        raw=elf.read_bytes()
    _,code=load_segment(raw,arena)
    symbols=guest_symbols(raw,required=(
        'guest_commit_once','guest_commit_table','guest_bootstrap_retire',
        'native_ignore'))
    if (code[:ADAPTER_BYTES] != prefix or fnv1a(prefix) != digest or
            not 0 < len(code) <= 4096 or len(code)%4 or
            len(hooks) != HOOK_COUNT or
            symbols['guest_commit_once'] != arena.base+COMMIT_ENTRY_OFFSET):
        raise ValueError('original adapter/guest commit ABI not preserved')
    table=symbols['guest_commit_table']-arena.base
    exact=b''.join(struct.pack('<3I',*row) for row in hooks)
    if code[table:table+len(exact)] != exact:
        raise ValueError('fourteen audited hook rows changed')
    offset=symbols['guest_bootstrap_retire']-arena.base
    boot=build_retirement_bootstrap(bootstrap_base,offset,
                                    clang=clang,linker=linker)
    return code,boot,hooks,symbols,digest
