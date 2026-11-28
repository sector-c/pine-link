"""Audit recorded startup/gameplay receipt consistency. Not live buffer ownership proof."""
import argparse, hashlib,json
from collections import Counter
from pathlib import Path

def verify(lines, revision):
 header={'jp':b'J1','ex':b'U1'}[revision];pending={};pub=Counter();accepted=Counter();verified=Counter();ambiguous=Counter();expired=Counter();rebases=Counter();phase=Counter();first={};last={};terminal=None;last_t=-1;last_attempt={};confirmed={};repeat_count=Counter();last_dest={};maximum_good=Counter();samples=[]
 def check(v,reason):
  if not v:raise ValueError(reason)
 for i,line in enumerate(lines,1):
  try:
   r=json.loads(line);t=r['t'];kind=r['event'];check(type(t) in (int,float) and last_t<=t<3600 and terminal is None,'time/terminal');last_t=t
   if kind=='sample':samples.append(r);continue
   if kind in ('summary','stop'):
    terminal=kind
    for field,c in (('published',pub),('accepted',accepted),('expired',expired)):check(r[field]==[c[1],c[2]],field+' totals')
    continue
   side=r['pcb'];check(type(side) is int and side in (1,2),'cabinet')
   if kind=='publish':
    check(side not in pending,'overlap');s=bytes.fromhex(r['source_payload']);check(10<=len(s)<=2045 and s[:2]==header and s[4] in (2,3) and s[-3:]==bytes(3),'source format');check(len(s)==r['source_bytes'] and hashlib.sha256(s).hexdigest()==r['source_hash'],'source hash/length');check(s[6]==r['seq'] and s[6] in (r['expected'],(r['expected']-1)&255),'sequence')
    for name in ('counter','source_counter'):check(type(r[name]) is int and 0<=r[name]<=65535,'counter')
    check(int.from_bytes(s[2:4],'big')==(r['source_counter']+1)&65535,'wire counter')
    bound=120 if side==2 and accepted[side]==0 and r['mode']==2 else 30;check(r['skew']==((r['counter']-r['source_counter']+32768)&65535)-32768 and abs(r['skew'])<=bound,'skew');check(r['mode'] in (2,3),'mode')
    base=0x200+0x100*(side==2)+(r['state']&0x400);check(r['state'] in (base,base|1,base|2),'publication state');check(last_dest.get(side)!=r['counter'],'same recipient counter')
    key=(r['source_counter'],r['source_hash']);repeat=key==last_attempt.get(side);check(r['repeated_confirmed_source'] is repeat,'repeat classification')
    if repeat:check(confirmed.get(side)==key and repeat_count[side]<2,'unconfirmed/excess repeat');repeat_count[side]+=1
    else:repeat_count[side]=0
    confirmed.pop(side,None);last_attempt[side]=key;last_dest[side]=r['counter'];pending[side]=(r,s);pub[side]+=1
   elif kind in ('receipt','expired'):
    check(side in pending,'receipt without publication');p,s=pending.pop(side);check(r['advance']==(r['counter']-p['counter'])&65535 and r['source_counter']==int.from_bytes(s[2:4],'big'),'receipt clock fields');base=0x200+0x100*(side==2)+(r['state']&0x400)
    if kind=='expired':check(r['state']==base|2 and r['advance']!=0,'expiry state');expired[side]+=1;continue
    check(r['state']==base and r['ack']==s[5] and r['expected']==(p['expected']+int(s[6]==p['expected']))&255,'receipt ACK/sequence/state')
    if r['phase']=='handshake':check(p['mode']==r['mode']==2 and r['cursor']==7 and 1<=r['good']<32,'handshake receipt')
    else:check(r['phase']=='dispatch' and r['mode']==3 and r['cursor']==len(s)-2 and r['good']==32,'dispatch receipt')
    accepted[side]+=1;confirmed[side]=(p['source_counter'],p['source_hash']);maximum_good[side]=max(maximum_good[side],r['good'])
    if r['advance']!=1:
     if side==2 and r['counter']==(r['source_counter']+1)&65535:rebases[side]+=1
     else:ambiguous[side]+=1;continue
    verified[side]+=1;phase[(side,r['phase'])]+=1
    if r['mode']==3:first.setdefault(side,(t,r['counter']));last[side]=(t,r['counter'])
   else:raise ValueError('unknown event')
  except (KeyError,TypeError,ValueError,IndexError) as e:raise ValueError(f'line {i}: {e}') from e
 check(terminal is not None,'missing terminal')
 rates={str(i):((last[i][1]-first[i][1])&65535)/(last[i][0]-first[i][0]) for i in first if last[i][0]>first[i][0]}
 return dict(revision=revision,elapsed=last_t,terminal=terminal,published=[pub[1],pub[2]],accepted=[accepted[1],accepted[2]],verified=[verified[1],verified[2]],ambiguous=[ambiguous[1],ambiguous[2]],expired=[expired[1],expired[2]],pending=sorted(pending),rebases=[rebases[1],rebases[2]],handshake=[phase[1,'handshake'],phase[2,'handshake']],dispatch=[phase[1,'dispatch'],phase[2,'dispatch']],maximum_good=[maximum_good[1],maximum_good[2]],first_mode3=first,last_mode3=last,mode3_counter_rate=rates,scope='record consistency, not gameplay or atomic ownership proof')

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('trace',type=Path);p.add_argument('--revision',required=True,choices=('ex','jp'));a=p.parse_args()
 with a.trace.open() as f:print(json.dumps(verify(f,a.revision),indent=2))
