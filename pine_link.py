#!/usr/bin/env python3
"""PiNE.LINK: automatic eight-node discovery with a compatible legacy pair mode."""
import signal
import struct
import sys
import threading
import time
from pine_sol import Pine, discover
from protocol_registry import scan
from arcade_profiles import PROFILES as ARCADE_PROFILES, EX, JP, is_arcade
from arcade_discovery import select_arcade_pair, observe_pair
from engines.ee_ring_relay import RingRelay
from engines.ee_ss2_ring_relay import SS2RingRelay, SS2SessionUncertain, ENGINE as SS2_ENGINE
from engines.system2x6_observe import ArcadeObserver, ENGINE as ARCADE_ENGINE, cli as arcade_cli
from engines.gt3_pine_relay import GT3PineRelay, GT3SessionUncertain, ENGINE as GT3_ENGINE

from pine_config import parse_args, describe, DEFAULT_PROTOCOLS
from pine_lan import require_transport
from platforms.timer_resolution import request_1ms_timer
# Engine types, not game IDs. No arbitrary Python import from a profile or guest.
ENGINES = {'ee-ring-relay-v1': RingRelay, ARCADE_ENGINE: ArcadeObserver, SS2_ENGINE: SS2RingRelay,
           GT3_ENGINE: GT3PineRelay}


def select_protocol(a,b,registry):
    if a is None or b is None: return None,'Waiting for both endpoints'
    if is_arcade(a) or is_arcade(b): return None,'Arcade requires fingerprint discovery; no retail writes'
    if a[0] != b[0]: return None,'Game/revision mismatch; no writes'
    if a[0] not in registry.entries: return None,'No valid matching protocol; no writes'
    if a[1]!=0 or b[1]!=0: return None,'Waiting for running VMs'
    return registry.entries[a[0]],'Compatible pair detected'


