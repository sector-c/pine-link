# SPDX-License-Identifier: GPL-3.0-only
"""Explicit detach barrier before resetting an independently launched PCSX2.

This script never sends a reset command, never writes guest RAM, and never kills
PCSX2. A VM reset while an owner bridge is still using stock PINE is UNSAFE in
the currently tested PCSX2x6 build; a completed detach is a prerequisite.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import time

from pine_sol import Pine


def _bridge_process(pid):
    try:
        raw = (Path('/proc')/str(pid)/'cmdline').read_bytes()
    except (OSError, ValueError):
        return False
    return b'research.loco.stock_uart_bridge_owner' in raw.split(b'\x00')


def detach(pid, pine_endpoint, *, timeout=10.0, sender=os.kill,
           check_pid=_bridge_process, sleeper=time.sleep, clock=time.monotonic):
    if pid <= 1 or not check_pid(pid):
        raise RuntimeError('PID is not the qualified owner bridge; refusing to signal')
    if sender is os.kill:
        # Bind the signal to the verified process, not an easily reused PID.
        fd = os.pidfd_open(pid)
        try:
            if not check_pid(pid):
                raise RuntimeError('bridge identity changed before SIGTERM')
            signal.pidfd_send_signal(fd, signal.SIGTERM)
        finally:
            os.close(fd)
    else:
        # Explicit test injection; production callers always use pidfd.
        sender(pid, signal.SIGTERM)
    deadline = clock() + timeout
    while clock() < deadline:
        if not check_pid(pid):
            break
        sleeper(.05)
    if check_pid(pid):
        raise RuntimeError('bridge still active; emulator reset NOT safe')
    # PINE access is only used to verify surviving emulator responsiveness,
    # not to initialize or modify guest state. Failure is NOT permission to
    # reset: a missing endpoint may mean PCSX2 already died.
    peer=Pine(str(pine_endpoint))
    try:
        evidence=peer.info()
    finally:
        peer.close()
    return dict(status='bridge_detached',vm_reset_permission='manual_only',
                emulator_pine_responsive=True,pine_info=evidence)


def main(argv=None):
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--bridge-pid',required=True,type=int)
    a.add_argument('--pine',required=True,type=Path)
    a.add_argument('--timeout',type=float,default=10.)
    o=a.parse_args(argv)
    if not o.pine.is_absolute() or not 1 <= o.timeout <= 30:
        a.error('requires absolute PINE path and bounded timeout')
    try:
        result=detach(o.bridge_pid,o.pine,timeout=o.timeout)
    except (OSError,EOFError,ValueError,RuntimeError) as e:
        print(json.dumps(dict(status='reset_not_qualified',reason=str(e))),flush=True)
        return 2
    print(json.dumps(result),flush=True)
    return 0

if __name__=='__main__':
    raise SystemExit(main())
