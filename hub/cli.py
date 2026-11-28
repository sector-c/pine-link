"""Opt-in PH-01 discovery hub. No automatic guest installation or relay."""
import argparse
import math
import signal
import threading
import time

from .manager import HubManager


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('endpoints', nargs='*', help='up to eight local PINE ports or Unix sockets')
    parser.add_argument('--scan-interval', type=float, default=.5)
    parser.add_argument('--seconds', type=float, help='optional bounded run')
    args = parser.parse_args(argv)
    if args.seconds is not None and (not math.isfinite(args.seconds) or args.seconds <= 0):
        parser.error('positive finite runtime required')
    try:
        hub = HubManager(args.endpoints or ('28011', '28012'), interval=args.scan_interval)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    shutdown = threading.Event()
    previous = {}
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            previous[sig] = signal.signal(sig, lambda *_: shutdown.set())
        print('PiNE.LINK persistent hub (PH-01; discovery only)', flush=True)
        for node in hub.snapshot():
            print('ENDPOINT', node.endpoint, node.state, flush=True)
        def report(events):
            for event in events:
                print(event.kind.upper(), event.endpoint, event.session or '', event.detail, flush=True)
        deadline = time.monotonic() + args.seconds if args.seconds is not None else float('inf')
        return hub.run(shutdown, deadline, report)
    finally:
        hub.close()
        for sig, handler in previous.items():
            signal.signal(sig, handler)


if __name__ == '__main__':
    raise SystemExit(main())
