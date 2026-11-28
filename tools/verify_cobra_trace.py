"""Audit a recorded Cobra FrameRelay JSONL trace without connecting to a VM.

Checks internal consistency, not authenticity, game-frame synchronization or
cooperative gameplay. The trace must contain both original source payloads.
"""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


def verify(lines, revision):
    header = {'jp': b'J1', 'ex': b'U1'}[revision]
    counts = Counter()
    state_pairs = Counter()
    payload_min = [2046, 2046]
    payload_max = [0, 0]
    first = last = None
    for index, line in enumerate(lines, 1):
        def check(condition, message):
            if not condition:
                raise ValueError(f'line {index}: {message}')
        try:
            row = json.loads(line)
            before, after = row['before'], row['after']
            sources = [bytes.fromhex(x) for x in row['source_payloads']]
            receipts = row['receipts']
            check(all(len(x) == 2 for x in (before, after, sources, receipts)), 'expected pair')
            starts = tuple(x['frame_counter'] for x in before)
            ends = tuple(x['frame_counter'] for x in after)
            check(all(type(n) is int and 0 <= n <= 65535 for n in starts + ends), 'invalid packet counter')
            if last is not None:
                check(starts == last, 'packet counter discontinuity')
            else:
                first = starts
            for i, (a, b, own, receipt) in enumerate(zip(before, after, sources, receipts)):
                peer = sources[1-i]
                check(7 <= len(own) <= 2045 and own[:2] == header and own[4] == a['mode'], 'source format')
                check(len(own) == a['source_bytes'] and hashlib.sha256(own).hexdigest() == a['source_sha256'], 'source hash/length')
                check((ends[i] - starts[i]) & 65535 == 1, 'counter not +1')
                check(a['rx_header'][:4] == b['rx_header'][:4] == '0000', 'unconsumed header')
                check(7 <= len(peer) <= 2045 and peer[:2] == header, 'peer format')
                check(a['mode'] in (2, 3) and b['mode'] in (2, 3), 'unsupported mode')
                check((a['flags'] & ~0x60) == (b['flags'] & ~0x60) == (1 if i == 0 else 9), 'role/flags changed or missing')
                for field in ('ack', 'expected'):
                    check(all(type(x[field]) is int and 0 <= x[field] <= 255 for x in (a, b)), f'invalid {field}')
                relation = ('expected' if peer[6] == a['expected'] else
                            'previous' if peer[6] == ((a['expected'] - 1) & 255) else 'other')
                check(b['ack'] == peer[5] and b['expected'] == ((a['expected'] + int(relation == 'expected')) & 255), 'native receipt mismatch')
                check(receipt == {'peer_ack': peer[5], 'peer_sequence': peer[6], 'sequence_relation': relation}, 'recorded receipt mismatch')
                counts[relation] += 1
                payload_min[i] = min(payload_min[i], len(own))
                payload_max[i] = max(payload_max[i], len(own))
            state_pairs['/'.join(f'{x["state"]:#x}' for x in after)] += 1
            last = ends
        except (KeyError, TypeError, IndexError, ValueError) as exc:
            raise ValueError(f'invalid trace row {index}: {exc}') from exc
    if first is None:
        raise ValueError('empty trace')
    return {'revision': revision, 'pairs': sum(counts.values()) // 2,
            'receipts': dict(counts), 'first_counters': first, 'last_counters': last,
            'states': dict(state_pairs), 'payload_min': payload_min,
            'payload_max': payload_max,
            'scope': 'record consistency only; not gameplay or timing qualification'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('--revision', required=True, choices=('ex', 'jp'))
    args = parser.parse_args()
    with args.trace.open(encoding='utf-8') as stream:
        print(json.dumps(verify(stream, args.revision), indent=2))


if __name__ == '__main__':
    main()
