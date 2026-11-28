"""Disposable stock JP continuous cold-start relay experiment. Not production qualified.
Requires initialized native roles/completion flags, exact scheduler and inactive transport.
PINE batches are not transactions; no guest-side ownership lock is provided.
"""
import struct,hashlib,time,json
from arcade_profiles import JP,ee_address as A
from pine_go import P,W
from engines.cobra_packet import encode,decode,check_receipt
from engines.system2x6_frame_relay import STOCK_SCHEDULERS,commands
D=JP.data_delta;TX=0x75b170+D;RX=0x75a970+D;CTX=0x75b970+D;FLAGS=0xc741bc+D;LENGTH=0xc751c8+D
fields=['counter','mode','state','command','good','rx_cursor','tx_cursor','seqword','flags','length','rx_header','tx_header','end_counter']
addresses=[CTX+16,CTX,CTX+4,CTX+8,CTX+12,CTX+28,CTX+32,CTX+0x4c,FLAGS,LENGTH,RX,TX,CTX+16]
cmd=b''.join(P(A(a)) for a in addresses)
def state(p):
 v=struct.unpack('<13I',p.call(cmd));r=dict(zip(fields,v));r['counter']&=65535;r['end_counter']&=65535;r['expected']=(v[7]>>8)&255;r['ack']=(v[7]>>16)&255;r['tx_wirecounter']=int.from_bytes(v[11].to_bytes(4,'little')[2:4],'big');return r
def stable(r,i):
 return (r['counter']==r['end_counter'] and r['mode'] in (2,3) and r['flags']==(0x61 if i==0 else 0x69) and r['command']==0 and 8<=r['length']<=2046 and r['tx_cursor']==TX+r['length'] and r['tx_header']&65535==0x314a and r['tx_wirecounter']==((r['counter']+1)&65535))
def inspect(p,i):
 s=state(p)
 if not stable(s,i):return None
 n=(s['length']+2)&~3
 a=p.block(A(TX,n),n)[:s['length']-1]
 b=state(p)
 if s!=b:return None
 z=p.block(A(TX,n),n)[:s['length']-1]
 c=state(p)
 if b!=c or a!=z or a[:2]!=JP.packet_header or a[4]!=s['mode'] or int.from_bytes(a[2:4],'big')!=s['tx_wirecounter'] or a[-3:]!=b'\0'*3:return None
 return s,a
def guard(p,i):
 identity,status=p.info()
 if status!=0 or identity[0]!=JP.serial or any(p.read(A(a))!=w for a,w in JP.signatures):raise RuntimeError('revision/status mismatch')
 a,h=STOCK_SCHEDULERS[JP.id]
 if hashlib.sha256(p.block(A(a,288),288)).hexdigest()!=h:raise RuntimeError('scheduler mismatch')
 add=[JP.selector,0xc74190+D,0xc741a4+D,0xc741b0+D,0xc741b4+D,0xc741b8+D,0xc751c0+D,0xc751c4+D,0xc751cc+D,0xc75a00+D]
 v=struct.unpack('<10I',p.call(b''.join(P(A(a)) for a in add)))
 if v[0]!=i or v[1]&65535 or v[2]&65535 or v[3:6]!=(0xffffffff,)*3 or v[6:]!=(TX,RX,0,0):raise RuntimeError('native ownership mismatch')
 return identity

def receipt_kind(before, after, source, role):
 """Mode 2 parses only the seven-byte header until 32 good packets.
 Mode 3 (including the 32nd startup receipt) runs the command dispatcher.
 This is an observed idle boundary, not atomic RX ownership.
 """
 if (after['state'] & ~3) not in (0x200|role*0x100,0x600|role*0x100):return None
 if after['state']&3 or after['command'] or after['rx_header']&65535:return None
 if before['mode']==2 and after['mode']==2 and after['rx_cursor']==RX+7 and after['good']==before['good']+1 and 0<after['good']<32:return 'startup'
 if after['mode']==3 and after['rx_cursor']==RX+len(source)-2 and (before['mode']==3 or (before['mode']==2 and after['good']==32)):return 'dispatch'
 return None

