"""Deprecated pause-gated Linux GT3 compatibility launcher; fresh cohorts only."""
import argparse
import os
from pathlib import Path
import queue
import signal
import subprocess
import sys
import tempfile
import threading

from protocol_registry import scan
from platforms import get_backend
from platforms.process import stop_owned_processes
from research.gt3.hook_transaction import IDENTITY
from research.gt3.menu_observe import sample_menu
from .gt3_staging import Gt3Staging
from .gt3_pine_status import summarize_native_relay
from .gt3_owned_automation import OwnedGt3Automation
from .manager import HubManager


def stop_process(process):
    stop_owned_processes((process,))


class Launcher:
    def __init__(self, hub, staging, exe, iso, profiles, runtimes):
        self.hub, self.staging = hub, staging
        self.exe, self.iso, self.profiles, self.runtimes = exe, iso, profiles, runtimes
        self.slots = tuple(s.endpoint for s in hub.snapshot())
        self.processes = {}
        self.automation = OwnedGt3Automation(self)

    def launch(self, i):
        if self.hub.protocol_snapshot().blocked:
            raise RuntimeError('protocol cleanup blocked')
        if i in self.processes and self.processes[i].poll() is None:
            raise ValueError('slot already running')
        s = self.hub.snapshot()[i]
        if s.session or s.quarantined:
            raise ValueError('slot not available')
        runtime = self.runtimes[i]
        # Each directory is private to this launcher. Remove stale sockets only
        # after the old owned process has exited.
        backend = get_backend()
        backend.clear_sockets(runtime)
        p = backend.launch([str(self.exe), '-batch', '-datapath', str(self.profiles[i]),
                            '-fastboot', '-nofullscreen', '--', str(self.iso[i] if isinstance(self.iso, tuple) else self.iso)], runtime)
        self.processes[i] = p
        try:
            self.staging.authorize(self.slots[i], p, explicitly_disposable=True)
        except BaseException:
            stop_process(p)
            raise

    def command(self, line):
        args = line.lower().split()
        if not args:
            return True
        op, *values = args
        if op == 'quit' and not values:
            return False
        if op == 'status' and not values:
            self.staging.reap()
            print('PROTOCOL', self.hub.protocol_snapshot(), flush=True)
            for i, s in enumerate(self.hub.snapshot()):
                stage = self.staging.stages.get(s.endpoint)
                print(i+1, s.lifecycle, stage[1].state if stage else '', flush=True)
            if self.staging.active:
                print('COHORT', self.staging.active[1].state, self.staging.active[1].status, flush=True)
                print('PINE EE', summarize_native_relay(self.staging.active[1].status), flush=True)
                print('MENU', self.staging.menu_snapshot(self.staging.active[0]), flush=True)
            print('QUEUE', self.staging.queue_status, flush=True)
            print('AUTOSTAGE', self.staging.auto_stage_status, flush=True)
            print('GT3 AUTOMATION', self.automation.status, flush=True)
            if self.staging.active:
                print('RACE', self.staging.race_snapshot(self.staging.active[0]), flush=True)
            return True
        if op == 'auto' and values == ['status']:
            print('GT3 AUTOMATION', self.automation.status, flush=True)
            return True
        if op == 'auto' and values == ['cancel']:
            print('GT3 AUTOMATION', self.automation.cancel(), flush=True)
            return True
        if op == 'auto' and values == ['start']:
            print('GT3 AUTOMATION', self.automation.start(tuple(range(len(self.profiles)))), flush=True)
            return True
        if op == 'reset' and not values:
            self.automation.cancel()
            self.hub.reset_protocol()
            self.staging.reap()
            return True
        if op == 'end' and not values:
            self.staging.end_cohort()
            return True
        if op == 'stop' and values == ['all']:
            self.automation.cancel()
            self.staging.stop()
            for p in self.processes.values():
                stop_process(p)
            return True
        if op == 'race' and values == ['status']:
            sid = self.staging.active[0] if self.staging.active else None
            print('RACE', self.staging.race_snapshot(sid), flush=True)
            if self.staging.active:
                print('PINE EE', summarize_native_relay(self.staging.active[1].status), flush=True)
            return True
        if op == 'autostage':
            if values == ['status']:
                print('AUTOSTAGE', self.staging.auto_stage_status, flush=True)
                return True
            if values == ['cancel']:
                print('AUTOSTAGE', self.staging.cancel_auto_staging(), flush=True)
                return True
            if len(values) < 2 or values[-1] != 'confirm':
                raise ValueError('autostage requires slots followed by CONFIRM, or status/cancel')
            indices = tuple(int(v)-1 for v in values[:-1])
            if (not indices or len(set(indices)) != len(indices) or
                    any(not 0 <= i < len(self.slots) for i in indices)):
                raise ValueError('invalid or duplicate autostage slot')
            print('AUTOSTAGE', self.staging.arm_auto_staging(
                tuple(self.slots[i] for i in indices), operator_confirmed=True), flush=True)
            return True
        if op == 'queue':
            if values == ['cancel']:
                print('QUEUE', self.staging.cancel_queue(), flush=True)
                return True
            if values == ['status']:
                print('QUEUE', self.staging.queue_status, flush=True)
                return True
            if len(values) < 3 or values[-1] != 'confirm':
                raise ValueError('queue requires 2..8 slots followed by CONFIRM, or status/cancel')
            indices = tuple(int(v)-1 for v in values[:-1])
            if (len(set(indices)) != len(indices) or
                    any(not 0 <= i < len(self.slots) for i in indices)):
                raise ValueError('invalid or duplicate queue slot')
            armed = self.staging.queue_resize(tuple(self.slots[i] for i in indices),
                                              operator_confirmed=True)
            print('QUEUE', armed, 'WAITING FOR NATIVE SAFETY GATE', flush=True)
            return True
        if op == 'resize':
            if len(values) < 3 or values[-1] != 'confirm':
                raise ValueError('resize requires 2..8 slot numbers followed by CONFIRM')
            indices = tuple(int(v)-1 for v in values[:-1])
            if (len(set(indices)) != len(indices) or
                    any(not 0 <= i < len(self.slots) for i in indices)):
                raise ValueError('invalid or duplicate resize slot')
            transition = self.staging.resize(tuple(self.slots[i] for i in indices),
                                             operator_confirmed=True)
            print('NATIVE RESIZE PENDING ACK', transition, flush=True)
            return True
        if op not in ('launch', 'stage', 'connect', 'check', 'stop') or not values:
            raise ValueError('commands: launch N, stage N, connect N N..., check N N..., resize N N... CONFIRM, queue N N... CONFIRM, queue status/cancel, autostage N... CONFIRM, autostage status/cancel, race status, end, stop N, stop all, reset, status, quit')
        indices = tuple(int(v)-1 for v in values)
        if any(not 0 <= i < len(self.slots) for i in indices) or len(set(indices)) != len(indices):
            raise ValueError('invalid or duplicate slot')
        if op == 'connect':
            self.staging.connect(self.slots[i] for i in indices)
        elif op == 'check':
            decision = self.staging.check_membership(
                tuple(self.slots[i] for i in indices), operator_confirmed=True)
            print('MEMBERSHIP PREFLIGHT', decision, 'NO TOPOLOGY CHANGE', flush=True)
        elif len(indices) != 1:
            raise ValueError('one slot required')
        else:
            i = indices[0]
            if op == 'launch':
                self.launch(i)
            elif op == 'stage':
                self.staging.stage(self.slots[i])
            else:
                if self.hub.snapshot()[i].session:
                    self.staging.stop(self.slots[i])
                if i in self.processes:
                    stop_process(self.processes[i])
        return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pcsx2', type=Path)
    parser.add_argument('--iso', type=Path)
    parser.add_argument('--profiles', type=Path, nargs='+')
    parser.add_argument('--disposable', action='store_true', required=True)
    parser.add_argument('--auto-start', action='store_true',
                        help='launch owned VMs and automatically stage/connect once all are safely paused')
    parser.add_argument('--adapter', choices=('legacy-paused', 'native-allocator-test'),
                        default='legacy-paused', help='select explicit native allocator qualification or deprecated compatibility')
    args = parser.parse_args(argv)
    if any(value is None for value in (args.pcsx2, args.iso, args.profiles)):
        parser.error('explicit executable, ISO and profiles required')
    if args.adapter == 'native-allocator-test':
        from .gt3_native_test import run
        return run(parser, args.pcsx2.resolve(), args.iso.resolve(),
                   tuple(p.resolve() for p in args.profiles), auto_start=args.auto_start)
    print('GT3 COMPATIBILITY: pause-gated adapter is deprecated; '
          'use --adapter native-allocator-test for explicit qualification.', file=sys.stderr, flush=True)
    profiles = tuple(p.resolve() for p in args.profiles)
    return _run(parser, args.pcsx2.resolve(), (args.iso.resolve(),)*len(profiles), profiles,
                auto_start=args.auto_start)


