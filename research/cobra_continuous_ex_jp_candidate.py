"""Disposable stock EX/JP continuous relay experiment. Not safe for production.
Requires explicit initialized roles and verified original scheduler and inactive transport.
PINE batches are not transactions; no guest-side ownership lock is provided.
"""
import struct,hashlib,time,json,os
from collections import deque
import passive_timing as timing
from research.cobra_trace import BoundedTrace
from arcade_profiles import JP,EX,ee_address as A
from engines.cobra_packet import encode,decode,check_receipt
from engines.system2x6_frame_relay import commands
from research.cobra_live_profile import LiveMap

def make_runner(profile):
 m=LiveMap(profile)
 return m

def phase89_sequence_allowed(expected, sequence, *, strict=False):
 # Original EX receive handler increments a mismatch counter for every
 # nonmatching sequence; at eight it sets state bit 0x8. The previous
 # expected-1 allowance may exhaust that budget while the gate holds TX.
 return sequence == expected or (not strict and sequence == (expected-1)&255)

def phase89_release_sequence_allowed(expected, sequence, mismatches):
 # One original preceding sequence may be dispatched by native EX below
 # the eight-mismatch limit. Keep one count of margin; never edit sequence.
 # An exact sequence is always allowed, including at the native cap of 8:
 # the native validator recomputes its low state bits on every packet, so
 # the next exact packet resets the mismatch count and clears bit 0x8.
 if not 0 <= mismatches <= 8:
  return False
 return sequence == expected or (mismatches <= 6 and sequence == (expected-1)&255)

MISMATCH_CAP = 0x8
LINK_FALLBACK_SECONDS = 10.0
# Cold start can leave one cabinet in native mode 3 while its peer keeps
# restarting the mode 2 handshake: the mode-3 side keeps getting packets, so it
# never falls back, and the peer cannot finish. Like briefly unplugging the
# cable, stop delivering to the mode-3 side until its native lag check drops
# it to mode 2, then both handshake again. No guest state is written.
ASYMMETRIC_SECONDS = 2.0
WITHHOLD_MAX_SECONDS = 3.0

def cold_ex_sequence_budget(expected, sequence, seqword, *, profile, cold, mode):
 # In original EX mode-2 receive code, every preceding sequence increments
 # the mismatch counter (seqword low byte), even if the source counter/hash
 # changes. At eight mismatches, the game sets state bit 0x8 and aborts the
 # handshake. Keep two counts of margin for concurrent guest execution.
 # An exact sequence remains eligible to reset the native mismatch count.
 if profile is not EX or not cold or mode != 2 or sequence == expected:
  return True
 if sequence != (expected-1)&255:
  return False
 return (seqword & 255) < 6


