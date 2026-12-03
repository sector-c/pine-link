"""Host half of the experimental guest mailbox ABI. Never installs game hooks."""
import struct
from collections import Counter, deque
from dataclasses import dataclass
from engines.ee_rpc_relay import RpcBus, PFIM, PFIS, REPLY, FAILURE, FUTURE
from research.gt3.da09_reference import (
    PFWE_FIFO_LIMIT, request_shape_valid, callback_shape_valid)
BASE=0x00110000
SLOT=(BASE,BASE+0x500)
EVENT=BASE+0xa00
PROOF=BASE+0xb00
MAGIC=0x504c4e4b

@dataclass(frozen=True)
class MailboxLayout:
    """Addresses for a single, already-owned EE mailbox allocation."""
    base: int = BASE

    def __post_init__(self):
        if type(self.base) is not int or self.base < 0x100000 or self.base % 64 or self.base + 0xb40 > 0x02000000:
            raise ValueError('invalid EE mailbox base')

    @property
    def slots(self):
        return (self.base, self.base + 0x500)

    @property
    def event(self):
        return self.base + 0xa00

    @property
    def proof(self):
        return self.base + 0xb00


def words(raw):
    return struct.unpack('<'+'I'*(len(raw)//4),raw)

class MailboxHost:
    """Single writer; fixed offsets relative to each explicitly owned mailbox.
    Publish payload and result, then reply ID. Guest exclusively owns state.
    Guest timeout/poison and stale snapshots abort instead of replaying writes.
    """
    def __init__(self, peers, bus=None, coalesce_keys=False, layouts=None, session_tokens=None, control_guard=None, callback_ack_timeout=20.0):
        if type(callback_ack_timeout) not in (int,float) or not 0 < callback_ack_timeout <= 60:
            raise ValueError('bounded native PFWE callback acknowledgement timeout required')
        self.callback_ack_timeout=callback_ack_timeout
        self.peers=tuple(peers)
        if not 2<=len(self.peers)<=8: raise ValueError('2..8 endpoints required')
        self.layouts = tuple(layouts) if layouts is not None else (MailboxLayout(),) * len(self.peers)
        if len(self.layouts) != len(self.peers) or any(not isinstance(x, MailboxLayout) for x in self.layouts):
            raise ValueError('one mailbox layout per endpoint required')
        if len({id(p) for p in self.peers}) != len(self.peers):
            raise ValueError('duplicate endpoint object')
        # Optional future dynamic adapter generation guard: the native guest
        # installer must first write a new nonzero per-VM token into proof+0x18.
        # This is an accidental stale-session check, NOT native ownership proof.
        if session_tokens is None:
            self._token_by_peer_id={}
        else:
            tokens=tuple(session_tokens)
            if (len(tokens)!=len(self.peers) or
                    any(type(t) is not int or not 0<t<=0xffffffff for t in tokens)):
                raise ValueError('one nonzero u32 session token per endpoint required')
            self._token_by_peer_id={id(p):t for p,t in zip(self.peers,tokens)}
        self.bus=bus or RpcBus(tuple(f'PINE{i+1:04d}'.encode() for i in range(len(self.peers))))
        self.active={}; self.last={}; self.events=[deque() for _ in self.peers]
        self.completed=0; self.submitted=0; self.callbacks=0
        self.coalesce_keys=coalesce_keys; self.coalesced=0
        self.faulted=False
        self.sample_retries=0
        self.control_guard=control_guard
        self.callback_generation=self.bus.generation
        self.stale_callbacks_discarded=0
        # A callback is not acknowledged merely because the host published it.
        # The native EE worker exclusively clears event.state after consumption.
        self._published_callback=[None for _ in self.peers]
        self.callbacks_acknowledged=0
        self._callback_acked_by_peer=[0 for _ in self.peers]
        self._callback_published_at=[None for _ in self.peers]
        self.callback_backlog_limit=PFWE_FIFO_LIMIT
        # Host observations only. Publication does not prove guest consumption.
        self._traffic=[Counter() for _ in self.peers]
        self._callback_traffic=[Counter() for _ in self.peers]

    def traffic_snapshot(self):
        """Detached JSON-compatible per-peer counters for bounded live trials."""
        keys=('pfim_requests','pfis_requests','pfim_completions_published',
              'pfis_completions_published','pfis_frames_submitted',
              'pfis_failure_replies','pfis_future_replies','pfis_cancelled_replies',
              'sample_retries')
        now=self.bus.clock()
        return {'topology_generation':self.bus.generation,
                'peers':[dict({k:row[k] for k in keys}, peer=i,
                              callbacks_acknowledged=self._callback_acked_by_peer[i],
                              pfwe_pending=len(self.events[i]),
                              pfwe_inflight=self._published_callback[i] is not None,
                              pfwe_inflight_generation=(self._published_callback[i][1]
                                  if self._published_callback[i] is not None else None),
                              pfwe_ack_age_ms=(round((now-self._callback_published_at[i])*1000,3)
                                  if self._callback_published_at[i] is not None else None),
                              callbacks_published_by_selector={
                                  f'0x{sel:08x}':n for sel,n in self._callback_traffic[i].items()})
                         for i,row in enumerate(self._traffic)]}

    def verify(self,p,layout):
        if p.read(layout.proof)!=MAGIC: raise RuntimeError('harness magic missing')
        expected=self._token_by_peer_id.get(id(p))
        if expected is not None and p.read(layout.proof+0x18)!=expected:
            raise RuntimeError('GT3 mailbox allocation generation mismatch')
    def can_publish_callback(self, p, layout):
        """Legacy resident worker is already active; subclasses may defer."""
        return True
    def step(self):
        if self.faulted:
            raise RuntimeError('GT3 host session faulted; restart all disposable VMs')
        try:
            return self._step()
        except (OSError, EOFError, RuntimeError, ValueError, struct.error):
            # A PINE write or submit may already have happened. No replay,
            # reattachment, or speculative recovery after a partial failure.
            self.retire()
            raise

    def retire(self):
        """Fail closed without changing native guest-owned callback/RPC slots.

        A published callback may still be executing in the original EE worker.
        Never clear its memory, reattach, or replay a partial reply.
        """
        if self.faulted:
            return
        self.faulted=True
        self.bus.close()
        for queue in self.events:
            self.stale_callbacks_discarded += len(queue)
            queue.clear()
        self.active.clear()
        self.last.clear()
        self._published_callback=[None for _ in self.peers]
        self._callback_published_at=[None for _ in self.peers]

    def _step(self):
        # Observe native EE callback receipts before admitting new work.
        # Never reuse a mailbox or infer success while event.state is busy.
        for i,(p,layout) in enumerate(zip(self.peers,self.layouts)):
            self.verify(p,layout)
            state=p.read(layout.event)
            if state not in (0,1):
                raise RuntimeError('guest poisoned callback state')
            if self._published_callback[i] is not None and state == 0:
                self._published_callback[i]=None
                self._callback_published_at[i]=None
                self.callbacks_acknowledged+=1
                self._callback_acked_by_peer[i]+=1
            elif (self._published_callback[i] is not None and
                    self.bus.clock() - self._callback_published_at[i] > self.callback_ack_timeout):
                raise RuntimeError('native PFWE callback receipt timed out')
            elif self._published_callback[i] is None and state == 1:
                raise RuntimeError('unowned callback in EE event slot')
        # Validate every console and both lanes before admitting ANY request.
        # This prevents a malformed second console from partially advancing
        # the first console's host-side bus state in the same poll.
        for p,layout in zip(self.peers,self.layouts):
            self.verify(p,layout)
        candidates=[]
        for i,(p,layout) in enumerate(zip(self.peers,self.layouts)):
            for lane,addr in enumerate(layout.slots):
                header=words(p.block(addr,28)); state,rid,sel,n,reply_n,_,reply_id=header
                key=(i,lane)
                if state not in (0,1): raise RuntimeError('guest poisoned mailbox')
                if state!=1 or reply_id==rid: continue
                if key in self.active:
                    if self.active[key]!=rid: raise RuntimeError('request changed in flight')
                    continue
                if not 0<rid<0x80000000 or rid<=self.last.get(key,0): raise RuntimeError('stale request id')
                valid=request_shape_valid(lane,sel,n,reply_n)
                if not valid: raise RuntimeError('invalid request lengths')
                data=p.block(addr+32,n) if n else b''
                if words(p.block(addr,28))!=header:
                    # PINE batches are not atomic against the running EE.
                    # Nothing was submitted for this request yet, so a torn
                    # sample is a recoverable race: skip it and resample on
                    # the next poll. Corruption checks above stay fatal.
                    self.sample_retries += 1
                    self._traffic[i]['sample_retries'] += 1
                    continue
                candidates.append((i,lane,p,addr,rid,sel,data,header))
        # Evaluate any optional echo-storm gate for ALL candidate PFIM
        # requests before submitting work for either peer to RpcBus.
        # The guard may raise, faulting the entire host; it never drops,
        # coalesces, or fabricates a guest request.
        if self.control_guard is not None:
            for i,lane,p,addr,rid,sel,data,header in candidates:
                if lane == 0:
                    self.control_guard.observe(i,rid,sel,bytes(data))
        for i,lane,p,addr,rid,sel,data,header in candidates:
            # The guest can run concurrently with the host. This last check
            # narrows, but does NOT eliminate, the no-CAS PINE sampling race.
            if words(p.block(addr,28))!=header:
                # Not yet submitted for this request: resample next poll.
                self.sample_retries += 1
                self._traffic[i]['sample_retries'] += 1
                continue
            self.bus.submit(i,(rid<<1)|lane,(PFIM,PFIS)[lane],sel,data)
            key=(i,lane)
            self.active[key]=rid;self.last[key]=rid;self.submitted+=1
            self._traffic[i][('pfim_requests','pfis_requests')[lane]]+=1
        self.bus.tick()
        # RpcBus clears its own pending callbacks on reset. The host has a
        # second, unsent queue per guest, which must also discard callbacks
        # belonging to the previous topology generation. Already published
        # events remain guest-owned; never clear their state from the host.
        if self.bus.generation != self.callback_generation:
            if self.bus.generation < self.callback_generation:
                raise RuntimeError('RPC topology generation regressed')
            # A previously published callback is already guest-owned and
            # cannot be safely retracted through PINE. Preserve its ticket;
            # the new generation's RESET/STATUS stays queued until the EE
            # worker clears the old event slot, in original FIFO order.
            for q in self.events:
                self.stale_callbacks_discarded += len(q)
                q.clear()
            self.callback_generation=self.bus.generation
        for i,(p,layout) in enumerate(zip(self.peers,self.layouts)):
            for c in self.bus.completions(i):
                lane=c.request_id&1; rid=c.request_id>>1; addr=layout.slots[lane];key=(i,lane)
                self.verify(p,layout)
                if self.active.get(key)!=rid or words(p.block(addr,8))!=(1,rid): raise RuntimeError('completion lost ownership')
                if len(c.payload)!=(REPLY if lane else 0): raise RuntimeError('bad completion length')
                if c.payload: p.write_block(addr+160,c.payload)
                p.write_block(addr+20,struct.pack('<i',-1 if c.cancelled else 0))
                if words(p.block(addr,8))!=(1,rid): raise RuntimeError('guest changed before publication')
                p.write_block(addr+24,struct.pack('<I',rid))
                del self.active[key];self.completed+=1
                traffic=self._traffic[i]
                traffic[('pfim_completions_published','pfis_completions_published')[lane]]+=1
                if lane:
                    # submitted denotes the model enqueued this peer's frame,
                    # not that the other game's driver consumed it.
                    if c.submitted: traffic['pfis_frames_submitted']+=1
                    marker=struct.unpack_from('<I',c.payload)[0]
                    if not c.submitted and marker==FAILURE: traffic['pfis_failure_replies']+=1
                    if not c.submitted and marker==FUTURE: traffic['pfis_future_replies']+=1
                    if c.cancelled: traffic['pfis_cancelled_replies']+=1
            for event in self.bus.callbacks(i):
                # Experimental: suppress identical pending key announcements,
                # never a different message from the same source.
                if self.coalesce_keys and event.selector == 0xfffffffc and len(event.payload)==12 and event.payload[4]&0xf0==0x40:
                    previous=next((old for old in reversed(self.events[i])
                                   if old.selector==0xfffffffc and old.payload[:4]==event.payload[:4]),None)
                    if previous == event:
                        self.coalesced+=1
                        continue
                self.events[i].append(event)
                if len(self.events[i])>self.callback_backlog_limit:
                    raise RuntimeError('DA09-compatible PFWE callback backlog exhausted')
            self.verify(p,layout)
            if (self.events[i] and self._published_callback[i] is None
                    and self.can_publish_callback(p,layout) and p.read(layout.event)==0):
                e=self.events[i].popleft()
                if not callback_shape_valid(e.selector,e.payload):
                    raise RuntimeError('invalid DA09 PFWE callback shape')
                p.write_block(layout.event+4,struct.pack('<III',e.selector,len(e.payload),0)+e.payload.ljust(76,b'\0'))
                if p.read(layout.event)!=0: raise RuntimeError('callback mailbox changed')
                p.write_block(layout.event,struct.pack('<I',1));self.callbacks+=1
                self._published_callback[i]=(e.selector,self.callback_generation)
                self._callback_published_at[i]=self.bus.clock()
                self._callback_traffic[i][e.selector]+=1
