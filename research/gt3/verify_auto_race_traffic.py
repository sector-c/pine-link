"""Audit completed GT3 two-console automatic-install race trace.

Requires final per-peer mailbox counters. Global RPC totals alone are not
proof of PFIS race frames or synchronized multiplayer.
"""
import argparse
import json
from pathlib import Path

def verify(events):
    failures=[]
    def present(name):
        return [e for e in events if e.get('event')==name]
    for name, count in (('boot',2),('core_ready',2),('staged',2),('host_attached',1),
                        ('retry_link_selected',1),('complete',1),('disposed',1)):
        if len(present(name)) != count:
            failures.append(f'expected {count} {name}, found {len(present(name))}')
    if present('host_fault') or present('fatal') or present('host_close_error'):
        failures.append('host fault/fatal/close error reported')
    completed=present('complete')
    final=completed[-1] if completed else {}
    traffic=final.get('traffic') or {}
    peers=traffic.get('peers') or []
    if len(peers)!=2:failures.append('missing two peer traffic snapshots')
    states=final.get('states') or []
    if len(states)!=2 or any(s != [2] and s != 2 for s in states):
        failures.append('guest installer did not finish on both peers')
    if final.get('faults'):
        failures.append('recorded final host faults')
    if final.get('requests') != final.get('completions') or not final.get('requests'):
        failures.append('native RPC request/completion mismatch')
    per_peer=[]
    for i,peer in enumerate(peers):
        pfis=int(peer.get('pfis_requests',0))
        published=int(peer.get('pfis_completions_published',0))
        frames=int(peer.get('pfis_frames_submitted',0))
        error_replies=sum(int(peer.get(k,0)) for k in
                          ('pfis_failure_replies','pfis_future_replies','pfis_cancelled_replies'))
        if not pfis:failures.append(f'peer {i} has no original PFIS requests')
        if pfis!=published:failures.append(f'peer {i} PFIS completion mismatch')
        if not frames:failures.append(f'peer {i} has no submitted PFIS frames')
        if error_replies:failures.append(f'peer {i} has {error_replies} PFIS error replies')
        per_peer.append({'peer':i,'pfim_requests':peer.get('pfim_requests',0),
                         'pfis_requests':pfis,'pfis_completions_published':published,
                         'pfis_frames_submitted':frames,'pfis_error_replies':error_replies})
    return {'passed_protocol_traffic_gate':not failures,'errors':failures,
            'total_requests':final.get('requests'),
            'total_completions':final.get('completions'),
            'published_callbacks':final.get('callbacks'),'per_peer':per_peer,
            'race_gui_verified_separately':False,'race_finish_verified':False,
            'note':'Race HUD, remote-car synchronization and finish require separate visual evidence.'}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace',type=Path)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    events=[json.loads(line) for line in args.trace.read_text().splitlines() if line.strip()]
    report=verify(events)
    result=json.dumps(report,indent=2)+'\n'
    print(result,end='')
    if args.output:args.output.write_text(result)
    return 0 if report['passed_protocol_traffic_gate'] else 1

if __name__=='__main__':
    raise SystemExit(main())
