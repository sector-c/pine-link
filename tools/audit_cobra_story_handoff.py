"""Offline read-only auditor for original Cobra EX/JP Story 1 phase evidence.

Summaries never include original packet payload bytes, hashes or private paths.
A packet's 'pcb' in existing traces is the DESTINATION; the original source
is the opposite cabinet. Retain raw original-game traces privately.
"""
import argparse
import json
from pathlib import Path


def audit(lines):
    seen={1: set(),2:set()}
    phase89_first={1:None,2:None}
    state_counts={1:{},2:{}}
    mismatches=[]
    mismatch_start=None
    mismatch_end=None
    stop=None
    summary=None
    last_sample_t=None
    phase_events=0
    for line in lines:
        item=json.loads(line)
        kind=item.get('event')
        t=item.get('t')
        if kind=='publish' and isinstance(item.get('source_payload'),str):
            dest=item.get('pcb')
            if dest not in (1,2): continue
            # This is *only* a classification of ORIGINAL recorded native TX.
            payload=bytes.fromhex(item['source_payload'])
            if len(payload)>11 and payload[7]==0x4c:
                src=3-dest
                phase=payload[11]
                seen[src].add(phase)
                if phase==89 and phase89_first[src] is None:
                    phase89_first[src]=round(t,3)
        elif kind=='native_phase':
            rec=item.get('records',[])
            if len(rec)!=2 or any('local' not in r or 'peer' not in r for r in rec): continue
            phase_events+=1
            x,y=rec
            for active, waiting in ((x,y),(y,x)):
                if (active['local']['phase']==-1 and active['peer']['phase']==89 and
                    waiting['local']['phase']==89 and waiting['peer']['phase']==86):
                    mismatches.append((round(t,3),active['pcb'],waiting['pcb']))
        elif kind=='sample':
            last_sample_t=t
            for i,s in enumerate(item.get('states_now',[]),1):
                state_counts[i][str(hex(s & ~3))]=state_counts[i].get(str(hex(s&~3)),0)+1
        elif kind=='stop': stop=item.get('error','unknown')
        elif kind=='summary': summary=item
    return {'phase89_transmitted_by_source':{str(k):v for k,v in phase89_first.items()},
            'original_control_phases_by_source':{str(k):sorted(v) for k,v in seen.items()},
            'observed_stuck_handoff_samples':len(mismatches),
            'stuck_handoff_first':mismatches[0] if mismatches else None,
            'stuck_handoff_last':mismatches[-1] if mismatches else None,
            'native_phase_samples':phase_events,
            'transport_states_by_destination':{str(k):v for k,v in state_counts.items()},
            'last_sample_s':round(last_sample_t,3) if last_sample_t is not None else None,
            'relay_stop_error':stop,
            'bounded_summary_present':summary is not None}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('trace',type=Path)
    a=p.parse_args(argv)
    with a.trace.open() as f: print(json.dumps(audit(f),indent=2))


if __name__=='__main__':main()
