#!/usr/bin/env python3
"""Offline analysis of passive-timing.json; reads no emulator and changes no policy."""
import argparse
from bisect import bisect_left, bisect_right
from collections import defaultdict
import json
from pathlib import Path
from statistics import median


def distribution(values):
    values = sorted(values)
    if not values:
        return None
    def percentile(p):
        # Linear interpolation; report retained samples only.
        idx = (len(values)-1)*p
        lo = int(idx)
        return values[lo] + (values[min(lo+1,len(values)-1)]-values[lo])*(idx-lo)
    return {k: round(v/1e6, 4) for k,v in (
        ('median_ms',median(values)),('p95_ms',percentile(.95)),
        ('p99_ms',percentile(.99)),('max_ms',values[-1]),('mean_ms',sum(values)/len(values)))} | {'n':len(values)}


def analyze(report):
    if report.get('schema') != 2:
        raise ValueError('Task 6A schema 2 required')
    series = defaultdict(list)
    publications = defaultdict(list)
    passes = []
    for thread in report['threads']:
        events = thread['events']
        # Use event start, not append/finish order, for nested spans.
        spans = sorted((e['start_ns'],i,e) for i,e in enumerate(events) if 'start_ns' in e)
        starts = [r[0] for r in spans]
        for e in events:
            event, subsystem = e['event'],e['subsystem']
            key = f'{subsystem}/{e.get("endpoint", "pair")}/{event}'
            if event == 'pine_lock':
                key += '/' + e['operation']
                series[key+'/wait'].append(e['wait_ns'])
                series[key+'/hold'].append(e['hold_ns'])
            elif event == 'sleep':
                series[key+'/actual'].append(e['actual_ns'])
                series[key+'/overshoot'].append(e['actual_ns']-e['requested_ns'])
            elif event == 'publication':
                key += '/preceding' if e['sequence']==((e['expected']-1)&255) else '/exact' if e['sequence']==e['expected'] else '/other'
                series[key+'/source_age'].append(e['source_age_at_write_ns'])
                series[key+'/write_wrapper'].append(e['write_end_ns']-e['write_start_ns'])
                series[key+'/source_recheck_to_write'].append(e['write_start_ns']-e['source_recheck_end_ns'])
                publications[key].append(e)
            elif 'duration_ns' in e:
                if 'operation' in e: key += '/' + e['operation']
                series[key].append(e['duration_ns'])
            if event not in ('relay_pass','peer_operation'):
                continue
            start,end=e['start_ns'],e['start_ns']+e['duration_ns']
            # A ring may begin midway through an operation. Do not present a
            # retained partial span as a complete timing decomposition.
            if thread['overwritten'] and events and start < events[0]['t_ns']:
                continue
            inside=[r[2] for r in spans[bisect_left(starts,start):bisect_right(starts,end)]
                    if r[2].get('end_ns', r[2].get('released_ns',
                        r[0]+r[2].get('duration_ns',r[2].get('actual_ns',0))))<=end]
            full_checks=sum(x['duration_ns'] for x in inside if x['event']=='peer_check')
            fast_checks=sum(x['duration_ns'] for x in inside if x['event']=='peer_fast_check')
            checks=full_checks+fast_checks
            waits=sum(x['wait_ns'] for x in inside if x['event']=='pine_lock' and x['operation']=='call')
            exchanges=sum(x['duration_ns'] for x in inside if x['event']=='pine_exchange')
            sleep=sum(x['actual_ns'] for x in inside if x['event']=='sleep')
            # The check spans already include their lock waits. Call lock waits
            # are kept distinct; do not add snapshot waits to check duration.
            split={'checks':checks,'full_checks':full_checks,'fast_checks':fast_checks,'call_lock_wait':waits,'exchange':exchanges,'sleep':sleep,
                   'unattributed':max(0,e['duration_ns']-checks-waits-exchanges-sleep)}
            for name,value in split.items(): series[key+'/split/'+name].append(value)
            if event=='relay_pass': passes.append((e['duration_ns'],split))
    pubs = {k:{'count':len(v),'failed_or_uncertain':sum(not e['success'] for e in v)} for k,v in publications.items()}
    result = {'schema':2,'python':report['python'],'platform':report['platform'],
            'timer_resolution_start':report['timer_resolution_start'],
            'timer_resolution_end':report['timer_resolution_end'],
            'retained_threads':[{'name':t['name'],'retained':len(t['events']), 'overwritten':t['overwritten']} for t in report['threads']],
            'dropped_thread_events':report['dropped_thread_events'],
            'publications':pubs,'latencies':{k:distribution(v) for k,v in sorted(series.items())},
            'complete_retained_passes':len(passes),
            'limitations':['Retained tail only when buffers wrap; not whole-session statistics.',
                'Nested verification lock waits are included in peer checks. Compare separate lock series, do not add them twice.',
                'Source age is host elapsed time, not a measured guest-frame count. A completed PINE exchange is not a native receipt.',
                'These timings are observations; they do not alone establish causation.']}
    if 'startup' in report:
        startup = report['startup']
        # Analyze the immutable startup prefix separately: the rolling tail
        # can overlap it, and merging the two would double-count samples.
        prefix = {k: v for k, v in report.items() if k != 'startup'}
        prefix['threads'] = startup['threads']
        result['startup'] = analyze(prefix)
        result['startup'].update(native_mode3_observed=startup['native_mode3_observed'],
                                 end_ns=startup['end_ns'],
                                 truncated={t['name']:t['truncated'] for t in startup['threads']})
        result['startup']['limitations'].append(
            'Startup prefix stops at the first observed dual mode 3 / good 32 or at relay exit. A truncated prefix omits later startup events.')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('evidence', type=Path)
    args=p.parse_args()
    path=args.evidence/'passive-timing.json' if args.evidence.is_dir() else args.evidence
    print(json.dumps(analyze(json.loads(path.read_text(encoding='utf-8'))),indent=2))


if __name__=='__main__': main()
