"""Shared read-only GT3 adapter planning; no process ownership or guest writes.

A prepared plan is a candidate, never proof of continuous pause, allocator
quiescence, cache coherency, or permission to modify a running game.
"""
from dataclasses import dataclass
from pathlib import Path
import subprocess
import tempfile

from research.gt3.build_guest import Arena, load_segment
from research.gt3.native_heap_general import prepare_general
from research.gt3.full_driver_plan import integration_plan
from research.gt3.hook_transaction import IDENTITY
from research.gt3.observe_stock import SIGNATURES, WATCHES


class InstallRejected(RuntimeError):
    pass


@dataclass(frozen=True)
class Prepared:
    pine: object
    allocation: object
    elf: bytes
    code: bytes
    hooks: tuple


def build_late_guest(arena, *, clang='clang', linker='ld.lld'):
    """Build the same source composition audited in gt3-research CI."""
    guest = Path(__file__).with_name('guest')
    with tempfile.TemporaryDirectory(prefix='gt3-managed-') as d:
        src, obj, elf = (Path(d)/name for name in ('combined.S','native.o','native.elf'))
        src.write_text('\n'.join((guest/name).read_text() for name in
                        ('native_adapter.S','rpc_passthrough.inc.S','late_worker_pfim.inc.S')))
        mb=arena.mailbox
        subprocess.run([clang,'-target','mipsel-none-elf','-march=mips3',
                        '-mabi=32','-mno-abicalls','-fno-pic',
                        '-DGT3_COOPERATIVE_STOP=1',f'-DMAILBOX_HI={mb>>16:#x}',
                        f'-DMAILBOX_LO={mb&0xffff:#x}','-c',str(src),'-o',str(obj)],check=True)
        subprocess.run([linker,'-m','elf32ltsmip',f'--defsym=GUEST_BASE={arena.base:#x}',
                        '-T',str(guest/'native.ld'),str(obj),'-o',str(elf)],check=True)
        raw=elf.read_bytes()
    load_segment(raw,arena)
    return raw


def _paused(p):
    if p.info() != (IDENTITY,1):
        raise InstallRejected('requires exact paused original GT3 USA 1.10')


def _original(p, hooks):
    _paused(p)
    addresses=tuple(h[0] for h in hooks)
    expected=tuple(h[1] for h in hooks)
    if p.words(addresses)!=expected or p.words(addresses)!=expected:
        raise InstallRejected('original hook inventory differs')


def _preflight(p, stock_plan, builder):
    _paused(p)
    addresses=tuple(a for a,_ in SIGNATURES)
    expected=tuple(w for _,w in SIGNATURES)
    if p.words(addresses)!=expected or p.words(addresses)!=expected:
        raise InstallRejected('original executable anchors differ')
    # Start at an initialized, unconnected guest. This is a conservative
    # boundary, not a proof of instruction-cache or thread quiescence.
    state,driver,seq,count,mask=p.words(tuple(a for _,a in WATCHES))
    if state!=0 or driver==0 or seq!=0 or count!=0 or mask!=0:
        raise InstallRejected('guest must be initialized before i.LINK')
    allocation=prepare_general(p)
    arena=Arena(allocation.base,0x8000)
    elf=builder(arena)
    _,code=load_segment(elf,arena)
    plan=integration_plan(elf,stock_plan,worker_entry='late-pfim')
    hooks=tuple((int(h['address'],16),int(h['original'],16),int(h['proposed'],16))
                for h in plan['hooks'])
    _original(p,hooks)
    return Prepared(p,allocation,elf,code,hooks)