def _run(parser, exe, isos, profiles, *, auto_start=False):

    root = Path(__file__).resolve().parents[1] / 'protocols'
    profile = scan(root).entries.get(IDENTITY)
    backend = get_backend()
    if (not backend.capabilities.managed_launch or not backend.capabilities.peer_identity or not exe.is_file() or not os.access(exe, os.X_OK)
            or any(not iso.is_file() for iso in isos) or profile is None or profile.engine != 'gt3-managed-v1'
            or not 2 <= len(profiles) <= profile.nodes or any(not p.is_dir() for p in profiles)
            or len(set(profiles)) != len(profiles)
            or any(a in b.parents for a in profiles for b in profiles if a != b)):
        parser.error('Linux, original GT3 ISO, executable PCSX2 and 2..8 separate disposable profiles required')
    shutdown = threading.Event()
    commands = queue.Queue(maxsize=32)
    def read_commands():
        for line in sys.stdin:
            commands.put(line)
        commands.put(None)  # EOF follows all queued commands
    previous = {s: signal.signal(s, lambda *_: shutdown.set()) for s in (signal.SIGINT, signal.SIGTERM)}
    try:
        with tempfile.TemporaryDirectory(prefix='pine-gt3-hub-') as temp:
            runtimes = tuple(Path(temp)/str(i+1) for i in range(len(profiles)))
            for p in runtimes:
                p.mkdir(mode=0o700)
            hub = HubManager(tuple(backend.runtime_slot(p) for p in runtimes),
                             registry_provider=lambda: scan(root), retry_initial=.2, retry_max=2)
            staging = Gt3Staging(hub, menu_provider=sample_menu)
            print('GT3 original PFIM keys: unmodified (no coalescing or refresh)', flush=True)
            launcher = Launcher(hub, staging, exe, isos, profiles, runtimes)
            print('Persistent GT3 hub; auto start/status/cancel, launch N, pause original VM before i.LINK, stage N, connect N N..., check N N..., resize N N... CONFIRM, queue N N... CONFIRM, queue status/cancel, autostage N... CONFIRM, autostage status/cancel, race status, status, end, stop N, stop all, reset, quit', flush=True)
            threading.Thread(target=read_commands, daemon=True).start()
            try:
                if auto_start:
                    print('GT3 AUTOMATION',
                          launcher.automation.start(tuple(range(len(profiles)))), flush=True)
                while not shutdown.is_set():
                    hub.tick(); staging.reap()
                    prior_stage = staging.auto_stage_status
                    current_stage = staging.service_auto_staging()
                    prior_auto = launcher.automation.status
                    current_auto = launcher.automation.poll()
                    if current_auto != prior_auto:
                        print('GT3 AUTOMATION', current_auto, flush=True)
                    if current_stage != prior_stage and (current_stage.state != prior_stage.state
                            or current_stage.state in ('staged','failed','invalidated','expired')):
                        print('AUTOSTAGE', current_stage, flush=True)
                    prior_queue = staging.queue_status
                    current_queue = staging.service_queue()
                    if current_queue != prior_queue and (current_queue.state != prior_queue.state
                            or current_queue.state in ('failed', 'acknowledged', 'invalidated', 'expired')):
                        print('QUEUE', current_queue, flush=True)
                    for event in hub.drain_events():
                        print(event, flush=True)
                    try:
                        line = commands.get_nowait()
                    except queue.Empty:
                        line = ''
                    try:
                        if line is None or not launcher.command(line):
                            break
                    except (RuntimeError, ValueError, OSError) as exc:
                        print('COMMAND REJECTED:', exc, flush=True)
                    shutdown.wait(.02 if staging.active else .1)
            finally:
                try:
                    hub.close()
                finally:
                    errors = []
                    for p in launcher.processes.values():
                        try:
                            stop_process(p)
                        except Exception as exc:
                            errors.append(exc)
                    if errors:
                        raise RuntimeError('owned process cleanup unconfirmed') from errors[0]
            return int(hub.cleanup_failed)
    finally:
        for s, handler in previous.items():
            signal.signal(s, handler)


if __name__ == '__main__':
    raise SystemExit(main())
