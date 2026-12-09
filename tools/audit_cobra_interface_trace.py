"""Summarize read-only Cobra RX RPC descriptor observations from one cold boot."""
import argparse
import json
from pathlib import Path


def summarize(rows, revision):
    if revision not in ('EX', 'JP'):
        raise ValueError('unknown revision')
    context = 0xc73900 if revision == 'EX' else 0xc73b00
    out = dict(revision=revision, samples=0, bound=0, active=0,
               negative=0, completed=[], incomplete=[], installation_allowed=False)
    pending = None
    seen = set()
    last = -1
    for r in rows:
        if r['rev'] != revision or r['t'] <= last:
            raise ValueError('mixed revision or unordered samples')
        last = r['t']
        out['samples'] += 1
        c, b = r['contexts']['rx'], r['buffer_heads']['rx']
        if c[4] != 0x80001201:
            if out['bound']:
                raise ValueError('binding regressed')
            continue
        out['bound'] += 1
        if c[12] != 0x840 or r['bind_flags'][0] != 1 or r['state'][:6] != [0,0,0xffffffff,0xffffffff,0xffffffff,1]:
            raise ValueError('unexpected native initialization state')
        d = r.get('descriptor')
        if d is not None:
            if len(d) != 16 or not c[0] or (d[5],d[6],d[7]) != (c[0],c[1],context):
                raise ValueError('descriptor ownership mismatch')
            if (d[0],d[2],d[4]&1,d[8],d[9],d[10],d[11],d[12],d[13]) != (64,0x8000001a,1,0x21,0,context+64,64,1,c[9]):
                raise ValueError('unexpected RPC operation or envelope')
            if pending != c[1]:
                if pending is not None:
                    out['incomplete'].append(pending)
                if c[1] in seen:
                    raise ValueError('reused request ID')
                pending = c[1]
                seen.add(pending)
            out['active'] += 1
        elif not c[0] and b[0] == 0xfffffde0:
            out['negative'] += 1
            if pending == c[1]:
                out['completed'].append(pending)
                pending = None
    if pending is not None:
        out['incomplete'].append(pending)
    return out


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('revision', choices=('EX','JP'))
    p.add_argument('trace', type=Path)
    a = p.parse_args()
    with a.trace.open() as f:
        print(json.dumps(summarize((json.loads(line) for line in f), a.revision), indent=2))
