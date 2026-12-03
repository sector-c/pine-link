"""Explicit, operator-guided GT3 native-allocator qualification launcher.

This is a test entry point for fresh, disposable Linux stock PCSX2 processes.
It reuses the PR #81 fileless cohort implementation, not the pause-gated
compatibility installer. Menu input belongs to the operator; the operator
must keep exclusive control of both guest windows and obey the staging prompts.
There is no automatic fallback, live uninstall, or reset recovery.
"""
import configparser
import os
from pathlib import Path
import select
import shutil
import signal
import sys
import tempfile
import threading
import time

from platforms import get_backend
from platforms.process import stop_owned_processes
from .gt3_native_startup import NativeAllocatorStartup, PeerStartup, Phase


class TestStopped(Exception):
    pass


def validate_profiles(profiles):
    """Reject shared, nested, patched, or incompletely configured test profiles."""
    profiles = tuple(Path(p).resolve() for p in profiles)
    if (len(profiles) != 2 or len(set(profiles)) != 2
            or any(a in b.parents for a in profiles for b in profiles if a != b)
            or any(not p.is_dir() for p in profiles)):
        raise ValueError('native allocator test requires two separate disposable profiles')
    slots = []
    for profile in profiles:
        # Stock PCSX2 2.9.129 started with `-datapath <profile>` reads and
        # writes <profile>/PCSX2/inis, patches and cheats (observed live in
        # the sandbox), not <profile>/inis. Check every settings root that
        # exists so a pnach or enabled patches cannot hide in the other one.
        roots = [r for r in (profile, profile / 'PCSX2') if (r / 'inis' / 'PCSX2.ini').is_file()]
        if not roots:
            raise ValueError(f'{profile}: missing inis/PCSX2.ini (or PCSX2/inis/PCSX2.ini)')
        profile_slots = set()
        for root in roots:
            ini = root / 'inis' / 'PCSX2.ini'
            cfg = configparser.ConfigParser(interpolation=None)
            with ini.open(encoding='utf-8-sig') as stream:
                cfg.read_file(stream)
            def setting(name):
                values = [cfg[s][name] for s in cfg.sections() if name in cfg[s]]
                if not values or len(set(values)) != 1:
                    raise ValueError(f'{ini}: missing or ambiguous {name}')
                return values[0].strip()
            if setting('EnablePINE').lower() != 'true':
                raise ValueError(f'{ini}: enable PINE')
            for name in ('EnablePatches', 'EnableCheats', 'EnableWideScreenPatches'):
                if setting(name).lower() != 'false':
                    raise ValueError(f'{ini}: disable {name} for the native test')
            profile_slots.add(int(setting('PINESlot')))
        for root in (profile, profile / 'PCSX2'):
            if any(p.is_file() and p.suffix.lower() == '.pnach'
                   for folder in ('patches', 'cheats') for p in (root/folder).rglob('*')):
                raise ValueError(f'{root}: remove external pnach files from the disposable profile')
        if len(profile_slots) != 1:
            raise ValueError(f'{profile}: PINESlot differs between settings roots')
        slot = profile_slots.pop()
        if not 1 <= slot <= 65535:
            raise ValueError('invalid PINE slot')
        slots.append(slot)
    if len(set(slots)) != len(slots):
        raise ValueError('each disposable PCSX2 profile needs a different PINE slot')
    return profiles


def _running(processes, stop):
    if stop.is_set():
        raise TestStopped()
    if any(p.poll() is not None for p in processes):
        raise RuntimeError('owned emulator exited; no live reattachment permitted')


