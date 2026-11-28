#!/usr/bin/env python3
"""PiNE.LINK v0.3.2: runtime-discovered protocol profiles and two-console supervisor."""
import signal
import struct
import sys
import threading
import time
from pine_go import Pine, discover
from protocol_registry import scan
from arcade_profiles import PROFILES as ARCADE_PROFILES, is_arcade
from arcade_discovery import select_arcade_pair, observe_pair
from engines.ee_ring_relay import RingRelay
from engines.system2x6_observe import ArcadeObserver, ENGINE as ARCADE_ENGINE, cli as arcade_cli
from engines.cobra_startup import CobraStartupMonitor

from pine_config import parse_args, describe, DEFAULT_PROTOCOLS
from pine_lan import require_transport
# Engine types, not game IDs. No arbitrary Python import from a profile or guest.
ENGINES = {'ee-ring-relay-v1': RingRelay, ARCADE_ENGINE: ArcadeObserver}


def select_protocol(a,b,registry):
    if a is None or b is None: return None,'Waiting for both endpoints'
    if is_arcade(a) or is_arcade(b): return None,'Arcade requires fingerprint discovery; no retail writes'
    if a[0] != b[0]: return None,'Game/revision mismatch; no writes'
    if a[0] not in registry.entries: return None,'No valid matching protocol; no writes'
    if a[1]!=0 or b[1]!=0: return None,'Waiting for running VMs'
    return registry.entries[a[0]],'Compatible pair detected'


def supervise(a,b,shutdown,deadline=float('inf'),interval=.5,protocol_dir=DEFAULT_PROTOCOLS):
    last = None; last_registry = None; waiting = False
    cobra_monitor = None; cobra_monitor_key = None; cobra_monitor_state = None
    while not shutdown.is_set() and time.monotonic()<deadline:
        # Refresh only outside a live session; loaded profiles are immutable snapshots.
        registry = scan(protocol_dir)
        summary = (tuple((k,v.id,str(v.path)) for k,v in registry.entries.items()),registry.issues)
        if summary != last_registry:
            print('PROTOCOLS:',len(registry.entries),'valid',flush=True)
            for k,v in registry.entries.items(): print('  ',v.title,*k,v.path.name,flush=True)
            for issue in registry.issues: print('PROTOCOL REJECTED:',issue,flush=True)
            last_registry=summary
        ia,ib=discover(a),discover(b)
        arcade=select_arcade_pair(a,b,ia,ib)
        if arcade is not None:
            key=('arcade',ia,ib,arcade)
            if key!=last:
                print('DISCOVERY',a.endpoint,ia,b.endpoint,ib,arcade.message,flush=True)
                if arcade.profile:
                    print('Selected arcade profile:',arcade.profile.id,
                          'engine:',arcade.engine,'memory: 128 MiB KSEG0',flush=True)
                    print('PCB 1:',(a,b)[arcade.order[0]].endpoint,
                          'PCB 2:',(a,b)[arcade.order[1]].endpoint,flush=True)
                    print('Experimental relay:',arcade.profile.relay_engine or 'unqualified',
                          '(no automatic writes)',flush=True)
                last=key;waiting=False
            if arcade.profile:
                try:
                    rows=observe_pair(a,b,arcade,ENGINES[arcade.engine])
                    if not waiting:
                        print('ARCADE OBSERVATION ACTIVE:',tuple(row['revision'] for row in rows),flush=True)
                        waiting=True
                    # The native startup path only reads original EX/JP state.
                    # It must not activate the paused research relay on live VMs.
                    monitor_key = (arcade.profile, arcade.order, ia, ib)
                    if monitor_key != cobra_monitor_key:
                        cobra_monitor = CobraStartupMonitor(arcade.profile)
                        cobra_monitor_key = monitor_key
                        cobra_monitor_state = None
                    ordered = tuple((a,b)[i] for i in arcade.order)
                    readiness = cobra_monitor.poll(ordered)
                    if readiness.state != cobra_monitor_state:
                        print('COBRA STARTUP:',readiness.revision,readiness.state,
                              readiness.detail,flush=True)
                        cobra_monitor_state = readiness.state
                except (OSError,EOFError,RuntimeError,ValueError,struct.error) as exc:
                    print('ARCADE OBSERVATION STOPPED:',exc,flush=True);last=None;waiting=False
                    cobra_monitor = None; cobra_monitor_key = None; cobra_monitor_state = None
            else:
                cobra_monitor = None; cobra_monitor_key = None; cobra_monitor_state = None
            shutdown.wait(interval)
            continue
        cobra_monitor = None; cobra_monitor_key = None; cobra_monitor_state = None
        profile,status=select_protocol(ia,ib,registry)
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


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ['--cobra-managed']:
        from research.cobra_managed import main as cobra_managed_cli
        return cobra_managed_cli(argv[1:])
    if argv[:1] == ['--cobra-continuous']:
        from research.cobra_continuous_session import main as cobra_cli
        return cobra_cli(argv[1:])
    if argv[:1] == ['--cobra-prepare-pair']:
        from cobra_pair import main as prepare_pair
        return prepare_pair(argv[1:])
    # Offline preparation is explicit, copy-only and never edits mounted SRAM.
    if argv[:1] == ['--cobra-prepare']:
        from cobra_sram import main as prepare_cobra
        return prepare_cobra(argv[1:])
    # Explicit research mode, never auto-selected from a writable .protocol.
    if argv[:1] == ['--arcade-probe']:
        return arcade_cli(argv[1:], Pine, ENGINES[ARCADE_ENGINE])
    args=parse_args(argv)
    if args.check_config:
        print(describe(args))
        return 0
    if args.list_protocols:
        registry=scan(args.protocol_dir)
        for identity,profile in registry.entries.items(): print(profile.title,*identity,profile.engine,profile.path.name)
        for issue in registry.issues: print('REJECTED:',issue)
        print(f'{len(registry.entries)} valid protocol(s)')
        for profile in ARCADE_PROFILES:
            print('ARCADE (read-only):',profile.id,profile.title,profile.observer_engine,
                  'experimental relay:',profile.relay_engine or 'unqualified')
        return int(bool(registry.issues))
    if args.mode == 'lan':
        try:
            require_transport()
        except NotImplementedError as exc:
            print(exc, flush=True)
            return 2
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
