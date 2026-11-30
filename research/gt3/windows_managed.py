"""Explicitly opted-in, unqualified Windows GT3 native-adapter research launcher.

Never attaches to external emulator PIDs. Only original Job Object-owned Windows
PCSX2 instances with independent private profiles and pinned local TCP PINE
connections may enter an explicitly confirmed, bounded disposable experiment.
Not a release candidate; no Windows native gameplay qualification is claimed.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import time

from pine_go import Pine
from platforms.windows_cohort import QualificationCohort, CohortWindowsBackend
from platforms.windows_gt3_process import OwnedGt3Process
from research.gt3.managed_install import ManagedGt3Installation
from research.gt3.windows_preflight import (OwnedGt3Reader, gt3_launch_plans,
                                              verify_paused_unconnected_gt3)


class PendingNativeRun:
    """Durable fail-closed marker in each locked disposable GT3 profile.

    Never clear markers on uncertain native host or Job Object disposal.
    The next invocation refuses these profiles until independently reviewed.
    """
    NAME = '.pinelink-gt3-native-pending'

    def __init__(self, roots):
        self.paths = tuple(Path(root)/self.NAME for root in roots)
        self.active = []
        if any(path.exists() or path.is_symlink() for path in self.paths):
            raise RuntimeError('prior Windows GT3 native session requires cleanup review')

    def arm(self):
        if self.active:
            raise RuntimeError('GT3 native session marker already armed')
        for path in self.paths:
            # Exclusive create, never replace a previous uncertain run.
            with path.open('x', encoding='utf-8') as out:
                self.active.append(path)
                json.dump({'mode': 'experimental-gt3-native', 'pid': os.getpid(),
                           'cleanup_confirmed': False}, out)
                out.flush()
                os.fsync(out.fileno())

    def clear(self):
        for path in self.active:
            if path.is_symlink() or not path.is_file():
                raise RuntimeError('GT3 native run marker identity changed')
            path.unlink()
        self.active.clear()


class OwnedGt3Writer(OwnedGt3Reader):
    """Write-capable only for an explicitly owned, verified disposable cohort."""
    def __init__(self, cabinet, backend, *, confirmed=False):
        if confirmed is not True:
            raise ValueError('GT3 guest writes require explicit research authorization')
        super().__init__(cabinet, backend)

    def call(self, command):
        # Every native memory operation checks the original retained process
        # and the pinned connection; on error Pine.call() closes and refuses
        # reconnection under its pinned transport epoch.
        self.check()
        return Pine.call(self, command)


def run_windows_experiment(executable, iso, profiles, *, confirmed_disposable=False,
                           confirmed_guest_writes=False, timeout=90, seconds=180,
                           pause_confirmation=input, cohort_factory=QualificationCohort,
                           writer_factory=OwnedGt3Writer,
                           session_factory=ManagedGt3Installation,
                           marker_factory=PendingNativeRun,
                           clock=time.monotonic, sleep=time.sleep):
    """One bounded native session; both guest and Job lifetime remain disposable."""
    if sys.platform != 'win32':
        raise RuntimeError('native Windows required')
    if confirmed_disposable is not True or confirmed_guest_writes is not True:
        raise ValueError('both disposable profile and native guest-write confirmation required')
    if type(timeout) is not int or not 5 <= timeout <= 300 or \
            type(seconds) is not int or not 1 <= seconds <= 1800:
        raise ValueError('bounded startup timeout and session duration required')
    if shutil.which('clang') is None or shutil.which('ld.lld') is None:
        raise RuntimeError('Clang and LLD MIPS cross-toolchain required before launch')
    executable, iso = Path(executable).absolute(), Path(iso).absolute()
    profiles = tuple(Path(root).absolute() for root in profiles)
    if not 2 <= len(profiles) <= 8 or len(set(profiles)) != len(profiles):
        raise ValueError('2..8 separate disposable profiles required')
    markers = marker_factory(profiles)
    pairs = tuple((root, iso) for root in profiles)
    gt3_launch_plans(executable, pairs)
    cohort = cohort_factory(executable, pairs, preflight=gt3_launch_plans)
    peers, processes = [], []
    session = None
    try:
        cohort.start()
        deadline = clock() + timeout
        for plan in cohort.plans:
            remaining = deadline - clock()
            if remaining <= 0:
                raise TimeoutError('owned Windows GT3 listener startup timed out')
            cohort.wait_ready(plan.port, timeout=remaining)
        pause_confirmation('Pause ALL GT3 emulators before i.LINK Battle. Press Enter to install EXPERIMENTAL native hooks: ')
        backend = CohortWindowsBackend(cohort, strict_discovery=True)
        for plan in cohort.plans:
            cabinet = cohort.cabinet_process(plan.port)
            process = OwnedGt3Process(cohort, cabinet)
            peer = writer_factory(cabinet, backend, confirmed=True)
            processes.append(process)
            peers.append(peer)
            peer.open_verified()
            verify_paused_unconnected_gt3(peer)
        # All clients must be verified, paused and unconnected before the
        # existing native installer can write any guest memory.
        for peer in peers:
            peer.check()
        markers.arm()  # Must precede ANY native allocation or hook write.
        session = session_factory(peers, processes, explicitly_disposable=True)
        session.install()
        deadline = clock() + seconds
        polls = 0
        while clock() < deadline:
            session.poll()
            polls += 1
            sleep(min(.02, max(0, deadline - clock())))
        return {'status': 'bounded-experimental-session-complete',
                'nodes': len(peers), 'polls': polls,
                'native_windows_gameplay_qualified': False}
    finally:
        # On partial writes, full Job disposal is mandatory before detaching
        # the guest adapter's host. Preserve durable markers on ANY uncertainty.
        errors = []
        try:
            if session is not None:
                session.dispose()
        except BaseException as exc:
            errors.append(exc)
        for peer in peers:
            try:
                peer.close()
            except BaseException as exc:
                errors.append(exc)
        try:
            cohort.close()
        except BaseException as exc:
            errors.append(exc)
        if (not errors and cohort.state == 'closed' and
                (session is None or session.state == 'closed')):
            markers.clear()
        if errors:
            raise RuntimeError('Windows GT3 owned job/native host cleanup unconfirmed; '
                               'retain pending markers and inspect profile') from errors[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pcsx2', type=Path, required=True)
    parser.add_argument('--iso', type=Path, required=True)
    parser.add_argument('--profiles', type=Path, nargs='+', required=True)
    parser.add_argument('--confirm-disposable', action='store_true', required=True)
    parser.add_argument('--confirm-experimental-guest-writes', action='store_true', required=True)
    parser.add_argument('--startup-timeout', type=int, default=90)
    parser.add_argument('--seconds', type=int, default=180)
    args = parser.parse_args(argv)
    try:
        report = run_windows_experiment(args.pcsx2, args.iso, args.profiles,
             confirmed_disposable=args.confirm_disposable,
             confirmed_guest_writes=args.confirm_experimental_guest_writes,
             timeout=args.startup_timeout, seconds=args.seconds)
        print(json.dumps(report, indent=2))
        return 0
    except KeyboardInterrupt:
        return 130
    except (OSError, RuntimeError, ValueError, TimeoutError) as exc:
        parser.exit(1, f'Windows GT3 native research rejected: {exc}\n')


if __name__ == '__main__':
    raise SystemExit(main())
