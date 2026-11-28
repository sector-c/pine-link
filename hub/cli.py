"""Opt-in PH-04A discovery hub. No automatic guest installation or relay."""
import argparse
import configparser
import math
from pathlib import Path
import signal
import os
import sys
import threading
import time

from protocol_registry import scan
from .config import DEFAULT_CONFIG, read_settings
from .manager import HubManager


def reset_key():
    """Nonblocking reset command on an interactive console; no input thread."""
    if not sys.stdin.isatty():
        return False
    if os.name == 'nt':
        import msvcrt
        return msvcrt.kbhit() and msvcrt.getwch().lower() == 'r'
    import select
    return bool(select.select([sys.stdin], [], [], 0)[0]) and sys.stdin.readline().strip().lower() in ('r', 'reset')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('endpoints', nargs='*', help='up to eight local ports, Unix sockets or unix-dir:PATH slots')
    parser.add_argument('--config', type=Path)
    parser.add_argument('--protocol-dir', type=Path)
    parser.add_argument('--scan-interval', type=float)
    parser.add_argument('--retry-initial', type=float)
    parser.add_argument('--retry-max', type=float)
    parser.add_argument('--protocol-grace', type=float, help='seconds to retain an empty protocol lock')
    parser.add_argument('--seconds', type=float, help='optional bounded run')
    parser.add_argument('--check-config', action='store_true', help='show resolved hub configuration without IPC')
    args = parser.parse_args(argv)
    if args.seconds is not None and (not math.isfinite(args.seconds) or args.seconds <= 0):
        parser.error('positive finite runtime required')
    try:
        settings = read_settings(args.config or DEFAULT_CONFIG, endpoints=args.endpoints,
                                 interval=args.scan_interval, retry_initial=args.retry_initial,
                                 retry_max=args.retry_max, protocol_dir=args.protocol_dir,
                                 required=args.config is not None, protocol_grace=args.protocol_grace)
        if args.check_config:
            print(settings)
            return 0
        hub = HubManager(settings.endpoints, interval=settings.interval,
                         retry_initial=settings.retry_initial, retry_max=settings.retry_max,
                         registry_provider=lambda: scan(settings.protocol_dir),
                         slot_ids=settings.slot_ids, protocol_grace=settings.protocol_grace)
    except (ValueError, OSError, configparser.Error) as exc:
        parser.error(str(exc))
    shutdown = threading.Event()
    previous = {}
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            previous[sig] = signal.signal(sig, lambda *_: shutdown.set())
        print('PiNE.LINK persistent hub (PH-04A; discovery only)', flush=True)
        for node in hub.snapshot():
            print('ENDPOINT', node.slot, node.endpoint, node.lifecycle, flush=True)
        if sys.stdin.isatty():
            print('Reset protocol: press R' + ('' if os.name == 'nt' else ' then Enter'), flush=True)
        def report(events):
            for event in events:
                print(event.kind.upper(), event.endpoint, event.session or '', event.detail, flush=True)
            if not hub.closed and reset_key():
                hub.request_protocol_reset()
        deadline = time.monotonic() + args.seconds if args.seconds is not None else float('inf')
        return hub.run(shutdown, deadline, report)
    finally:
        hub.close()
        for sig, handler in previous.items():
            signal.signal(sig, handler)


if __name__ == '__main__':
    raise SystemExit(main())
