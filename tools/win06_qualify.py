"""Provision disposable Windows profiles and optionally qualify owned launches.

No PINE memory requests or writable game-relay admission.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from platforms.windows_profiles import GeneratedProfiles
from platforms.windows_cohort import QualificationCohort
from tools.win02_qualify import run


def qualify(emulator, parent, pairs, *, confirmed=False, launch=False,
            discard=False, timeout=30, exercise_restart=False,
            profiles_factory=GeneratedProfiles, runner=run,
            cohort_factory=QualificationCohort):
    report = {'pass': False, 'relay_authorized': False, 'generated_root': None,
              'discarded': False, 'source_templates_modified': False}
    generated = None
    try:
        if not confirmed:
            raise ValueError('explicit inactive-template and trusted-parent confirmation required')
        if exercise_restart and not launch:
            raise ValueError('restart exercise requires launch')
        generated = profiles_factory(parent)
        report['generated_root'] = str(generated.root)
        plans = generated.provision(pairs)
        def factory(executable, profile_pairs, **kwargs):
            return cohort_factory(executable, profile_pairs,
                                  instance_env=generated.environments, **kwargs)
        result = runner(emulator, plans, launch=launch, confirmed=True,
                        timeout=timeout, automatic_ports=True,
                        exercise_restart=exercise_restart, cohort_factory=factory)
        report.update(result)
        # Preserve uncertain, unsuccessful or interrupted runs for diagnosis.
        if discard and report['pass'] and (not launch or report.get('cleanup_confirmed') is True):
            generated.discard(cleanup_confirmed=True)
            report['discarded'] = True
    except Exception as exc:
        report['pass'] = False
        report['error'] = f'{type(exc).__name__}: {exc}'
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--emulator', type=Path, required=True)
    parser.add_argument('--parent', type=Path, required=True,
                        help='existing trusted local directory for fresh profile groups')
    parser.add_argument('--cabinet', nargs=2, action='append', required=True,
                        metavar=('TEMPLATE', 'GAME'))
    parser.add_argument('--confirm-inactive-templates', action='store_true',
                        help='confirm templates are inactive and parent/emulator are trusted')
    parser.add_argument('--launch', action='store_true')
    parser.add_argument('--discard-generated-profiles', action='store_true',
                        help='remove only the fresh generated group after a successful run')
    parser.add_argument('--exercise-restart', action='store_true')
    parser.add_argument('--timeout', type=float, default=30)
    args = parser.parse_args(argv)
    report = qualify(args.emulator, args.parent, args.cabinet,
                     confirmed=args.confirm_inactive_templates, launch=args.launch,
                     discard=args.discard_generated_profiles,
                     timeout=args.timeout, exercise_restart=args.exercise_restart)
    print(json.dumps(report, indent=2))
    return 0 if report['pass'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