@timing.subsystem('relay')
@timing.relay_capture
def run(clients,root,seconds=12,*,profile=JP,cold=False,phase89_policy=None,bounded_trace=False):
 if seconds is None and not (bounded_trace and cold and ((profile is EX and phase89_policy == 'budgeted') or (profile is JP and phase89_policy is None))):
  raise ValueError('unbounded relay requires bounded diagnostics and a supported cold revision policy')
 m=make_runner(profile); state=m.state;stable=m.stable;inspect=m.inspect;guard=m.guard;RX=m.rx
 phase89_barrier = profile is EX and os.environ.get('COBRA_EXPERIMENT_PHASE89_BARRIER') == '1'
 phase89_strict = phase89_barrier and os.environ.get('COBRA_EXPERIMENT_PHASE89_STRICT_SEQUENCE') == '1'
 phase89_budgeted = phase89_strict and os.environ.get('COBRA_EXPERIMENT_PHASE89_BUDGETED_RELEASE') == '1'
 if phase89_policy is not None:
  if phase89_policy != 'budgeted' or profile is not EX or not cold:
   raise ValueError('budgeted phase89 policy requires cold EX')
  phase89_barrier=phase89_strict=phase89_budgeted=True
 phase89_released=False
 phase89_started=None
 def native89(x):
  if x is None:return False
  s=x[1]
  return len(s)>11 and s[7]==0x4c and s[8]==1 and s[11]==89

 initial=[guard(p,i) for i,p in enumerate(clients)]
 if initial[0]!=initial[1]:raise RuntimeError('pair identity mismatch')
 mirrors=[p.read(A(m.mirror)) for p in clients]
 if mirrors not in ([0,0],[0,1]):raise RuntimeError('role mirror not initialized')
 bases=[0x200 if cold else 0x600,(0x200 if cold else 0x600)+(0x100 if mirrors[1] else 0)]
 def base(s,i):return bases[i] | (s['state']&0x400 if cold else 0)
 def accepted_states(s,i):
  # Native bit 0x8 (eight consecutive sequence mismatches) is not terminal:
  # the next exact-sequence packet clears it. Keep relaying exact packets.
  core=(base(s,i),base(s,i)|1,base(s,i)|2) if cold else (base(s,i),base(s,i)|2)
  return core+tuple(x|MISMATCH_CAP for x in core)
 linked=[False,False];fallback_since=None;fallbacks=0;mismatch_caps=[0,0];capped=[False,False]
 asym_since=None;withhold=None;resyncs=0
 sample_start=[0,0];sample_end=[0,0];source_recheck=[0,0];dest_recheck=[0,0]
 def observed_destination(p,i,s):
  result=state(p)==s
  dest_recheck[i]=timing.now()
  return result
 def timing_publication(i,s,peer,src,write_start,write_end,success):
  if timing.ENABLED:
   timing.record('publication',pcb=i+1,endpoint=getattr(clients[i],'endpoint',None),
                 source_counter=peer['counter'],destination_counter=s['counter'],expected=s['expected'],
                 sequence=src[6],native_mismatches=s['seqword']&255,mode=s['mode'],state=s['state'],
                 source_sample_start_ns=sample_start[1-i],source_sample_end_ns=sample_end[1-i],
                 source_recheck_end_ns=source_recheck[1-i],destination_recheck_end_ns=dest_recheck[i],
                 write_start_ns=write_start,write_end_ns=write_end,success=success,
                 source_age_at_write_ns=write_start-sample_end[1-i])
 def publish(i,p,s,peer,src,data):
  write_start=timing.now();success=False
  try:
   p.call(commands(RX+4,data[4:])+commands(RX,data[:4]));success=True
  finally:
   timing_publication(i,s,peer,src,write_start,timing.now(),success)
 cold_budget_hold=[None,None]
 pending=[None,None];last_src=[None,None];last_dest=[None,None];accepted=[0,0];published=[0,0];expired=[0,0];states=[{},{}];cached=[None,None];last_confirmed=[None,None];repeats=[0,0];start=time.monotonic();last_check=start;max_gap=0;last_tick=start;gaps=deque(maxlen=256) if bounded_trace else [];reasons={};last_sample=start
 with (BoundedTrace(root/'relay.jsonl') if bounded_trace else (root/'relay.jsonl').open('w')) as f:
  def emit(kind,**kw):
   if bounded_trace:kw.pop('source_payload',None)
   f.write(json.dumps(dict(t=time.monotonic()-start,event=kind,**kw))+'\n')
  if timing.ENABLED:timing.record('relay_start',trace_monotonic_origin=start)
  def reject(i,reason):
   k=f'{i+1}:{reason}';reasons[k]=reasons.get(k,0)+1
  last_native=start
  def native_diagnostic():
   # Read-only original EX local and peer 40-byte co-op records. No guest writes.
   # Single PINE read batch per cabinet; snapshots are not atomic with guest cycles.
   results=[]
   for i,client in enumerate(clients):
    try:
     data=client.block(A(0x75e690 + (profile.data_delta)),80)
     local,remote=data[:40],data[40:]
     def parse_rec(b):
      return {'phase':struct.unpack_from('<i',b,0)[0],
              'selection':struct.unpack_from('<I',b,8)[0],
              'status':struct.unpack_from('<i',b,16)[0],
              'options':[b[k] for k in (20,21,22,24,25)]}
     results.append({'pcb':i+1,'local':parse_rec(local),'peer':parse_rec(remote)})
    except Exception as exc:
     results.append({'pcb':i+1,'error':str(exc)})
   emit('native_phase',records=results)
  def key(s):return (s['counter'],s['tx_header'],s['length'],s['tx_cursor'])
  def clear(s):return s['rx_header']&65535==0
  def consumed(s):
   # At the native mismatch cap (0x1d1eb0) the game resets the RX cursor and
   # returns -1 without clearing the RX header, so the stale header stays.
   # The buffer is free for the next exact packet, which clears the cap.
   return clear(s) or (bool(s['state']&MISMATCH_CAP) and s['rx_cursor']==RX and s['command']==0)
  def valid(s,i):return stable(s,i) and s['mode'] in ((2,3) if cold else (3,)) and s['state'] in accepted_states(s,i)
  try:
   while seconds is None or time.monotonic()-start<seconds:
    pass_start=timing.now()
    try:
     now=time.monotonic();gap=now-last_tick;max_gap=max(max_gap,gap);last_tick=now
     if gap>.02:gaps.append(gap)
     obs=[state(p) for p in clients]
     if cold:
      modes=[s['mode'] for s in obs]
      if withhold is not None:
       j,since=withhold
       if modes[j]!=3 or now-since>WITHHOLD_MAX_SECONDS:
        emit('asymmetric_released',pcb=j+1,modes=modes,seconds=now-since);withhold=None;asym_since=None;linked=[False,False]
      elif sorted(modes)==[2,3]:
       if asym_since is None:asym_since=now
       elif now-asym_since>ASYMMETRIC_SECONDS:
        j=modes.index(3);withhold=(j,now);resyncs+=1
        emit('asymmetric_withhold',pcb=j+1,modes=modes,good=[s['good'] for s in obs])
        print(f'COBRA LINK RESYNC pcb={j+1} in mode 3, peer stuck in mode 2; pausing delivery so both handshake again',flush=True)
      else:asym_since=None
     if timing.ENABLED:
      timing.record('relay_observation',counters=[s['counter'] for s in obs],
                    expected=[s['expected'] for s in obs],modes=[s['mode'] for s in obs],
                    states=[s['state'] for s in obs],good=[s['good'] for s in obs],
                    native_mismatches=[s['seqword']&255 for s in obs])
     for i,p in enumerate(clients):
      s=obs[i]
      if not stable(s,i):continue
      label=str((s['mode'],s['state']));states[i][label]=states[i].get(label,0)+1
      if not valid(s,i):
       if mirrors[i] and s['mode'] in (2,3) and (s['state'] & ~3)==(bases[i]&~0x100) and published[i]==0:continue
       raise RuntimeError(f'PCB{i+1} lost combat readiness: {s}')
      if cold_budget_hold[i] is not None and time.monotonic()-cold_budget_hold[i]>3.0:
       raise RuntimeError(f'PCB{i+1} port={getattr(p,"endpoint","unknown")} cold handshake stalled waiting for native sequence; no unsafe replay')
      if s['state']&MISMATCH_CAP and not capped[i]:
       capped[i]=True;mismatch_caps[i]+=1;emit('mismatch_cap',pcb=i+1,mode=s['mode'],state=s['state'],expected=s['expected'],counter=s['counter'])
      elif not s['state']&MISMATCH_CAP and capped[i]:
       capped[i]=False;emit('mismatch_cap_cleared',pcb=i+1,mode=s['mode'],state=s['state'],expected=s['expected'])
      if s['mode']==3 and s['good']==32:linked[i]=True
      if all(linked) and s['mode']!=3:
       # Native mode 3 drops to mode 2 only when lag exceeds 30, and mode 2
       # re-handshakes by itself. Keep relaying for a bounded time.
       if not cold:raise RuntimeError(f'PCB{i+1} link fell back to mode {s["mode"]}')
       linked=[False,False];fallback_since=time.monotonic();fallbacks+=1
       emit('link_fallback',pcb=i+1,mode=s['mode'],state=s['state'],good=s['good'],counter=s['counter'])
       print(f'COBRA LINK FALLBACK pcb={i+1} mode={s["mode"]}; native re-handshake in progress',flush=True)
      if fallback_since is not None:
       if all(linked):
        emit('link_restored',seconds=time.monotonic()-fallback_since);fallback_since=None
       elif time.monotonic()-fallback_since>LINK_FALLBACK_SECONDS:
        raise RuntimeError(f'PCB{i+1} link did not return to mode 3 within {LINK_FALLBACK_SECONDS:.0f} s')
      if pending[i] is None:continue
      prev,src=pending[i];delta=(s['counter']-prev['counter'])&65535;wire=int.from_bytes(src[2:4],'big')
      if not consumed(s):
       if time.monotonic()-prev['published_at']>2.0:raise RuntimeError(f'pending header timeout: {obs}; previous {prev}')
       continue
      if not delta and not (mirrors[i] and s['counter']==(wire+1)&65535):continue
      handshake = cold and prev['mode']==2 and s['mode']==2 and s['rx_cursor']==RX+7 and s['good']==prev['good']+1 and 1<=s['good']<32
      dispatched = s['mode']==3 and s['rx_cursor']==RX+len(src)-2 and (prev['mode']==3 or cold and s['good']==32)
      if s['state']==base(s,i) and (handshake or dispatched) and s['command']==0:
       check_receipt(prev,s,src,profile.packet_header)
       if state(p)!=s:continue
       last_confirmed[i]=last_src[i];accepted[i]+=1;emit('receipt',phase='handshake' if handshake else 'dispatch',pcb=i+1,advance=delta,counter=s['counter'],source_counter=wire,ack=s['ack'],expected=s['expected'],cursor=s['rx_cursor']-RX,mode=s['mode'],state=s['state'],good=s['good']);pending[i]=None
      elif s['state']==base(s,i)|2 and s['rx_cursor']==RX and s['command']==0 and delta and state(p)==s:
       last_confirmed[i]=None;expired[i]+=1;emit('expired',pcb=i+1,advance=delta,counter=s['counter'],source_counter=wire,ack=s['ack'],expected=s['expected'],state=s['state'],good=s['good']);pending[i]=None
      elif s['state']&MISMATCH_CAP and s['command']==0 and delta and state(p)==s:
       # Consumed, but it was the eighth mismatch. Not a receipt; the next
       # exact packet clears the native cap. Never replay the old frame.
       last_confirmed[i]=None;emit('consumed_at_mismatch_cap',pcb=i+1,advance=delta,counter=s['counter'],source_counter=wire,expected=s['expected'],state=s['state'],good=s['good']);pending[i]=None
      elif time.monotonic()-prev['published_at']>2.0:raise RuntimeError(f'PCB{i+1} uncertain pending receipt: {s}')
     for i,p in enumerate(clients):
      s=obs[i]
      if not valid(s,i):continue
      sampling=timing.now();x=inspect(p,i,initial=s);sampled=timing.now()
      if x is not None and valid(x[0],i):
       cached[i]=x;sample_start[i]=sampling;sample_end[i]=sampled
     if phase89_barrier and not phase89_released and any(native89(x) for x in cached):
      if phase89_started is None:
       phase89_started=time.monotonic();emit('phase89_gate_wait')
      if time.monotonic()-phase89_started>30.0:
       raise RuntimeError('phase89 barrier timed out without two native producers')
      if all(native89(x) for x in cached) and all(x is None for x in pending):
       staged=[]
       for i,p in enumerate(clients):
        s=state(p)
        if not valid(s,i) or not consumed(s) or s['counter']==last_dest[i]:break
        if not (s['rx_cursor']==RX or s['state']==base(s,i)):break
        peer,src=cached[1-i]
        src_key=(peer['counter'],hashlib.sha256(src).hexdigest())
        allowed = (phase89_release_sequence_allowed(s['expected'],src[6],s['seqword']&255)
                   if phase89_budgeted else phase89_sequence_allowed(s['expected'],src[6],strict=phase89_strict))
        if not allowed:reject(i,'phase89_sequence');break
        repeated=src_key==last_src[i]
        if repeated and (last_confirmed[i]!=src_key or repeats[i]>=2):reject(i,'phase89_repeat');break
        live_peer=state(clients[1-i]);source_recheck[1-i]=timing.now()
        skew=((s['counter']-peer['counter']+32768)&65535)-32768
        if not valid(live_peer,1-i) or key(live_peer)!=key(peer):reject(i,'phase89_source_changed');break
        if abs(skew)>30:reject(i,'phase89_skew');break
        data=decode(encode(src,profile.packet_header),profile.packet_header);n=(len(data)+3)&~3
        tail=p.block(A(RX+n-4),4);data+=tail[len(data)-(n-4):]
        staged.append((i,p,s,src,peer,src_key,repeated,skew,data))
       if len(staged)==2 and all(observed_destination(p,i,s) for i,p,s,*_ in staged):
        # Both original phase89 frames were independently produced and
        # simultaneously revalidated BEFORE either recipient is written.
        for i,p,s,src,peer,src_key,repeated,skew,data in staged:
         repeats[i]=repeats[i]+1 if repeated else 0
         last_confirmed[i]=None
         pending[i]=(dict(s,published_at=time.monotonic()),src)
         last_src[i]=src_key;last_dest[i]=s['counter'];published[i]+=1
        for i,p,s,src,peer,src_key,repeated,skew,data in staged:
         publish(i,p,s,peer,src,data)
         emit('publish',pcb=i+1,counter=s['counter'],source_counter=peer['counter'],source_bytes=len(src),source_hash=src_key[1],source_payload=src.hex(),repeated_confirmed_source=repeated,expected=s['expected'],seq=src[6],mode=s['mode'],state=s['state'],skew=skew)
        emit('phase89_gate_released',source_counters=[x[4]['counter'] for x in staged],
             expected=[x[2]['expected'] for x in staged], sequences=[x[3][6] for x in staged],
             mismatches=[x[2]['seqword']&255 for x in staged], budgeted=phase89_budgeted)
        phase89_released=True
        continue
     for i,p in enumerate(clients):
      if pending[i] is not None or cached[1-i] is None:continue
      if withhold is not None and withhold[0]==i:reject(i,'asymmetric_withhold');continue
      if phase89_barrier and not phase89_released and native89(cached[1-i]):
       reject(i,'phase89_await_peer_original');continue
      s=state(p)
      if not valid(s,i) or not consumed(s) or s['counter']==last_dest[i]:continue
      if not (s['rx_cursor']==RX or s['state']==base(s,i)):continue
      peer,src=cached[1-i];src_key=(peer['counter'],hashlib.sha256(src).hexdigest())
      strict = phase89_strict and phase89_started is not None and not phase89_released
      if s['state']&MISMATCH_CAP and src[6]!=s['expected']:reject(i,'mismatch_cap_exact_only');continue
      if not phase89_sequence_allowed(s['expected'],src[6],strict=strict):reject(i,'phase89_hold_sequence' if strict else 'sequence');continue
      if not cold_ex_sequence_budget(s['expected'],src[6],s['seqword'],profile=profile,cold=cold,mode=s['mode']):
       reject(i,'cold_ex_sequence_budget')
       if cold_budget_hold[i] is None:
        cold_budget_hold[i]=time.monotonic()
        emit('cold_ex_sequence_hold',pcb=i+1,port=getattr(p,'endpoint',None),expected=s['expected'],seq=src[6],native_mismatches=s['seqword']&255)
        print(f'COBRA LINK HOLD port={getattr(p,"endpoint","unknown")} pcb={i+1} expected={s["expected"]} seq={src[6]} mismatches={s["seqword"]&255}; waiting for native exact sequence',flush=True)
       continue
      repeated=src_key==last_src[i]
      if repeated and (last_confirmed[i]!=src_key or repeats[i]>=2):reject(i,'repeat_limit');continue
      live_peer=state(clients[1-i]);source_recheck[1-i]=timing.now();skew=((s['counter']-peer['counter']+32768)&65535)-32768
      if not valid(live_peer,1-i) or key(live_peer)!=key(peer):reject(i,'source_changed');continue
      limit=120 if cold and i==1 and accepted[i]==0 and s['mode']==2 else 30
      if abs(skew)>limit:reject(i,'skew');continue
      data=decode(encode(src,profile.packet_header),profile.packet_header);n=(len(data)+3)&~3
      tail=p.block(A(RX+n-4),4);data+=tail[len(data)-(n-4):]
      if not observed_destination(p,i,s):continue
      repeats[i]=repeats[i]+1 if repeated else 0;last_confirmed[i]=None;pending[i]=(dict(s,published_at=time.monotonic()),src);last_src[i]=src_key;last_dest[i]=s['counter'];published[i]+=1
      publish(i,p,s,peer,src,data)
      if cold_budget_hold[i] is not None:
       emit('cold_ex_sequence_resumed',pcb=i+1,port=getattr(p,'endpoint',None),seconds=time.monotonic()-cold_budget_hold[i],expected=s['expected'],seq=src[6])
       cold_budget_hold[i]=None
      emit('publish',pcb=i+1,counter=s['counter'],source_counter=peer['counter'],source_bytes=len(src),source_hash=src_key[1],source_payload=src.hex(),repeated_confirmed_source=repeated,expected=s['expected'],seq=src[6],mode=s['mode'],state=s['state'],skew=skew)
     if phase89_barrier and time.monotonic()-last_native>.5:
      native_diagnostic();last_native=time.monotonic()
     if time.monotonic()-last_sample>.1:
      emit('sample',counters=[s['counter'] for s in obs],expected=[s['expected'] for s in obs],states_now=[s['state'] for s in obs],modes=[s['mode'] for s in obs],good=[s['good'] for s in obs],cursors=[s['rx_cursor']-RX for s in obs],pending=[p is not None for p in pending],reasons=dict(reasons));last_sample=time.monotonic()
     if time.monotonic()-last_check>.5:
      if [guard(p,i) for i,p in enumerate(clients)]!=initial:raise RuntimeError('identity changed')
      last_check=time.monotonic();f.flush()
     sleep_start=timing.now();time.sleep(.0005)
     if timing.ENABLED:timing.record('sleep',requested_ns=500000,start_ns=sleep_start,actual_ns=timing.now()-sleep_start)
    finally:
     if timing.ENABLED:timing.record('relay_pass',start_ns=pass_start,duration_ns=timing.now()-pass_start)
   emit('summary',accepted=accepted,published=published,expired=expired,states=states,max_gap=max_gap,gaps=list(gaps),mismatch_caps=mismatch_caps,link_fallbacks=fallbacks,resyncs=resyncs)
  except BaseException as e:
   emit('stop',error=str(e),accepted=accepted,published=published,expired=expired,states=states,max_gap=max_gap,gaps=list(gaps));raise
  finally:print('continuous result',accepted,published,expired,states,'max_gap',max_gap,flush=True)
