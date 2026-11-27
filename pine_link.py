#!/usr/bin/env python3
"""PiNE.LINK v0.3.2: runtime-discovered protocol profiles and two-console supervisor."""
import argparse
import math
import signal
import threading
import time
from pathlib import Path
from pine_client import Pine, discover
import os
from protocol_registry import scan
from engines.ee_ring_relay import RingRelay

DEFAULT_PROTOCOLS = Path(__file__).resolve().parent / 'protocols'
# Engine types, not game IDs. No arbitrary Python import from a profile or guest.
ENGINES = {'ee-ring-relay-v1': RingRelay}


def select_protocol(a,b,registry):
    if a is None or b is None: return None,'Waiting for both endpoints'
    if a[0] != b[0]: return None,'Game/revision mismatch; no writes'
    if a[0] not in registry.entries: return None,'No valid matching protocol; no writes'
    if a[1]!=0 or b[1]!=0: return None,'Waiting for running VMs'
    return registry.entries[a[0]],'Compatible pair detected'


def supervise(a,b,shutdown,deadline=float('inf'),interval=.5,protocol_dir=DEFAULT_PROTOCOLS):
    last = None; last_registry = None; waiting = False
    while not shutdown.is_set() and time.monotonic()<deadline:
        # Refresh only outside a live session; loaded profiles are immutable snapshots.
        registry = scan(protocol_dir)
        summary = (tuple((k,v.id,str(v.path)) for k,v in registry.entries.items()),registry.issues)
        if summary != last_registry:
            print('PROTOCOLS:',len(registry.entries),'valid',flush=True)
            for k,v in registry.entries.items(): print('  ',v.title,*k,v.path.name,flush=True)
            for issue in registry.issues: print('PROTOCOL REJECTED:',issue,flush=True)
            last_registry=summary
        ia,ib=discover(a),discover(b); profile,status=select_protocol(ia,ib,registry)
        key=(ia,ib,profile,status)
        if key!=last:
            print('DISCOVERY',a.endpoint,ia,b.endpoint,ib,status,flush=True);last=key;waiting=False
        if profile:
            engine=ENGINES[profile.engine](profile)
            try:
                if not engine.ready(a,b):
                    if not waiting: print('Waiting for changing native packet records',flush=True);waiting=True
                elif not shutdown.is_set() and time.monotonic()<deadline:
                    print('Selected protocol:',profile.id,profile.path.name,flush=True)
                    engine.run(a,b,shutdown,deadline);last=None;waiting=False
            except (OSError,EOFError,RuntimeError,ValueError) as e:
                print('SESSION ENDED:',e,flush=True);last=None;waiting=False
        shutdown.wait(interval)
    print('PiNE.LINK stopped',flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('a',nargs='?',default='28011');p.add_argument('b',nargs='?',default='28012')
    p.add_argument('--protocol-dir',type=Path,default=DEFAULT_PROTOCOLS,help='directory of local trusted .protocol files')
    p.add_argument('--list-protocols',action='store_true',help='validate and list discovered profiles; no emulator connection')
    p.add_argument('--scan-interval',type=float,default=.5)
    p.add_argument('--seconds',type=float,default=None,help='optional test runtime limit; default unlimited')
    args=p.parse_args()
    if args.list_protocols:
        registry=scan(args.protocol_dir)
        for identity,profile in registry.entries.items(): print(profile.title,*identity,profile.engine,profile.path.name)
        for issue in registry.issues: print('REJECTED:',issue)
        print(f'{len(registry.entries)} valid protocol(s)')
        return int(bool(registry.issues))
    if args.a==args.b or not math.isfinite(args.scan_interval) or args.scan_interval<=0 or (args.seconds is not None and (not math.isfinite(args.seconds) or args.seconds<=0)):
        p.error('distinct endpoints and positive finite intervals required')
    for ep in (args.a,args.b):
        if ep.isdecimal() and not 1<=int(ep)<=65535: p.error('Invalid TCP port')
    if args.a.isdecimal() and args.b.isdecimal() and int(args.a)==int(args.b): p.error('PINE endpoints must differ')
    if not args.a.isdecimal() and not args.b.isdecimal() and os.path.realpath(args.a)==os.path.realpath(args.b): p.error('PINE endpoints must differ')
    shutdown=threading.Event()
    for sig in (signal.SIGINT,signal.SIGTERM): signal.signal(sig,lambda *_:shutdown.set())
    deadline=time.monotonic()+args.seconds if args.seconds is not None else float('inf')
    a,b=Pine(args.a),Pine(args.b)
    try:
        supervise(a,b,shutdown,deadline,args.scan_interval,args.protocol_dir)
    finally:
        a.close()
        b.close()
    return 0


if __name__=='__main__': raise SystemExit(main())
