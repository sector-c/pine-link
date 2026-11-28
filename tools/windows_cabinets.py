"""Create and reuse named Windows cabinet groups; no game relay admission."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from platforms.windows_persistent_profiles import (initialize, register_existing, run_group,
                                                    recover_after_reboot)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    init = sub.add_parser('init', help='optional: copy inactive templates once; never overwrite')
    register = sub.add_parser('register', help='reuse existing independent profiles without copying')
    run = sub.add_parser('run', help='launch existing cabinets and retain all data')
    recover = sub.add_parser('recover', help='clear an uncertain-run marker after full reboot')
    for command in (init, register, run, recover):
        command.add_argument('--parent', type=Path, required=True)
        command.add_argument('--name', required=True)
    init.add_argument('--emulator', type=Path, required=True)
    init.add_argument('--cabinet', nargs=2, action='append', required=True,
                      metavar=('TEMPLATE', 'GAME'))
    init.add_argument('--confirm-inactive-templates', action='store_true')
    init.add_argument('--seed-file', action='append', metavar='RELATIVE_FILE',
                      help='retail only: copy only PCSX2.ini and these explicit files per cabinet')
    register.add_argument('--emulator', type=Path, required=True)
    register.add_argument('--cabinet', nargs=2, action='append', required=True,
                          metavar=('PROFILE', 'GAME'))
    register.add_argument('--confirm-inactive-profiles', action='store_true')
    run.add_argument('--timeout', type=float, default=30)
    run.add_argument('--hub', action='store_true',
                     help='keep read-only discovery hub alive across explicit cabinet restarts')
    run.add_argument('--fixed-ports', action='store_true',
                     help='reuse configured slots instead of reserving fresh ports')
    recover.add_argument('--confirm-rebooted-and-inactive', action='store_true',
                         help='confirm full Windows restart since failed run and no active emulator using group')
    args = parser.parse_args(argv)
    try:
        if sys.platform != 'win32':
            raise RuntimeError('persistent native launch requires Windows')
        if args.command == 'init':
            path = initialize(args.parent, args.name, args.emulator, args.cabinet,
                              confirmed=args.confirm_inactive_templates, seed_files=args.seed_file)
            print(f'Persistent group created: {path}')
        elif args.command == 'register':
            path = register_existing(args.parent, args.name, args.emulator, args.cabinet,
                                     confirmed=args.confirm_inactive_profiles)
            print(f'Existing cabinet group registered without copying: {path}')
        elif args.command == 'run':
            options = dict(timeout=args.timeout,
                           automatic_ports=False if args.fixed_ports else None)
            if args.hub:
                import threading
                from hub.console import ShutdownController
                shutdown = threading.Event()
                with ShutdownController(shutdown):
                    run_group(args.parent, args.name, observe_hub=True, shutdown=shutdown, **options)
            else:
                run_group(args.parent, args.name, **options)
        else:
            removed = recover_after_reboot(args.parent, args.name,
                                           confirmed_reboot=args.confirm_rebooted_and_inactive)
            print('Run marker cleared; cabinet data retained.' if removed else 'No pending run marker.')
    except Exception as exc:
        print(f'{type(exc).__name__}: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
