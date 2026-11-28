"""Experimental Windows owned-cohort qualification; never attaches a game relay."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
import time

# Allow execution by filename from any working directory.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from platforms.windows_cohort import QualificationCohort
from platforms.windows_launch import prepare_launches


def run(executable, pairs, *, launch=False, confirmed=False, timeout=30, automatic_ports=False,
        preflight=prepare_launches, cohort_factory=QualificationCohort,
        clock=time.monotonic, sleep=time.sleep, platform=sys.platform):
    """Return a diagnostic report; no PINE requests or relay authorization."""
    report = {'schema': 1, 'native_windows': platform == 'win32',
              'launch_requested': launch, 'ownership_observed': False,
              'cleanup_confirmed': None, 'relay_authorized': False,
              'pass': False, 'plans': []}
    cohort = None
    try:
        if not 0 < timeout <= 300:
            raise ValueError('timeout must be in (0, 300] seconds')
        if launch and (not confirmed or platform != 'win32'):
            raise ValueError('launch requires native Windows and explicit disposable-profile confirmation')
        pairs = tuple(pairs)
        plans = (preflight(executable, pairs, automatic_ports=True) if automatic_ports
                 else preflight(executable, pairs))
        report['plans'] = [{**asdict(p), 'profile': str(p.profile)} for p in plans]
        if not launch:
            report['pass'] = True  # launch-plan validation only
            return report
        cohort = (cohort_factory(executable, pairs, automatic_ports=True) if automatic_ports
                  else cohort_factory(executable, pairs))
        cohort.start()
        if automatic_ports:
            plans = cohort.plans
            report['plans'] = [{**asdict(p), 'profile': str(p.profile)} for p in plans]
        deadline = clock() + timeout
        while True:
            evidence = cohort.observe_ownership()
            report['ports'] = evidence
            if set(evidence) == {p.port for p in plans} and all(evidence.values()):
                report['ownership_observed'] = True
                break
            remaining = deadline - clock()
            if remaining <= 0:
                raise TimeoutError('owned TCP connections were not established before timeout')
            sleep(min(.1, remaining))
    except Exception as exc:
        report['error'] = f'{type(exc).__name__}: {exc}'
    finally:
        if cohort is not None:
            try:
                cohort.close()
            except Exception as exc:
                report['cleanup_confirmed'] = False
                report['cleanup_error'] = f'{type(exc).__name__}: {exc}'
            else:
                report['cleanup_confirmed'] = True
    report['pass'] = (report['ownership_observed'] and report['cleanup_confirmed'] is True
                      and 'error' not in report)
    return report


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--emulator', type=Path, required=True)
    p.add_argument('--cabinet', nargs=2, action='append', required=True, metavar=('PROFILE', 'GAME'))
    p.add_argument('--launch', action='store_true', help='actually start fresh owned emulator jobs')
    p.add_argument('--confirm-disposable-profiles', action='store_true',
                   help='confirm trusted parent paths and disposable independently initialized profiles')
    p.add_argument('--automatic-ports', action='store_true',
                   help='allocate new ports and edit PINESlot in confirmed disposable profiles')
    p.add_argument('--timeout', type=float, default=30)
    a = p.parse_args(argv)
    report = run(a.emulator, a.cabinet, launch=a.launch,
                 confirmed=a.confirm_disposable_profiles, timeout=a.timeout,
                 automatic_ports=a.automatic_ports)
    print(json.dumps(report, indent=2))
    return 0 if report['pass'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
