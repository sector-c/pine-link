"""Offline audit of archived two-peer PH06 CONTROL_TX/CONTROL_DEQUEUE logs.

This audits the recorded non-key selector-zero messages only. Dequeue is
not publication or consumption; absent records do not prove packet loss.
"""
import argparse
from collections import defaultdict, deque
import json
from pathlib import Path


def audit(lines):
    pending = defaultdict(deque)
    tx = rx = matched = other = 0
    mismatches = []
    for number, line in enumerate(lines, 1):
        parts = line.split()
        if not parts or parts[0] not in ('CONTROL_TX', 'CONTROL_DEQUEUE'):
            continue
        if len(parts) not in (4, 5):
            raise ValueError(f'malformed trace at line {number}')
        kind, generation, peer, selector = parts[:4]
        generation, peer, selector = int(generation), int(peer), int(selector, 16)
        payload = bytes.fromhex(parts[4]) if len(parts) == 5 else b''
        if generation < 0 or peer not in (0, 1):
            raise ValueError(f'not a two-peer trace at line {number}')
        if kind == 'CONTROL_TX' and selector == 0:
            if len(payload) != 8:
                raise ValueError(f'invalid TX payload at line {number}')
            if payload[0] & 0xf0 == 0x40:
                other += 1
                continue
            tx += 1
            pending[generation, peer].append((number, payload))
        elif kind == 'CONTROL_DEQUEUE' and selector == 0xfffffffc:
            if len(payload) != 12 or payload[:4] != b'\x01\x00\x00\x00':
                raise ValueError(f'invalid two-peer message at line {number}')
            if payload[4] & 0xf0 == 0x40:
                other += 1
                continue
            rx += 1
            queue = pending[generation, 1-peer]
            if queue and queue[0][1] == payload[4:]:
                queue.popleft()
                matched += 1
            else:
                mismatches.append(number)
        else:
            other += 1
    return dict(tx=tx, dequeue=rx, matched=matched, other=other,
                mismatch_lines=mismatches,
                unmatched_tx_lines=sorted(n for q in pending.values() for n, _ in q),
                coverage='non-key selector-zero TX to bus dequeue only',
                trace_present=bool(tx or rx))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    args = parser.parse_args()
    with args.log.open(encoding='utf-8') as handle:
        print(json.dumps(audit(handle), indent=2))