def _confirm(message, processes, stop, timeout=600):
    print(message, flush=True)
    print('Type ready when BOTH windows match; type quit to stop.', flush=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        _running(processes, stop)
        if not select.select([sys.stdin], [], [], .2)[0]:
            continue
        line = sys.stdin.readline()
        if not line or line.strip().lower() == 'quit':
            raise TestStopped()
        if line.strip().lower() == 'ready':
            return
        print('Expected ready or quit.', flush=True)
    raise RuntimeError('operator confirmation timed out')


def _wait(probe, processes, stop, *, timeout=600, delay=.05):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        _running(processes, stop)
        result = probe()
        if result is not None:
            return result
        stop.wait(delay)
    raise RuntimeError('native startup timed out; restart both owned guests')


def run(parser, exe, iso, profiles, *, auto_start):
    """Run a deliberate native test; never attach to pre-existing emulators."""
    if not sys.platform.startswith('linux'):
        parser.error('native allocator qualification currently requires Linux stock PCSX2 2.9.129')
    if not auto_start:
        parser.error('native allocator qualification requires --auto-start')
    if not sys.stdin.isatty():
        parser.error('native allocator test requires an interactive terminal')
    if not exe.is_file() or not os.access(exe, os.X_OK) or not iso.is_file():
        parser.error('explicit executable and original GT3 ISO required')
    try:
        profiles = validate_profiles(profiles)
    except (OSError, ValueError, configparser.Error) as exc:
        parser.error(str(exc))
    missing = [name for name in ('clang', 'ld.lld', 'llvm-objcopy') if not shutil.which(name)]
    if missing:
        parser.error('missing native build tools: ' + ', '.join(missing))

    # Import only on this explicitly selected test route. Ordinary startup
    # and other games do not load the research installer.
    from research.gt3.live_native_alloc import Pine, verify_iso
    from research.gt3 import fileless_dynamic_cohort as native

    backend = get_backend()
    stop = threading.Event()
    processes, peers, locks = [], [], []
    host = None
    runtime = None
    result = 0
    handlers = {s: signal.signal(s, lambda *_: stop.set())
                for s in (signal.SIGINT, signal.SIGTERM)}
    try:
        print('GT3 NATIVE ALLOCATOR TEST: owned Linux stock PCSX2 only; not production-qualified.',
              flush=True)
        print('Verifying original ISO and offline guest build tools...', flush=True)
        verify_iso(iso)
        native.compile_gate()
        _running(processes, stop)
        for profile in profiles:
            locks.append(backend.lock_profile(profile / '.pine-gt3-test.lock'))
        runtime = Path(tempfile.mkdtemp(prefix='pine-gt3-native-'))
        runtimes = tuple(runtime / str(i+1) for i in range(2))
        for folder in runtimes:
            folder.mkdir(mode=0o700)
        for profile, folder in zip(profiles, runtimes):
            _running(processes, stop)
            process = backend.launch([str(exe), '-batch', '-datapath', str(profile),
                                      '-fastboot', '-nofullscreen', '--', str(iso)], folder)
            processes.append(process)
        ids = tuple(p.pid for p in processes)
        startup = NativeAllocatorStartup(ids)

        _confirm('Navigate BOTH games to Arcade Mode and highlight I.LINK Battle. '
                 'Do NOT select it yet. Keep both controllers idle while PiNE.LINK stages.',
                 processes, stop)
        for folder, process in zip(runtimes, processes):
            sockets = backend.private_sockets(folder)
            if len(sockets) != 1:
                raise RuntimeError('expected one private PINE socket per launched emulator')
            peer = Pine(sockets[0])
            peers.append(peer)
            if not backend.verify_peer(peer.sock, process.pid):
                raise RuntimeError('PINE socket does not belong to the owned emulator')
            native.owner_check(peer, process)
            native.original_driver_idle(peer)

        def observe(**flags):
            rows = tuple(PeerStartup(original_running=True, input_owned=True,
                                     arcade_ilink_selected=True, **flags) for _ in peers)
            decision = startup.observe(ids, rows)
            if decision.phase == Phase.FAILED:
                raise RuntimeError(decision.detail)
            print('GT3 NATIVE', decision.phase.value, decision.detail, flush=True)
            return decision

        observe()
        native.install_unarmed_gate(peers, processes, explicitly_disposable=True)
        print('GT3 NATIVE: select I.LINK Battle once on BOTH consoles, then stop input.',
              flush=True)

        def allocated():
            for peer, process in zip(peers, processes):
                native.owner_check(peer, process)
            pointers = tuple(native.words(peer, (native.POINTER,))[0] for peer in peers)
            return pointers if all(pointers) else None
        pointers = _wait(allocated, processes, stop)
        _confirm('Both native allocator returns were observed. Return BOTH windows to the '
                 'Arcade I.LINK Battle highlight if necessary. Do not select it again yet.',
                 processes, stop)
        for peer, pointer in zip(peers, pointers):
            native._verify_native_pointer(peer, pointer)
        observe(native_allocation_verified=True)

        packages = native.upload_native_payloads(peers, processes, explicitly_disposable=True)
        host = native.FilelessDynamicHost(peers, processes, packages, explicitly_disposable=True)
        host.attach()
        host.arm()
        observe(native_allocation_verified=True, package_staged=True, host_armed=True)
        print('GT3 NATIVE: select I.LINK Battle a second time on BOTH consoles. '
              'Wait for both native workers to become ready.', flush=True)

        def installed():
            status = host.poll()
            return status if tuple(status['states']) == (2, 2) and all(status['workers_ready']) else None
        status = _wait(installed, processes, stop, delay=.005)
        observe(native_allocation_verified=True, package_staged=True, host_armed=True,
                installed=True, worker_ready=True)
        print('GT3 NATIVE READY: enter I.LINK Battle again if back at Arcade. '
              'Select COMPETE (not Broadcast) on both consoles within the join window. '
              'Ctrl+C ends the owned test; normal race/menu navigation is yours.', flush=True)
        last = 0.
        while not stop.is_set():
            _running(processes, stop)
            status = host.poll()
            if tuple(status['states']) != (2,2) or not all(status['workers_ready']):
                raise RuntimeError('installed native cohort lost readiness')
            now = time.monotonic()
            if now-last >= 5:
                print('GT3 NATIVE STATUS', status, flush=True)
                last = now
            stop.wait(.005)
    except TestStopped:
        pass
    except Exception as exc:
        print('GT3 NATIVE TEST FAILED:', exc, file=sys.stderr, flush=True)
        result = 1
    finally:
        try:
            # Never attempt to undo a running guest installer or free its arena.
            exits = stop_owned_processes(processes)
            if host is not None:
                host.close_after_all_guest_processes_exit(verified_all_exited=True)
            for peer in peers:
                peer.close()
            print('GT3 NATIVE TEST: owned process exit codes', exits, flush=True)
        except Exception as exc:
            print('GT3 NATIVE CLEANUP UNCONFIRMED:', exc, file=sys.stderr, flush=True)
            result = 1
        finally:
            if all(p.poll() is not None for p in processes):
                for lock in locks:
                    backend.unlock_profile(lock)
                if runtime is not None:
                    shutil.rmtree(runtime, ignore_errors=True)
            else:
                print('Retaining runtime directory for cleanup:', runtime, file=sys.stderr)
            for sig, handler in handlers.items():
                signal.signal(sig, handler)
    return result
