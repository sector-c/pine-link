"""Audit a private continuous Cobra trace; record consistency, not gameplay proof."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path


def verify(lines, revision='jp', *, allow_ambiguous_clock=False):
    header = {'jp': b'J1', 'ex': b'U1'}[revision]
    pending = {}
    last = {}
    last_attempt = {}
    repeat_count = Counter()
    last_dest = {}
    verified = Counter()
    ambiguous = Counter()
    expired = Counter()
    publishes = Counter()
    repeats = Counter()
    rebases = Counter()
    terminal = None
    last_t = 0
    def require(ok, detail):
        if not ok:
            raise ValueError(detail)
    for index, line in enumerate(lines, 1):
        try:
            row = json.loads(line)
            kind = row['event']
            t = row['t']
            require(type(t) in (int, float) and last_t <= t < 3600, 'invalid event time')
            require(terminal is None, 'event after terminal record')
            last_t = t
            if kind == 'sample':
                continue
            if kind in ('summary', 'stop'):
                terminal = kind
                for key, counts in (('published', publishes), ('accepted', verified + ambiguous), ('expired', expired)):
                    require(row[key] == [counts[1], counts[2]], f'{key} totals mismatch')
                continue
            i = row['pcb']
            require(type(i) is int and i in (1,2), 'invalid cabinet')
            if kind == 'publish':
                require(i not in pending, 'overlapping publication')
                src = bytes.fromhex(row['source_payload'])
                require(10 <= len(src) <= 2045 and src[:2] == header and src[4] == 3 and src[-3:] == bytes(3), 'invalid source framing')
                require(row['source_bytes'] == len(src) and hashlib.sha256(src).hexdigest() == row['source_hash'], 'source hash/length mismatch')
                for key in ('counter','source_counter'):
                    require(type(row[key]) is int and 0 <= row[key] <= 65535, 'invalid counter')
                require(type(row['expected']) is int and 0 <= row['expected'] <= 255, 'invalid expected sequence')
                require(src[6] == row['seq'] and src[6] in (row['expected'], (row['expected']-1)&255), 'sequence mismatch')
                require(int.from_bytes(src[2:4], 'big') == (row['source_counter']+1)&65535, 'wire counter mismatch')
                require(row['skew'] == ((row['counter']-row['source_counter']+32768)&65535)-32768 and abs(row['skew']) <= 30, 'skew mismatch')
                require(row['mode'] == 3 and row['state'] in ((0x600,0x602) if i == 1 else (0x700,0x702)), 'invalid publication state')
                key = (row['source_counter'], row['source_hash'])
                require(row['counter'] != last_dest.get(i), 'same recipient counter')
                repeated = key == last_attempt.get(i)
                require(type(row['repeated_confirmed_source']) is bool and row['repeated_confirmed_source'] == repeated, 'repeat classification mismatch')
                if repeated:
                    require(last.get(i) == key, 'repeat of unconfirmed source')
                    require(repeat_count[i] < 2, 'repeat limit')
                    repeat_count[i] += 1
                    repeats[i] += 1
                else:
                    repeat_count[i] = 0
                last.pop(i, None)
                last_attempt[i] = key
                last_dest[i] = row['counter']
                pending[i] = (row,src)
                publishes[i] += 1
            elif kind in ('receipt','expired'):
                require(i in pending, 'receipt without publication')
                p,src = pending.pop(i)
                require(type(row['counter']) is int and 0 <= row['counter'] <= 65535, 'invalid receipt counter')
                require(row['source_counter'] == int.from_bytes(src[2:4],'big') and row['advance'] == (row['counter']-p['counter'])&65535, 'receipt counter mismatch')
                if kind == 'expired':
                    require(row['state'] == (0x602 if i == 1 else 0x702) and row['advance'] != 0, 'invalid expiry observation')
                    expired[i] += 1
                    continue
                require(row['mode'] == 3 and row['state'] == (0x600 if i == 1 else 0x700), 'dispatch state mismatch')
                require(row['ack'] == src[5] and row['expected'] == (p['expected'] + int(src[6] == p['expected']))&255, 'native receipt mismatch')
                require(row['cursor'] == len(src)-2, 'dispatch cursor mismatch')
                if row['advance'] != 1:
                    if i == 2 and row['counter'] == (row['source_counter']+1)&65535:
                        rebases[i] += 1
                    else:
                        require(allow_ambiguous_clock, 'unverified counter rebase')
                        ambiguous[i] += 1
                        # Candidate uses dispatch-only completion to permit the next
                        # publication; clock-ambiguous rows never enter verified count.
                        last[i] = (p['source_counter'],p['source_hash'])
                        continue
                verified[i] += 1
                last[i] = (p['source_counter'],p['source_hash'])
            else:
                raise ValueError('unknown event')
        except (KeyError, TypeError, IndexError, ValueError) as exc:
            raise ValueError(f'line {index}: {exc}') from exc
    require(terminal is not None, 'missing terminal record')
    return {'revision':revision, 'elapsed_seconds':last_t, 'terminal':terminal,
            'publications':[publishes[1],publishes[2]], 'verified':[verified[1],verified[2]],
            'expired':[expired[1],expired[2]], 'pending':sorted(pending),
            'clock_ambiguous':[ambiguous[1],ambiguous[2]],
            'confirmed_repeat_publications':[repeats[1],repeats[2]],
            'native_clock_rebases':[rebases[1],rebases[2]],
            'scope':'record consistency only; not source authenticity, memory ownership or gameplay proof'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace',type=Path)
    parser.add_argument('--revision',choices=('jp','ex'),default='jp')
    parser.add_argument('--allow-ambiguous-clock',action='store_true',help='classify rather than reject matching dispatch observations with unverified timing')
    args=parser.parse_args()
    with args.trace.open(encoding='utf-8') as stream:
        print(json.dumps(verify(stream,args.revision,allow_ambiguous_clock=args.allow_ambiguous_clock),indent=2))


if __name__=='__main__':
    main()
