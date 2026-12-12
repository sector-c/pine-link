"""Build a separate, disposable TC4LOAD research copy. Never modify the source.

Requires clang with MIPS support. Original copyrighted ELF is user-supplied.
Only the independently written shim is built; the resulting ELF is not distributed.
"""
import argparse
import hashlib
from pathlib import Path
from .native_boundary import inspect_elf

ENTRY=0x2d8620
END=0x2d8890
OFFSET=ENTRY-0x100000+0x100

# Built from the shared LIBNET shim (research/libnet) with TC4's table.
COMPLETIONS=('poll','blocking','nonblocking')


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
    from research.libnet.build import handoff
    code,_=handoff('tc4',completion or completion_mode(),clang)
    if not 0<len(code)<=END-ENTRY or len(code)%4:raise ValueError('shim size')
    return code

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
