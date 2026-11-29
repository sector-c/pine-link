"""Explicit persistent Linux GT3 launcher; fresh cohorts only."""
import argparse
from functools import partial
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
from .manager import HubManager


def stop_process(process):
    stop_owned_processes((process,))


class Launcher:
    def __init__(self, hub, staging, exe, iso, profiles, runtimes):
        self.hub, self.staging = hub, staging
        self.exe, self.iso, self.profiles, self.runtimes = exe, iso, profiles, runtimes
        self.slots = tuple(s.endpoint for s in hub.snapshot())
        self.processes = {}
        self._last_resume_status = None
        self._last_control_ack = None

    def service_resume_status(self, *, force=False):
        """Publish state transitions from the owner loop, not the stdin thread."""
        status = self.staging.resume_status()
        if force or status != self._last_resume_status:
            print('RESUME', status.state.upper().replace('-', ' '),
                  'session', status.session, status.detail, flush=True)
        self._last_resume_status = status
        return status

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
                            '-fastboot', '-nofullscreen', '--', str(self.iso)], runtime)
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
                print('MENU', self.staging.menu_snapshot(self.staging.active[0]), flush=True)
            self.service_resume_status(force=True)
            print('QUEUE', self.staging.queue_status, flush=True)
            print('AUTOSTAGE', self.staging.autostaging.status, flush=True)
            return True
        if op == 'resume-status' and not values:
            self.service_resume_status(force=True)
            return True
        if op == 'result-probe' and not values:
            if self.staging.active is None:
                raise ValueError('active GT3 session required')
            print('RESULT CANDIDATES (NOT COMPLETION)',
                  self.staging.result_candidates(self.staging.active[0]), flush=True)
            return True
        if op == 'post-frame-audit' and not values:
            if self.staging.active is None:
                raise ValueError('active GT3 session required')
            print('POST-FRAME AUDIT (NOT AUTHORIZATION)',
                  self.staging.post_frame_audit(self.staging.active[0]), flush=True)
            return True
        if op == 'post-frame-control':
            if len(values) < 3 or values[-1] != 'confirm':
                raise ValueError('post-frame-control requires 2..8 slot numbers followed by CONFIRM')
            indices = tuple(int(v)-1 for v in values[:-1])
            if (not 2 <= len(indices) <= 8 or len(set(indices)) != len(indices)
                    or any(not 0 <= i < len(self.slots) for i in indices)):
                raise ValueError('invalid post-frame control target')
            transition = self.staging.post_frame_control(tuple(self.slots[i] for i in indices),
                                                         operator_confirmed=True)
            print('POST-FRAME CONTROL PENDING ACK; PFIS PERMANENTLY LOCKED', transition, flush=True)
            return True
        if op == 'post-frame-preview':
            indices = tuple(int(v)-1 for v in values)
            if (not 2 <= len(indices) <= 8 or len(set(indices)) != len(indices)
                    or any(not 0 <= i < len(self.slots) for i in indices)):
                raise ValueError('post-frame-preview requires 2..8 distinct slot numbers')
            print('POST-FRAME PREVIEW (DETACHED, NOT AUTHORIZATION)',
                  self.staging.post_frame_preview(tuple(self.slots[i] for i in indices)), flush=True)
            return True
        if op == 'reset' and not values:
            self.staging.autostaging.cancel()
            self.hub.reset_protocol()
            self.staging.reap()
            return True
        if op == 'end' and not values:
            self.staging.end_cohort()
            return True
        if op == 'stop' and values == ['all']:
            self.staging.stop()
            for p in self.processes.values():
                stop_process(p)
            return True
        if op == 'autostage':
            if values == ['status']:
                print('AUTOSTAGE', self.staging.autostaging.status, flush=True)
                return True
            if len(values) != 2 or values[1] != 'confirm':
                raise ValueError('autostage N CONFIRM or autostage status required')
            i = int(values[0])-1
            if not 0 <= i < len(self.slots):
                raise ValueError('invalid slot')
            self.staging.autostaging.arm(self.slots[i], operator_confirmed=True)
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
            raise ValueError('commands: launch N, stage N, autostage N CONFIRM, autostage status, connect N N..., check N N..., resize N N... CONFIRM, queue N N... CONFIRM, queue status/cancel, resume-status, result-probe, post-frame-audit, post-frame-preview N N..., post-frame-control N N... CONFIRM, end, stop N, stop all, reset, status, quit')
        indices = tuple(int(v)-1 for v in values)
        if any(not 0 <= i < len(self.slots) for i in indices) or len(set(indices)) != len(indices):
            raise ValueError('invalid or duplicate slot')
        if op == 'connect':
            self.staging.connect(self.slots[i] for i in indices)
            self.service_resume_status()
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
                self.staging.autostaging.cancel(self.slots[i])
                if self.hub.snapshot()[i].session:
                    self.staging.stop(self.slots[i])
                if i in self.processes:
                    stop_process(self.processes[i])
        return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pcsx2', type=Path, required=True)
    parser.add_argument('--iso', type=Path, required=True)
    parser.add_argument('--profiles', type=Path, nargs='+', required=True)
    parser.add_argument('--disposable', action='store_true', required=True)
    parser.add_argument('--experimental-first-pfim-topology', action='store_true',
                        help='research only: hold first real GT3 PFIM completion until native topology is populated; disabled by default')
    parser.add_argument('--observe-results', action='store_true',
                        help='experimental periodic read-only result candidates; never completion')
    parser.add_argument("--experimental-post-frame-control", action="store_true",
                        help="research-only control topology acknowledgement; never permits PFIS")
    args = parser.parse_args(argv)
    exe, iso = args.pcsx2.resolve(), args.iso.resolve()
    profiles = tuple(p.resolve() for p in args.profiles)
    root = Path(__file__).resolve().parents[1] / 'protocols'
    profile = scan(root).entries.get(IDENTITY)
    backend = get_backend()
    if (not backend.capabilities.managed_launch or not backend.capabilities.peer_identity or not exe.is_file() or not os.access(exe, os.X_OK)
            or not iso.is_file() or profile is None or profile.engine != 'gt3-managed-v1'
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
            from research.gt3.result_observe import sample_result_candidate
            # Opt-in on the actual persistent launcher, not an injected host
            # monkeypatch. The default cohort constructor is unchanged.
            if args.experimental_first_pfim_topology:
                from research.gt3.resident_nodes import FreshResidentCohort
                cohort_factory = partial(FreshResidentCohort,
                                         gate_first_pfim_until_topology=True)
                print('RESEARCH ONLY: first-PFIM topology gate enabled', flush=True)
            else:
                from research.gt3.resident_nodes import FreshResidentCohort
                cohort_factory = FreshResidentCohort
            staging = Gt3Staging(hub, cohort_factory=cohort_factory,
                                 menu_provider=sample_menu,
                                 result_provider=sample_result_candidate if args.observe_results else None,
                                 experimental_post_frame_control=args.experimental_post_frame_control)
            launcher = Launcher(hub, staging, exe, iso, profiles, runtimes)
            print('Persistent GT3 hub; launch N, pause original VM before i.LINK, stage N, autostage N CONFIRM, autostage status, connect N N..., check N N..., resize N N... CONFIRM, queue N N... CONFIRM, queue status/cancel, resume-status, result-probe, post-frame-audit, post-frame-preview N N..., post-frame-control N N... CONFIRM, status, end, stop N, stop all, reset, quit', flush=True)
            threading.Thread(target=read_commands, daemon=True).start()
            try:
                while not shutdown.is_set():
                    hub.tick(); staging.reap()
                    staging.autostaging.service()
                    prior_queue = staging.queue_status
                    current_queue = staging.service_queue()
                    if current_queue != prior_queue and (current_queue.state != prior_queue.state
                            or current_queue.state in ('failed', 'acknowledged', 'invalidated', 'expired')):
                        print('QUEUE', current_queue, flush=True)
                    launcher.service_resume_status()
                    if staging.active is not None:
                        transition = getattr(staging.active[1].cohort, '_lobby_transition', None)
                        if (getattr(transition, 'control_only', False) is True
                                and transition.acknowledged and launcher._last_control_ack is not transition):
                            print('POST-FRAME CONTROL ACKNOWLEDGED; PFIS STILL LOCKED', flush=True)
                            print('POST-FRAME ACK SAMPLES', transition.ack_samples, flush=True)
                            launcher._last_control_ack = transition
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