def run(clients,root,seconds=12):
 initial=[guard(p,i) for i,p in enumerate(clients)]
 if initial[0]!=initial[1]:raise RuntimeError('pair identity mismatch')
 mirrors=[p.read(A(0x59afcc)) for p in clients]
 if mirrors not in ([0,0],[0,1]):raise RuntimeError('role mirror not initialized')
 bases=[0x200,0x300]
 pending=[None,None];last_src=[None,None];last_dest=[None,None];accepted=[0,0];published=[0,0];expired=[0,0];states=[{},{}];cached=[None,None];last_confirmed=[None,None];repeats=[0,0];start=time.monotonic();last_check=start;max_gap=0;last_tick=start;gaps=[];reasons={};last_sample=start
 with (root/'relay.jsonl').open('w') as f:
  def emit(kind,**kw):f.write(json.dumps(dict(t=time.monotonic()-start,event=kind,**kw))+'\n')
  def reject(i,reason):
   k=f'{i+1}:{reason}';reasons[k]=reasons.get(k,0)+1
  def key(s):return (s['counter'],s['tx_header'],s['length'],s['tx_cursor'])
  def clear(s):return s['rx_header']&65535==0
  def valid(s,i):return stable(s,i) and s['mode'] in (2,3) and (s['state'] & ~3) in (0x200|i*0x100,0x600|i*0x100)
  def phase(s):return s['state']&~3
  try:
   while time.monotonic()-start<seconds:
    now=time.monotonic();gap=now-last_tick;max_gap=max(max_gap,gap);last_tick=now
    if gap>.02:gaps.append(gap)
    obs=[state(p) for p in clients]
    for i,p in enumerate(clients):
     s=obs[i]
     if not stable(s,i):continue
     label=str((s['mode'],s['state']));states[i][label]=states[i].get(label,0)+1
     if not valid(s,i):
      if mirrors[i] and s['mode'] in (2,3) and s['state'] in (0x200,0x201,0x202) and published[i]==0:continue
      raise RuntimeError(f'PCB{i+1} lost combat readiness: {s}')
     if pending[i] is None:continue
     prev,src=pending[i];delta=(s['counter']-prev['counter'])&65535;wire=int.from_bytes(src[2:4],'big')
     if not clear(s):
      if time.monotonic()-prev['published_at']>2.0:raise RuntimeError(f'pending header timeout: {obs}; previous {prev}')
      continue
     if not delta and not (mirrors[i] and s['counter']==(wire+1)&65535):continue
     kind=receipt_kind(prev,s,src,i)
     if kind is not None:
      check_receipt(prev,s,src,JP.packet_header)
      if state(p)!=s:continue
      last_confirmed[i]=last_src[i];accepted[i]+=1;emit('receipt',pcb=i+1,receipt_kind=kind,before_good=prev['good'],advance=delta,counter=s['counter'],source_counter=wire,ack=s['ack'],expected=s['expected'],cursor=s['rx_cursor']-RX,mode=s['mode'],state=s['state'],good=s['good']);pending[i]=None
     elif s['state']&3 in (1,2) and s['rx_cursor']==RX and s['command']==0 and delta and state(p)==s:
      last_confirmed[i]=None;expired[i]+=1;emit('expired',pcb=i+1,advance=delta,counter=s['counter'],source_counter=wire,ack=s['ack'],expected=s['expected'],state=s['state'],good=s['good'],cursor=s['rx_cursor']-RX,mode=s['mode'],rx_header=s['rx_header'],command=s['command']);pending[i]=None
     elif time.monotonic()-prev['published_at']>2.0:raise RuntimeError(f'PCB{i+1} uncertain pending receipt: {s}')
    for i,p in enumerate(clients):
     s=obs[i]
     if not valid(s,i):continue
     x=inspect(p,i)
     if x is not None and valid(x[0],i):cached[i]=x
    for i,p in enumerate(clients):
     if pending[i] is not None or cached[1-i] is None:continue
     s=state(p)
     if not valid(s,i) or not clear(s) or s['counter']==last_dest[i]:continue
     if not (s['rx_cursor']==RX or s['state']==phase(s)):continue
     peer,src=cached[1-i];src_key=(peer['counter'],hashlib.sha256(src).hexdigest())
     if src[6] not in (s['expected'],(s['expected']-1)&255):reject(i,'sequence');continue
     repeated=src_key==last_src[i]
     if repeated and (last_confirmed[i]!=src_key or repeats[i]>=2):reject(i,'repeat_limit');continue
     live_peer=state(clients[1-i]);skew=((s['counter']-peer['counter']+32768)&65535)-32768
     if not valid(live_peer,1-i) or key(live_peer)!=key(peer):reject(i,'source_changed');continue
     if abs(skew)>(600 if s['mode']==2 or peer['mode']==2 else 30):reject(i,'skew');continue
     data=decode(encode(src,JP.packet_header),JP.packet_header);n=(len(data)+3)&~3
     tail=p.block(A(RX+n-4),4);data+=tail[len(data)-(n-4):]
     if state(p)!=s:continue
     repeats[i]=repeats[i]+1 if repeated else 0;last_confirmed[i]=None;pending[i]=(dict(s,published_at=time.monotonic()),src);last_src[i]=src_key;last_dest[i]=s['counter'];published[i]+=1
     p.call(commands(RX+4,data[4:])+commands(RX,data[:4]))
     emit('publish',pcb=i+1,counter=s['counter'],source_counter=peer['counter'],source_bytes=len(src),source_hash=src_key[1],source_payload=src.hex(),repeated_confirmed_source=repeated,expected=s['expected'],seq=src[6],good=s['good'],mode=s['mode'],state=s['state'],skew=skew)
    if time.monotonic()-last_sample>.1:
     emit('sample',counters=[s['counter'] for s in obs],expected=[s['expected'] for s in obs],states_now=[s['state'] for s in obs],pending=[p is not None for p in pending],reasons=dict(reasons));last_sample=time.monotonic()
    if time.monotonic()-last_check>.5:
     if [guard(p,i) for i,p in enumerate(clients)]!=initial:raise RuntimeError('identity changed')
     last_check=time.monotonic();f.flush()
    time.sleep(.0005)
   emit('summary',accepted=accepted,published=published,expired=expired,states=states,max_gap=max_gap,gaps=gaps)
  except BaseException as e:
   emit('stop',error=str(e),accepted=accepted,published=published,expired=expired,states=states,max_gap=max_gap,gaps=gaps);raise
  finally:print('continuous result',accepted,published,expired,states,'max_gap',max_gap,flush=True)