def supervise(a,b,shutdown,deadline=float('inf'),interval=.5,protocol_dir=DEFAULT_PROTOCOLS, *, cobra_auto=False):
    last = None; last_registry = None; waiting = False; exit_status = 0
    blocked = (); restart_waiting = False
    if cobra_auto:
        from adapters.cobra.auto import eligible, connect_pair, observed_generations, EvidenceRetention
        retention = EvidenceRetention()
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
        if blocked:
            generations = observed_generations(a,b) if ia is not None and ib is not None else None
            if generations is None or any(g in blocked for g in generations):
                if not restart_waiting:
                    print('COBRA: waiting for both fresh emulator process generations; no writes',flush=True)
                    restart_waiting=True
                shutdown.wait(interval)
                continue
            blocked=();restart_waiting=False;last=None;waiting=False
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
                          '(automatic direct opt-in)' if cobra_auto and arcade.profile in (EX, JP)
                          else '(no automatic writes)',flush=True)
                last=key;waiting=False
            if cobra_auto and arcade.profile in (EX, JP):
                if eligible(a, b):
                    generations = observed_generations(a,b)
                    if generations is not None:
                        # Conservative: even failed admission requires fresh processes.
                        # The pinned session also checks this exact ordered pair.
                        blocked = generations
                        status = connect_pair(a,b,shutdown,deadline,generations=generations,retention=retention,profile=arcade.profile)
                        if status: exit_status=1
                        last=None;waiting=False
                    shutdown.wait(interval)
                    continue
            if arcade.profile:
                try:
                    rows=observe_pair(a,b,arcade,ENGINES[arcade.engine])
                    if not waiting:
                        print('ARCADE OBSERVATION ACTIVE:',tuple(row['revision'] for row in rows),flush=True)
                        waiting=True
                except (OSError,EOFError,RuntimeError,ValueError,struct.error) as exc:
                    print('ARCADE OBSERVATION STOPPED:',exc,flush=True);last=None;waiting=False
            shutdown.wait(interval)
            continue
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
            except SS2SessionUncertain as e:
                print('SS2 SESSION UNCONFIRMED:',e,flush=True);exit_status=1;shutdown.set()
            except GT3SessionUncertain as e:
                print('GT3 SESSION UNCONFIRMED:',e,'Restart the affected VM before linking again.',flush=True)
                exit_status=1;shutdown.set()
            except (OSError,EOFError,RuntimeError,ValueError) as e:
                print('SESSION ENDED:',e,flush=True);last=None;waiting=False
        shutdown.wait(interval)
    print('PiNE.LINK stopped',flush=True)
    return exit_status


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # Windows waits otherwise round up to the ~15.6 ms timer tick (one frame),
    # and the relays miss guest data that the game overwrites every frame.
    if request_1ms_timer():
        print('Windows timer: 1 ms', flush=True)
    elif sys.platform == 'win32':
        print('WARNING: Windows did not grant a 1 ms timer; relay polls may miss frames', flush=True)
    if argv[:1] in (['--card-swap'], ['--card-insert'], ['--card-remove']):
        from hub.card_swap import main as swap_card
        return swap_card(argv)
    if argv[:1] == ['--reader-cards-ui']:
        from hub.card_gui import main as card_gui
        return card_gui(argv[1:])
    # Explicit research mode, never auto-selected from a writable .protocol.
    if argv[:1] == ['--tc3-arcade-probe']:
        from engines.system2x6_tc3 import cli as tc3_probe
        return tc3_probe(argv[1:], Pine)
    if argv[:1] == ['--arcade-probe']:
        return arcade_cli(argv[1:], Pine, ENGINES[ARCADE_ENGINE])
    # Time Crisis 3 arcade (NM00012 JP/EX/US): explicit two-endpoint mode only.
    if argv[:1] == ['--tc3-link']:
        from engines.system246_tc3_ring_relay import cli as tc3_cli
        return tc3_cli(argv[1:], Pine)
    # Tekken 5 DR (NM00026) cab -> Live Monitor feed: explicit mode only
    # (two endpoints, or a read-only scan of the PINE slots for one of each).
    if argv[:1] == ['--t5dr-live']:
        from engines.system256_t5dr_live_relay import cli as t5dr_cli
        return t5dr_cli(argv[1:], Pine)
    # Ridge Racer V (NM00001) arcade link: explicit two-endpoint mode only.
    if argv[:1] == ['--rrv-link']:
        from engines.system246_ilsock_relay import cli as rrv_cli
        return rrv_cli(argv[1:], Pine)
    if argv[:1] == ['--cobra-windows-direct-session']:
        from adapters.cobra.windows_session import main as windows_session
        return windows_session(argv[1:])
    if argv[:1] == ['--cobra-direct-session']:
        from adapters.cobra.direct_session import main as cobra_session
        return cobra_session(argv[1:])
    if argv[:1] == ['--cobra-direct-check']:
        from adapters.cobra.direct import main as cobra_check
        return cobra_check(argv[1:])
    if argv[:1] == ['--cobra-managed']:
        from research.cobra_managed import main as cobra_cli
        return cobra_cli(argv[1:])
    if argv[:1] == ['--cobra-continuous']:
        from research.cobra_continuous_session import main as cobra_cli
        return cobra_cli(argv[1:])
    if argv[:1] == ['--hub']:
        from hub.cli import main as hub_cli
        return hub_cli(argv[1:])
    # The persistent hub is the default. Preserve explicit pair/legacy and
    # unfinished LAN commands, including their existing safety checks.
    legacy_flags = {'--legacy-pair', '--pine', '--local', '--lan', '--host', '--join',
                    '--bind', '--port', '--list-protocols'}
    legacy = any(arg in legacy_flags for arg in argv) or any(not arg.startswith('-')
             for arg in argv[:1])
    if not legacy:
        from hub.cli import main as hub_cli
        return hub_cli(argv)
    if '--legacy-pair' in argv:
        argv.remove('--legacy-pair')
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
        return supervise(a,b,shutdown,deadline,args.scan_interval,args.protocol_dir, cobra_auto=args.cobra_auto)
    finally:
        a.close()
        b.close()


if __name__=='__main__': raise SystemExit(main())
