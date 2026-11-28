"""Opt-in native Cobra qualification for an existing persistent Windows cabinet group."""
import argparse
from pathlib import Path
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hub.console import ShutdownController
from hub.cobra_qualification import read_only_check, relay_check
from platforms.windows_persistent_profiles import run_group


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--parent', type=Path, required=True)
    parser.add_argument('--name', required=True)
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--startup-timeout', type=int, default=130)
    parser.add_argument('--seconds', type=int, default=180)
    parser.add_argument('--sessions', type=int, default=1)
    parser.add_argument('--relay', action='store_true', help='explicit experimental bounded Cobra relay')
    parser.add_argument('--confirm-experimental-relay', action='store_true',
                        help='confirm read-only qualification passed and the two managed profiles are independent')
    args = parser.parse_args(argv)
    if args.relay != args.confirm_experimental_relay:
        parser.error('--relay and --confirm-experimental-relay must be used together')
    if not 1 <= args.startup_timeout <= 300 or not 1 <= args.seconds <= 1800 or not 1 <= args.sessions <= 5:
        parser.error('invalid timeout, duration or session count')
    if not args.relay and args.sessions != 1:
        parser.error('read-only qualification supports one session per invocation')
    if sys.platform != 'win32':
        parser.error('native qualification requires Windows')
    evidence = args.evidence.resolve()
    group = (args.parent/args.name).resolve()
    if evidence.exists() or evidence == group or evidence in group.parents or group in evidence.parents:
        parser.error('new evidence directory outside the cabinet group required')

    def runner(cohort, shutdown, *, notify):
        if args.relay:
            return relay_check(cohort, shutdown, evidence=evidence, confirmed=True, seconds=args.seconds,
                               startup_timeout=args.startup_timeout, sessions=args.sessions, notify=notify)
        return read_only_check(cohort, shutdown, evidence=evidence, startup_timeout=args.startup_timeout, notify=notify)

    shutdown = threading.Event()
    try:
        with ShutdownController(shutdown):
            run_group(args.parent, args.name, observe_hub=True, shutdown=shutdown,
                      hub_runner=runner, timeout=args.startup_timeout)
    except Exception as exc:
        print(f'{type(exc).__name__}: {exc}', file=sys.stderr)
        return 1
    return 130 if shutdown.is_set() else 0


if __name__ == '__main__':
    raise SystemExit(main())
