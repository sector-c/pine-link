#!/usr/bin/env python3
"""Read-only SS2 preflight. Stop other PINE clients before invoking."""
import argparse
import hashlib
import json
import math
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ''):
    sys.path.insert(0, str(ROOT))
from engines.ee_ss2_ring_relay import SS2RingRelay, valid_group, message_key
from pine_sol import Pine
from protocol_registry import load


def inspect_pair(a, b, profile, samples=10, interval=.1, sleep=time.sleep):
    """Bounded observations only; a passing result does not prove gameplay sync."""
    if type(samples) is not int or not 2 <= samples <= 100:
        raise ValueError('samples must be 2..100')
    if not math.isfinite(interval) or not .01 <= interval <= 1:
        raise ValueError('interval must be 0.01..1 second')
    engine = SS2RingRelay(profile)
    engine.distinct(a, b)
    peers = (a, b)
    rows = [dict(endpoint=p.endpoint, valid=0, unstable=0, invalid=0,
                 distinct_counters=0, distinct_messages=0, nonempty_queue=0, final_state=None) for p in peers]
    counters = [set(), set()]
    messages = [set(), set()]
    for i in range(samples):
        for p, row, seen, digests in zip(peers, rows, counters, messages):
            engine.guard(p)
            state = engine.state(p)
            row['nonempty_queue'] += int(state[1] != 0)
            tx = profile.memory['transmit_buffer']
            first, second = p.block(tx, 984), p.block(tx, 984)
            if first != second:
                row['unstable'] += 1
            elif not valid_group(first):
                row['invalid'] += 1
            else:
                row['valid'] += 1
                seen.add(struct.unpack_from('<I', first)[0])
                # Exclude unused padding; native counter can remain zero at menus.
                digests.add(hashlib.sha256(message_key(first)).digest())
            engine.guard(p)
        if i + 1 < samples:
            sleep(interval)
    for p, row, seen, digests in zip(peers, rows, counters, messages):
        engine.guard(p)
        row['final_state'] = engine.state(p)
        row['distinct_counters'] = len(seen)
        row['distinct_messages'] = len(digests)
    ready = all(r['valid'] >= 2 and r['distinct_messages'] >= 2 and r['final_state'][1] == 0 for r in rows)
    return dict(ready=ready, protocol=profile.id, identity=profile.identity, samples=samples,
                endpoints=rows, limitation='Read-only packet activity, not link ID, peer receipt or gameplay qualification.')


def main(argv=None, client_factory=Pine):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('a')
    parser.add_argument('b')
    parser.add_argument('--samples', type=int, default=10)
    parser.add_argument('--interval', type=float, default=.1)
    args = parser.parse_args(argv)
    peers = []
    try:
        profile = load(ROOT / 'protocols' / 'ss2.u.protocol')
        for endpoint in (args.a, args.b):
            peers.append(client_factory(endpoint))
        result = inspect_pair(*peers, profile, args.samples, args.interval)
        print(json.dumps(result, indent=2))
        return 0 if result['ready'] else 1
    except (OSError, EOFError, RuntimeError, ValueError, struct.error) as exc:
        print(json.dumps(dict(ready=False, error=str(exc))))
        return 1
    finally:
        for p in peers:
            p.close()


if __name__ == '__main__':
    raise SystemExit(main())
