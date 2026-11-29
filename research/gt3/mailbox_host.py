"""Host half of the experimental guest mailbox ABI. Never installs game hooks."""
import struct
from collections import Counter, deque
from dataclasses import dataclass
from engines.ee_rpc_relay import RpcBus, PFIM, PFIS, REPLY, FAILURE, FUTURE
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
    def __init__(self, peers, bus=None, coalesce_keys=False, layouts=None, session_tokens=None, control_guard=None):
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
        self.active={}; self.active_generation={}; self.last={}; self.events=[deque() for _ in self.peers]
        self.completed=0; self.submitted=0; self.callbacks=0
        self.coalesce_keys=coalesce_keys; self.coalesced=0
        self.faulted=False
        self.control_guard=control_guard
        self.callback_generation=self.bus.generation
        self.stale_callbacks_discarded=0
        # Host observations only. Publication does not prove guest consumption.
        self._traffic=[Counter() for _ in self.peers]
        self._callback_traffic=[Counter() for _ in self.peers]
        # Provenance from actual admitted guest requests, not menu inference.
        self.last_pfis_generation = [None] * len(self.peers)
        self.last_native_reset_generation = None

    def traffic_snapshot(self):
        """Detached JSON-compatible per-peer counters for bounded live trials."""
        keys=('pfim_requests','pfis_requests','pfim_completions_published',
              'pfis_completions_published','pfis_frames_submitted',
              'pfis_failure_replies','pfis_future_replies','pfis_cancelled_replies')
        return {'topology_generation':self.bus.generation,
                'last_native_reset_generation':self.last_native_reset_generation,
                'last_pfis_generation':list(self.last_pfis_generation),
                'peers':[dict({k:row[k] for k in keys}, peer=i,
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
    def abandon(self):
        """Drop host-owned work only; never clear a live guest mailbox."""
        self.faulted = True
        self.bus.abandon()
        self.active.clear()
        self.active_generation.clear()
        self.last.clear()
        for q in self.events:
            self.stale_callbacks_discarded += len(q)
            q.clear()

    def completions_for(self, i):
        """Host-side completion admission; default preserves RpcBus behavior.

        The GT3 late-worker host may defer a reply under a research-only
        startup gate. This does not change native mailbox writes, PFIS,
        callback delivery, or any other MailboxHost configuration.
        """
        return self.bus.completions(i)

    def step(self):
        if self.faulted:
            raise RuntimeError('GT3 host session faulted; restart all disposable VMs')
        try:
            return self._step()
        except (OSError, EOFError, RuntimeError, ValueError, struct.error):
            # A PINE write or submit may already have happened. No replay,
            # reattachment, or speculative recovery after a partial failure.
            self.abandon()
            raise

    def _step(self):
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
                valid=(n==(8 if sel>>30==0 else 0) and reply_n==0) if lane==0 else (n==124 and reply_n==REPLY)
                if not valid: raise RuntimeError('invalid request lengths')
                data=p.block(addr+32,n) if n else b''
                if words(p.block(addr,28))!=header: raise RuntimeError('torn request')
                candidates.append((i,lane,p,addr,rid,sel,data,header))
        # Research control-epoch buses may refuse the complete native batch.
        # This must precede every RPC submission and every guest publication.
        preflight = getattr(self.bus, 'preflight_requests', None)
        if preflight is not None:
            preflight(tuple((i, lane, rid, sel)
                            for i,lane,p,addr,rid,sel,data,header in candidates))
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
                raise RuntimeError('guest request changed during preflight')
            self.bus.submit(i,(rid<<1)|lane,(PFIM,PFIS)[lane],sel,data)
            if lane == 1:
                self.last_pfis_generation[i] = self.bus.generation
            elif sel >> 30 == 1:
                self.last_native_reset_generation = self.bus.generation
            key=(i,lane)
            self.active[key]=rid;self.active_generation[key]=self.bus.generation
            self.last[key]=rid;self.submitted+=1
            self._traffic[i][('pfim_requests','pfis_requests')[lane]]+=1
        self.bus.tick()
        # RpcBus clears its own pending callbacks on reset. The host has a
        # second, unsent queue per guest, which must also discard callbacks
        # belonging to the previous topology generation. Already published
        # events remain guest-owned; never clear their state from the host.
        if self.bus.generation != self.callback_generation:
            if self.bus.generation < self.callback_generation:
                raise RuntimeError('RPC topology generation regressed')
            for q in self.events:
                self.stale_callbacks_discarded += len(q)
                q.clear()
            self.callback_generation=self.bus.generation
        # Drain into a local batch before publishing ANY reply. A RESET may
        # follow an already-completed PFIS in the same poll; the dispatcher
        # cancels pending calls, but an already-completed success is stale.
        # Only the explicit cancelled completion is safe across generations.
        batches = tuple(tuple(self.completions_for(i)) for i in range(len(self.peers)))
        for i, rows in enumerate(batches):
            for c in rows:
                if c.request_id & 1:
                    generation = self.active_generation.get((i,1))
                    if generation is None or (generation != self.bus.generation and not c.cancelled):
                        raise RuntimeError('stale PFIS completion across topology generation')
        for i,(p,layout) in enumerate(zip(self.peers,self.layouts)):
            for c in batches[i]:
                lane=c.request_id&1; rid=c.request_id>>1; addr=layout.slots[lane];key=(i,lane)
                self.verify(p,layout)
                if self.active.get(key)!=rid or words(p.block(addr,8))!=(1,rid): raise RuntimeError('completion lost ownership')
                if len(c.payload)!=(REPLY if lane else 0): raise RuntimeError('bad completion length')
                if c.payload: p.write_block(addr+160,c.payload)
                p.write_block(addr+20,struct.pack('<i',-1 if c.cancelled else 0))
                if words(p.block(addr,8))!=(1,rid): raise RuntimeError('guest changed before publication')
                p.write_block(addr+24,struct.pack('<I',rid))
                del self.active[key];del self.active_generation[key];self.completed+=1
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
                if len(self.events[i])>4096:raise RuntimeError('callback queue exceeded safety limit')
            self.verify(p,layout)
            if self.events[i] and self.can_publish_callback(p,layout) and p.read(layout.event)==0:
                e=self.events[i].popleft()
                if len(e.payload)>76: raise RuntimeError('oversized callback')
                p.write_block(layout.event+4,struct.pack('<III',e.selector,len(e.payload),0)+e.payload.ljust(76,b'\0'))
                if p.read(layout.event)!=0: raise RuntimeError('callback mailbox changed')
                p.write_block(layout.event,struct.pack('<I',1));self.callbacks+=1
                self._callback_traffic[i][e.selector]+=1
