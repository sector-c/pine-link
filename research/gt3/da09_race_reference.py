"""Validate an optional original DA09 JSONL trace against its reference.

Source-only. No game binaries, runtime memory writes or replacement IRX.
"""
import hashlib
import json
from pathlib import Path

BASELINE = Path(__file__).with_name('da09_race_baseline.json')


def evaluate_trace_bytes(raw):
    if not isinstance(raw, bytes):
        raise TypeError('expected original DA09 JSONL bytes')
    samples = []
    for n, line in enumerate(raw.splitlines(), 1):
        try:
            row = json.loads(line)
        except ValueError as exc:
            raise ValueError(f'invalid DA09 JSONL at line {n}') from exc
        if row.get('kind') == 'sample':
            if len(row.get('requests', [])) != 2 or len(row.get('iop', [])) != 2:
                raise ValueError(f'invalid two-console sample at line {n}')
            samples.append(row)
    if not samples:
        raise ValueError('DA09 trace has no samples')
    first_pfis = next((r['t'] for r in samples if all(
        r['requests'][i].get('pfis', 0) > 0 for i in range(2))), None)
    last = samples[-1]
    return {
        'evidence_sha256': hashlib.sha256(raw).hexdigest(),
        'samples': len(samples),
        'first_both_pfis_seconds': first_pfis,
        'last_sample_seconds': last['t'],
        'pfim_requests': [last['requests'][i].get('pfim', 0) for i in range(2)],
        'pfis_requests': [last['requests'][i].get('pfis', 0) for i in range(2)],
        'pfis_failures': [last['iop'][i]['pfis_failures'] for i in range(2)],
        'pfwe_overflows': [last['iop'][i]['pfwe_overflow'] for i in range(2)],
        'last_transport_states': last['connected'],
    }


def verify_trace(raw, baseline=None):
    expected = json.loads(BASELINE.read_text()) if baseline is None else baseline
    actual = evaluate_trace_bytes(raw)
    for key, observed in actual.items():
        if key not in expected or expected[key] != observed:
            raise ValueError(f'DA09 race trace mismatch at {key}')
    return actual


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('trace', type=Path)
    args = p.parse_args()
    print(json.dumps(verify_trace(args.trace.read_bytes()), indent=2))
