"""Offline GT3 research builder for guest-owned allocation and hook commit.

This makes guest ELFs only, never connects to PINE or starts an installer.
The initial PINE hot-hook and fixed unowned bootstrap cave are unqualified
for unowned VMs. Do not import into automatic PiNE.LINK admission paths.
"""
import json
from pathlib import Path
import subprocess
import tempfile

from research.gt3.build_guest import Arena, load_segment
from research.gt3.pfwe_handoff_candidate import build_handoff_guest
from research.gt3.full_driver_plan import integration_plan
from research.gt3.reloc_hooks import guest_symbols

ROOT = Path(__file__).resolve().parent
ADAPTER_BYTES = 2736
COMMIT_ENTRY_OFFSET = 0xAB0
HOOK_COUNT = 14


def fnv1a(payload):
    """Accidental-corruption checksum, NOT an authenticated code signature."""
    h = 0x811c9dc5
    for b in payload:
        h = ((h ^ b) * 0x01000193) & 0xffffffff
    return h


def build_commit(arena, generation, *, clang='clang', linker='ld.lld'):
    """Link unchanged PFWE/ACK prefix followed by the guest hook commit.

    Requires separately verified original GT3, safe resident memory, and a
    disposable VM. Supplies NO authority for installing its returned bytes.
    """
    if not isinstance(arena, Arena):
        raise TypeError('explicit native Arena required')
    if type(generation) is not int or not 0 < generation <= 0xffffffff:
        raise ValueError('nonzero u32 experimental generation required')
    base_elf = build_handoff_guest(arena, generation=generation,
                                   clang=clang, linker=linker)
    _, base_code = load_segment(base_elf, arena)
    if len(base_code) != ADAPTER_BYTES:
        raise ValueError('verified PFWE/ACK adapter size changed')
    stock = json.loads((ROOT / 'native-patch-plan.json').read_text())
    manifest = integration_plan(base_elf, stock, worker_entry='late-pfim')
    hooks = tuple((int(h['address'], 16), int(h['original'], 16),
                   int(h['proposed'], 16)) for h in manifest['hooks'])
    if len(hooks) != HOOK_COUNT or len({a for a, _, _ in hooks}) != HOOK_COUNT:
        raise ValueError('expected fourteen unique original GT3 hook sites')
    checksum = fnv1a(base_code)
    snippet = (ROOT / 'guest/guest_commit.inc.S').read_text()
    # Never take hook targets from guest data: render the audited host table.
    snippet += ''.join(f'    .word 0x{a:08x}, 0x{old:08x}, 0x{new:08x}\n'
                       for a, old, new in hooks)
    guest = ROOT / 'guest'
    with tempfile.TemporaryDirectory(prefix='gt3-guest-commit-') as tmp:
        tmp = Path(tmp)
        source, obj, elf = tmp/'combined.S', tmp/'native.o', tmp/'native.elf'
        sources = ('native_adapter.S', 'rpc_passthrough.inc.S',
                   'pfwe_handoff.inc.S', 'pfwe_ack.inc.S',
                   'late_worker_pfim.inc.S')
        source.write_text('\n'.join((guest / s).read_text() for s in sources)
                          + '\n' + snippet)
        mb = arena.mailbox
        subprocess.run([
            clang, '-target', 'mipsel-none-elf', '-march=mips3', '-mabi=32',
            '-mno-abicalls', '-fno-pic', '-DGT3_COOPERATIVE_STOP=1',
            '-DGT3_EXPERIMENTAL_PFWE_HANDOFF=1', '-DGT3_EXPERIMENTAL_PFWE_ACK=1',
            f'-DGT3_GENERATION_HI={generation >> 16:#x}',
            f'-DGT3_GENERATION_LO={generation & 0xffff:#x}',
            f'-DGT3_COMMIT_HASH_HI={checksum >> 16:#x}',
            f'-DGT3_COMMIT_HASH_LO={checksum & 0xffff:#x}',
            f'-DGT3_COMMIT_BYTES={len(base_code)}',
            f'-DMAILBOX_HI={mb >> 16:#x}', f'-DMAILBOX_LO={mb & 0xffff:#x}',
            '-c', str(source), '-o', str(obj),
        ], check=True)
        subprocess.run([linker, '-m', 'elf32ltsmip',
                        f'--defsym=GUEST_BASE={arena.base:#x}', '-T',
                        str(guest / 'native.ld'), str(obj), '-o', str(elf)],
                       check=True)
        raw = elf.read_bytes()
    _, code = load_segment(raw, arena)
    symbols = guest_symbols(raw, required=(
        'guest_commit_once', 'guest_commit_table', 'native_ignore'))
    if code[:ADAPTER_BYTES] != base_code:
        raise ValueError('verified PFWE/ACK code prefix changed')
    if (len(code) > 0x1000 or len(code) % 4 or
            symbols['guest_commit_once'] != arena.base + COMMIT_ENTRY_OFFSET or
            not arena.base <= symbols['guest_commit_table'] <=
            arena.base + len(code) - 12 * HOOK_COUNT):
        raise ValueError('unsupported guest-commit ELF layout')
    return raw, code, hooks, symbols, checksum


def build_bootstrap(*, confirm_disposable=False, clang='clang', linker='ld.lld'):
    """Build the disposable-only 1KiB malloc interception proof; no writes.

    Uses fixed unowned GT3 code cave and original function entry. This is
    NOT a safe bootstrap on user-owned running VMs or a supported API.
    """
    if confirm_disposable is not True:
        raise ValueError('unsafe historical bootstrap overlaps GT3 receive frames; only disposable research VMs')
    # Profile receive_frames=0x0049ED40 and send_frame=0x0049F140:
    # the entire 0x400-byte bootstrap is live native receive-frame storage.
    # NEVER use for a real multi-console session or automatic installation.
    guest = ROOT / 'guest'
    with tempfile.TemporaryDirectory(prefix='gt3-commit-bootstrap-') as tmp:
        tmp = Path(tmp)
        obj, elf = tmp/'boot.o', tmp/'boot.elf'
        subprocess.run([clang, '-target', 'mipsel-none-elf', '-march=mips3',
                        '-mabi=32', '-mno-abicalls', '-fno-pic', '-c',
                        str(guest / 'native_alloc_pineonly.S'), '-o', str(obj)],
                       check=True)
        subprocess.run([linker, '-m', 'elf32ltsmip', '-T',
                        str(guest / 'native_alloc_probe.ld'), str(obj),
                        '-o', str(elf)], check=True)
        return elf.read_bytes()
