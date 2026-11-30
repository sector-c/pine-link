"""WIN-01 read-only qualification probe. Run with --repo pointing to PiNE.LINK."""
import argparse
import concurrent.futures
import json
import platform
import statistics
import sys
import time
from pathlib import Path


def sample(client, count, expected, interval):
    latencies = []
    identity = None
    statuses = set()
    epoch = None
    try:
        for index in range(count):
            t = time.perf_counter()
            observed, status = client.info()
            latencies.append((time.perf_counter() - t) * 1000)
            snap = client.connection_snapshot()
            if snap is None:
                raise RuntimeError('no live connection snapshot')
            if index == 0:
                identity, epoch = observed, snap[0]
                if not all(identity):
                    raise RuntimeError('empty guest metadata; boot the game first')
                if expected and tuple(expected) != tuple(identity):
                    raise RuntimeError(f'identity mismatch: {identity!r}')
                client.pin_connection(epoch)
            if observed != identity or snap[0] != epoch:
                raise RuntimeError('identity or transport epoch changed')
            statuses.add(status)
            if index + 1 < count:
                time.sleep(interval)
        return {'pass': True, 'identity': identity, 'statuses': sorted(statuses),
                'epoch': epoch, 'samples': len(latencies),
                'median_ms': round(statistics.median(latencies), 3),
                'max_ms': round(max(latencies), 3)}
    except Exception as exc:
        return {'pass': False, 'identity': identity, 'samples': len(latencies),
                'error': f'{type(exc).__name__}: {exc}'}
    finally:
        client.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo', type=Path, required=True)
    p.add_argument('--ports', type=int, nargs='+', default=[28011, 28012])
    p.add_argument('--samples', type=int, default=300)
    p.add_argument('--interval', type=float, default=.1)
    p.add_argument('--expect', nargs=3, action='append', metavar=('FIELD1', 'FIELD2', 'FIELD3'),
                   help='Optional expected PINE metadata tuple in actual wire order, once per port')
    a = p.parse_args()
    if not 2 <= len(a.ports) <= 8 or len(set(a.ports)) != len(a.ports) or not all(1 <= n <= 65535 for n in a.ports):
        p.error('provide 2..8 distinct valid ports')
    if not 2 <= a.samples <= 100000 or not 0 <= a.interval <= 10:
        p.error('invalid sample count or interval')
    if a.expect and len(a.expect) != len(a.ports):
        p.error('provide one --expect tuple per port')
    repo = a.repo.resolve()
    if not (repo / 'pine_sol.py').is_file():
        p.error('--repo must contain pine_sol.py')
    sys.path.insert(0, str(repo))
    from pine_sol import Pine
    expected = [tuple(s.lower() for s in row) for row in a.expect] if a.expect else [None] * len(a.ports)
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(a.ports)) as pool:
        jobs = [pool.submit(sample, Pine(port), a.samples, exp, a.interval) for port, exp in zip(a.ports, expected)]
        results = {str(port): job.result() for port, job in zip(a.ports, jobs)}
    ok = all(x['pass'] for x in results.values())
    print(json.dumps({'schema': 1, 'host': platform.system(), 'host_release': platform.release(),
                      'python': platform.python_version(), 'transport_pass': ok,
                      'native_windows': platform.system() == 'Windows',
                      'ownership_verified': False, 'results': results}, indent=2))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
