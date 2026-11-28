"""Read-only metadata round-trip benchmark for explicitly configured local PINE.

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
from pine_go import Pine


def measure(port, samples, warmup):
    client = Pine(str(port))
    durations = []
    try:
        for _ in range(warmup):
            client.info()
        epoch = client.connection_snapshot()[0]
        start = time.perf_counter()
        for _ in range(samples):
            t = time.perf_counter()
            client.info()
            durations.append((time.perf_counter() - t) * 1000)
        elapsed = time.perf_counter() - start
        snapshot = client.connection_snapshot()
        if snapshot is None or snapshot[0] != epoch:
            raise RuntimeError('connection epoch changed during measurement')
    finally:
        client.close()
    ordered = sorted(durations)
    return {'port': port, 'samples': samples, 'epoch': epoch,
            'median_ms': statistics.median(ordered),
            'p95_ms': ordered[(95 * len(ordered) + 99) // 100 - 1],
            'max_ms': ordered[-1], 'metadata_requests_per_second': samples / elapsed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ports', nargs='+', type=int)
    parser.add_argument('--samples', type=int, default=1000)
    parser.add_argument('--warmup', type=int, default=20)
    args = parser.parse_args()
    if (not 1 <= len(args.ports) <= 8 or len(set(args.ports)) != len(args.ports)
            or not all(1 <= p <= 65535 for p in args.ports)
            or not 1 <= args.samples <= 100000 or not 1 <= args.warmup <= 1000):
        parser.error('distinct local ports and bounded positive sample counts required')
    print(json.dumps({'platform': sys.platform, 'python': sys.version,
                      'results': [measure(p, args.samples, args.warmup) for p in args.ports]},
                     indent=2))


if __name__ == '__main__':
    main()
