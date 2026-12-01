"""Persistent discovery hub; no automatic guest installation."""
import argparse
import configparser
import math
import os
from pathlib import Path
import sys
import threading
import time

from protocol_registry import scan
from .config import DEFAULT_CONFIG, read_settings
from .manager import HubManager
from .console import ShutdownController, WindowsKeys


from platforms import get_backend

_windows_keys = WindowsKeys()

def reset_key():
    if sys.platform == 'win32':
        return 'r' in _windows_keys.poll()
    return get_backend().reset_key()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('endpoints', nargs='*', help='legacy explicit endpoints (up to eight)')
    slots = parser.add_mutually_exclusive_group()
    slots.add_argument('--slot', type=int, metavar='A1', help='base port for eight consecutive slots (default 7651)')
    slots.add_argument('--slots', nargs='+', metavar='PORT', help='explicit ordered ports or Unix sockets (up to eight)')
    parser.add_argument('--config', type=Path)
    parser.add_argument('--protocol-dir', type=Path)
    parser.add_argument('--scan-interval', type=float)
    parser.add_argument('--retry-initial', type=float)
    parser.add_argument('--retry-max', type=float)
    parser.add_argument('--protocol-grace', type=float, help='seconds to retain an empty protocol lock')
    cobra = parser.add_mutually_exclusive_group()
    cobra.add_argument('--cobra-auto', dest='cobra_auto', action='store_true', default=None)
    cobra.add_argument('--cobra-observe-only', dest='cobra_auto', action='store_false')
    cobra.add_argument('--cobra-windows-qualification', action='store_true',
                       help='explicit experimental Windows EX direct hub session')
    parser.add_argument('--gt3-direct-observe', action='store_true',
                        help='read-only automatic GT3 observation on local Linux Unix sockets')
    parser.add_argument('--confirm-disposable', action='store_true',
                        help='independent EX test cabinets; required for Windows qualification')
    parser.add_argument('--seconds', type=float, help='optional bounded run')
    parser.add_argument('--check-config', action='store_true', help='show resolved hub configuration without IPC')
    args = parser.parse_args(argv)
    if args.seconds is not None and (not math.isfinite(args.seconds) or args.seconds <= 0):
        parser.error('positive finite runtime required')
    if args.gt3_direct_observe and not sys.platform.startswith('linux'):
        parser.error('GT3 direct observation currently requires Linux')
    if args.cobra_windows_qualification:
        if sys.platform != 'win32':
            parser.error('Cobra Windows qualification requires native Windows')
        if not args.confirm_disposable or args.seconds is None or not 1 <= args.seconds <= 1800:
            parser.error('Windows qualification requires --confirm-disposable and --seconds 1..1800')
    elif args.confirm_disposable:
        parser.error('--confirm-disposable is only for Windows Cobra qualification')
    if args.endpoints and (args.slot is not None or args.slots is not None):
        parser.error('positional endpoints cannot be combined with --slot or --slots')
    windows_store = None
    try:
        settings = read_settings(args.config or DEFAULT_CONFIG,
                                 endpoints=args.slots if args.slots is not None else args.endpoints,
                                 base_slot=args.slot,
                                 interval=args.scan_interval, retry_initial=args.retry_initial,
                                 retry_max=args.retry_max, protocol_dir=args.protocol_dir,
                                 required=args.config is not None, protocol_grace=args.protocol_grace,
                                 cobra_auto=args.cobra_auto)
        if args.check_config:
            print(settings)
            return 0
        if args.cobra_windows_qualification:
            from cobra_windows_session import WindowsStore
            windows_store = WindowsStore(Path(os.environ['LOCALAPPDATA']))
        hub = HubManager(settings.endpoints, interval=settings.interval,
                         retry_initial=settings.retry_initial, retry_max=settings.retry_max,
                         registry_provider=lambda: scan(settings.protocol_dir),
                         slot_ids=settings.slot_ids, protocol_grace=settings.protocol_grace,
                         windows_cobra_qualification=args.cobra_windows_qualification)
    except (ValueError, OSError, KeyError, configparser.Error) as exc:
        parser.error(str(exc))
    from .legacy_auto import RetailPairAdmission
    retail_admission = RetailPairAdmission(hub, lambda: scan(settings.protocol_dir),
                                           deadline=(time.monotonic() + args.seconds
                                                     if args.seconds is not None else float('inf')))
    admission = None
    if settings.cobra_auto or windows_store is not None:
        from .cobra_direct import DirectCobraAdmission
        admission = DirectCobraAdmission(hub, windows_store=windows_store)
    gt3_observer = None
    if args.gt3_direct_observe:
        from .gt3_direct import DirectGt3Observer
        gt3_observer = DirectGt3Observer(hub)
    shutdown = threading.Event()
    try:
        with ShutdownController(shutdown):
            try:
                description = ('experimental Cobra auto enabled' if admission else 'retail auto / arcade discovery')
                if gt3_observer is not None:
                    description += ', GT3 read-only observation'
                print('PiNE.LINK automatic hub (' + description + ')', flush=True)
                for node in hub.snapshot():
                    print('ENDPOINT', node.slot, node.endpoint, node.lifecycle, flush=True)
                if sys.stdin.isatty():
                    print('Reset protocol: press R' + get_backend().reset_hint(), flush=True)
                def report(events):
                    for event in events:
                        print(event.kind.upper(), event.endpoint, event.session or '', event.detail, flush=True)
                    if not hub.closed and reset_key():
                        hub.request_protocol_reset()
                    elif not hub.closed and not shutdown.is_set() and time.monotonic() < deadline:
                        retail_admission.advance()
                        if admission:
                            admission.advance()
                        if gt3_observer is not None:
                            for row in gt3_observer.advance():
                                print('GT3 DIRECT', row.slot, row.endpoint, row.state,
                                      row.detail, '(observation only; no writes)', flush=True)
                deadline = time.monotonic() + args.seconds if args.seconds is not None else float('inf')
                return hub.run(shutdown, deadline, report)
            finally:
                hub.close()
    finally:
        # Also cover handler installation failure.
        hub.close()


if __name__ == '__main__':
    raise SystemExit(main())
