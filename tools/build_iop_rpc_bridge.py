# SPDX-License-Identifier: GPL-3.0-only
"""Offline cross-compile a RESEARCH-only Cobra IOP RPC TX/RX shim.

No emulator is contacted. Output is NOT authorized for live injection. A future
verified quiescent guest allocator, relocation, and callbacks are prerequisites.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'research/loco/iop_rpc_bridge.c'
LINKER = ROOT / 'research/loco/iop_rpc_bridge.ld'
REQUIRED = ('pine_init_rw_rpc', 'pine_tx_rpc', 'pine_rx_rpc', 'pine_mailbox_ptr',
            'pine_expected_generation', 'pine_expected_token')


def tool(name):
    result = shutil.which(name)
    if not result:
        raise RuntimeError(f'missing offline MIPS compiler tool: {name}')
    return result


def run(cmd):
    x = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if x.returncode:
        raise RuntimeError(f'compiler returned {x.returncode}: {x.stderr.strip()}')
    return x.stdout


def build(outdir, origin):
    if type(origin) is not int or origin & 15 or not 0x10000 <= origin <= 0x1ff000:
        raise ValueError('offline symbolic origin must be aligned, within IOP RAM; not allocation proof')
    clang = tool('clang')
    linker = tool('ld.lld')
    objcopy = tool('llvm-objcopy')
    objdump = tool('llvm-objdump')
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='pine-iop-cross-') as temporary:
        temp = Path(temporary)
        obj = temp / 'iop_rpc_bridge.o'
        ld = temp / 'layout.ld'
        ld.write_text(LINKER.read_text().replace('__ORIGIN__',f'0x{origin:08X}'))
        run([clang,'-target','mipsel-none-elf','-march=mips1','-mabi=32',
             '-mno-abicalls','-fno-pic','-G0','-fno-builtin',
             '-fno-stack-protector','-ffreestanding','-nostdlib','-O1',
             '-Wall','-Wextra','-Werror','-c',str(SOURCE),'-o',str(obj)])
        obj_reloc = run([objdump,'-r',str(obj)])
        if 'R_MIPS_GPREL16' in obj_reloc:
            raise RuntimeError('global pointer dependent relocation is forbidden for standalone shim')
        elf = outdir / 'iop_rpc_bridge.elf'
        raw = outdir / 'iop_rpc_bridge.bin'
        run([linker,'-m','elf32ltsmip','--no-undefined','-T',str(ld),
             '-o',str(elf),str(obj)])
        linked_reloc = run([objdump,'-r',str(elf)])
        if 'R_MIPS_' in linked_reloc:
            raise RuntimeError('final executable unexpectedly retains unresolved relocations')
        symbols = run([objdump,'-t',str(elf)])
        locations = {}
        for name in REQUIRED:
            hits = re.findall(r'^([0-9a-fA-F]{8})\s+g\s+\w?\s+\S+\s+[0-9a-fA-F]{8}\s+' + re.escape(name) + r'$',symbols,re.M)
            if len(hits)!=1:
                raise RuntimeError(f'exact symbol missing or ambiguous: {name}')
            locations[name] = int(hits[0],16)
        run([objcopy,'-O','binary',str(elf),str(raw)])
        b = raw.read_bytes()
        if not b or len(b)>0x2000:
            raise RuntimeError('unexpected IOP code image size')
        for name in REQUIRED:
            if not origin <= locations[name] < origin + 0x2000:
                raise RuntimeError(f'{name} is outside hypothetical code placement')
        manifest = {
            'format':'PiNE.READER experimental IOP MIPS-I shim',
            'target':'mipsel-none-elf MIPS-I / PS2 IOP R3000',
            'origin':f'0x{origin:08X}',
            'code_data_size':len(b),
            'code_sha256':hashlib.sha256(b).hexdigest(),
            'symbols':{name:f'0x{loc:08X}' for name,loc in locations.items()},
            'live_installation_allowed':False,
            'preconditions_missing':['verified guest memory allocation',
                'quiescent installation/relocation', 'active native RPC pointer ownership',
                'PINE reset safe-write boundary', 'full service menu RX qualification'],
        }
        (outdir/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--origin',type=lambda x:int(x,0),default=0x100000,
                   help='OFFLINE hypothetical IOP address, not proven free space')
    a=p.parse_args(argv)
    try: print(json.dumps(build(a.output,a.origin),indent=2))
    except (ValueError,RuntimeError,OSError) as exc:
        p.error(str(exc))
    return 0


if __name__=='__main__':raise SystemExit(main())
