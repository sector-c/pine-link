"""Read-only round-trip and peer evidence benchmark for explicit local PINE.

Run only against idle, independently configured emulators with no other PINE
client connected. No guest memory writes and no endpoint scanning.
"""
import argparse
import json
from pathlib import Path
import sys
import time
import statistics

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pine_sol import Pine
from platforms.windows import WindowsBackend
from platforms.windows_peer import observe_peer


class ObservedWindowsBackend(WindowsBackend):
    full_process_evidence = True

    def peer_process_evidence(self, connection):
        return observe_peer(connection), False  # never owned by the benchmark


def timings(operation, samples, warmup):
    for _ in range(warmup):
        operation()
    durations = []
    start = time.perf_counter()
    for _ in range(samples):
        t = time.perf_counter()
        operation()
        durations.append((time.perf_counter() - t) * 1000)
    elapsed = time.perf_counter() - start
    ordered = sorted(durations)
    return {'median_ms': statistics.median(ordered),
            'p95_ms': ordered[(95 * len(ordered) + 99) // 100 - 1],
            'max_ms': ordered[-1], 'requests_per_second': samples / elapsed}


def measure(port, samples, warmup, *, verify_peer=False, read_address=None, words=128):
    client = Pine(str(port), backend=ObservedWindowsBackend() if verify_peer else None)
    try:
        client.info()
        epoch = client.connection_snapshot()[0]
        evidence = client.connection_process_snapshot() if verify_peer else None
        if verify_peer and (evidence is None or evidence[1] is None or evidence[0] != epoch):
            raise RuntimeError('initial peer identity unavailable')
        def check_peer():
            if client.connection_process_snapshot() != evidence:
                raise RuntimeError('peer identity changed during measurement')
        metadata = timings(client.info, samples, warmup)
        result = {'port': port, 'samples': samples, 'epoch': epoch, **metadata,
                  'metadata_requests_per_second': metadata['requests_per_second']}
        if verify_peer:
            result['observed_pid'] = evidence[1].pid
            result['peer_evidence'] = timings(check_peer, samples, warmup)
        if read_address is not None:
            if verify_peer:
                check_peer()
            bulk = timings(lambda: client.block(read_address, words * 4), samples, warmup)
            bulk['guest_payload_bytes_per_second'] = words * 4 * bulk['requests_per_second']
            bulk['words_per_request'] = words
            result['bulk_read'] = bulk
        snapshot = client.connection_snapshot()
        if snapshot is None or snapshot[0] != epoch:
            raise RuntimeError('connection epoch changed during measurement')
        if verify_peer:
            check_peer()
        return result
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ports', nargs='+', type=int)
    parser.add_argument('--samples', type=int, default=1000)
    parser.add_argument('--warmup', type=int, default=20)
    parser.add_argument('--verify-peer', action='store_true', help='measure native Windows peer evidence cost')
    parser.add_argument('--read-address', type=lambda s: int(s, 0), help='explicit safe guest RAM address')
    parser.add_argument('--words', type=int, default=128, help='words per optional bulk read')
    args = parser.parse_args()
    if (not 1 <= len(args.ports) <= 8 or len(set(args.ports)) != len(args.ports)
            or not all(1 <= p <= 65535 for p in args.ports)
            or not 1 <= args.samples <= 100000 or not 1 <= args.warmup <= 1000
            or not 1 <= args.words <= 128):
        parser.error('distinct local ports and bounded positive sample counts required')
    if args.verify_peer and sys.platform != 'win32':
        parser.error('--verify-peer requires native Windows')
    if args.read_address is not None and (args.read_address % 4 or
            not 0 <= args.read_address <= 0xffffffff - args.words * 4 + 1):
        parser.error('aligned, bounded read range required')
    print(json.dumps({'platform': sys.platform, 'python': sys.version,
                      'results': [measure(p, args.samples, args.warmup,
                                          verify_peer=args.verify_peer,
                                          read_address=args.read_address,
                                          words=args.words) for p in args.ports]}, indent=2))


if __name__ == '__main__':
    main()
