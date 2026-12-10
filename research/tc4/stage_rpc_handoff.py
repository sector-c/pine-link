"""Build a separate, disposable TC4LOAD research copy. Never modify the source.

Requires clang with MIPS support. Original copyrighted ELF is user-supplied.
Only the independently written shim is built; the resulting ELF is not distributed.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile
from .native_boundary import inspect_elf

ENTRY=0x2d8620
END=0x2d8890
OFFSET=ENTRY-0x100000+0x100

COMPLETIONS={'poll':'rpc_handoff.S','blocking':'rpc_handoff_blocking.S','nonblocking':'rpc_handoff_nonblocking.S'}


def completion_mode(environ=None):
    """TC4_RPC_COMPLETION: 'poll' (default, the qualified 360-byte shim) loops on
    the game's timed sleep; 'blocking' waits once and is woken by an alarm
    handler when the host acks; 'nonblocking' adds the guest send/receive
    rings so sends and buffered receives never wait for the host."""
    import os
    mode=(os.environ if environ is None else environ).get('TC4_RPC_COMPLETION','poll').strip().lower()
    if mode not in COMPLETIONS:raise ValueError('TC4_RPC_COMPLETION must be poll, blocking or nonblocking')
    return mode


def shim_bytes(clang='clang',completion=None):
    source=Path(__file__).with_name(COMPLETIONS[completion or completion_mode()])
    with tempfile.TemporaryDirectory() as temp:
        obj=Path(temp)/'shim.o'
        subprocess.run([clang,'-target','mipsel-linux-gnu','-march=mips3','-mabi=32','-mno-abicalls','-fno-pic','-c',str(source),'-o',str(obj)],check=True)
        b=obj.read_bytes()
    if b[:7]!=b'\x7fELF\x01\x01\x01' or struct.unpack_from('<H',b,18)[0]!=8:
        raise ValueError('not a little-endian MIPS ELF object')
    shoff=struct.unpack_from('<I',b,32)[0]
    entsize,n,strings=struct.unpack_from('<3H',b,46)
    if entsize!=40 or not 0<strings<n or shoff+entsize*n>len(b):raise ValueError('bad sections')
    sections=[struct.unpack_from('<10I',b,shoff+40*i) for i in range(n)]
    st=sections[strings]; names=b[st[4]:st[4]+st[5]]
    found=[]
    for sec in sections:
        name=names[sec[0]:].split(b'\0',1)[0]
        if sec[1] in (4,9) and sec[5]:raise ValueError('shim contains unresolved relocation')
        if name==b'.text':found.append(b[sec[4]:sec[4]+sec[5]])
    if len(found)!=1 or not 0<len(found[0])<=END-ENTRY or len(found[0])%4:raise ValueError('shim size')
    return found[0]

def stage(source,destination,clang='clang'):
    original=inspect_elf(source)
    stub=shim_bytes(clang)
    target=Path(destination)
    # Exclusive create rejects symlinks, existing output, and source alias.
    out=original[:OFFSET]+stub+original[OFFSET+len(stub):]
    with target.open('xb') as f:f.write(out)
    return {'shim_bytes':len(stub),'shim_sha256':hashlib.sha256(stub).hexdigest(),'staged_sha256':hashlib.sha256(out).hexdigest()}

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('original');ap.add_argument('output');ap.add_argument('--clang',default='clang');args=ap.parse_args()
    print(stage(args.original,args.output,args.clang))
