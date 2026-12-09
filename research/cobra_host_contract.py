"""Offline Cobra local-pair RPC contract; no PINE or live installation API.

The adapter under test uses synthetic, exclusively owned buffers. A fault
retires the entire experiment. No retry after uncertain publication.
"""
from collections import deque
from dataclasses import dataclass
import struct
import time

CAP = 0x840
MASK = 0xffffffff


def require(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def pack(*words):
    return struct.pack('<' + 'I'*len(words), *(w & MASK for w in words))


def align(n):
    return (n+63)&~63


def address(role):
    return pack(1)+bytes((20+10*role,0,168,192))+bytes(8)


@dataclass(frozen=True)
class Request:
    seq: int
    ack: int
    op: int
    send: int
    reply: int
    result: int
    fault: int

    def validate(self):
        require(not self.fault and 0<=self.ack<self.seq<=MASK and self.seq==self.ack+1,
                'invalid or retired request')
        require(0<=self.send<=CAP and 0<self.reply<=CAP and self.send%64==self.reply%64==0,
                'invalid RPC envelope')


class Service:
    """Sufficient modeled caller contract, not a physical IOP implementation."""
    def __init__(self, clock=time.monotonic, receive_seconds=1.0):
        require(0<receive_seconds<=5,'receive policy')  # 1 ms .. 5 s
        self.clock=clock
        self.receive_seconds=receive_seconds # experimental, native time unit unqualified
        self.phase=['new','new']
        self.tx=[False,False]
        self.queue=[deque(),deque()]
        self.pending=[None,None]
        self.sent=[0,0];self.received=[0,0];self.dropped=[0,0]
        self.receive_timeouts=[0,0]
        # Non-blocking build: callable(role) -> True while the guest receive
        # ring holds packets the game has not taken yet (see ring_* below).
        self.ring_buffered=None
        self.ring_yields=[0,0]
        self.closed=False

    def retire(self):
        self.closed=True
        self.pending[:]=[None,None]
        for q in self.queue:q.clear()

    def response(self,role,lane,req,raw):
        require(not self.closed and role in (0,1) and lane in ('tx','rx'),'retired service or lane')
        req.validate();require(len(raw)==req.send,'request bytes')
        op=req.op; env=(req.send,req.reply);handle=role+1;peer=1-role
        def check(sizes,condition=True):require(env==sizes and condition,f'unsupported RPC {lane} {op:#x} {env}')
        if lane=='tx' and op in (0x1e,0x1f):
            check((0,64),self.tx[role]==(op==0x1f));self.tx[role]=op==0x1e;return pack(0)
        if lane=='rx' and op==0x20:
            # Opaque configuration token is a fixture: no dereference or echo.
            check((64,64));return pack(0)
        if lane=='rx' and op==8:
            check((64,1088),raw[:4]==pack(256));return pack(1,1)
        if lane=='rx' and op==9:
            check((64,64));ident,kind,size=struct.unpack_from('<3I',raw)
            require(ident==1 and (kind,size) in ((8,4),(9,16)),'interface selector')
            return pack(0,kind,size)+(pack(2) if kind==8 else address(role))
        if lane=='rx' and op==0x32:
            check((64,64),raw[:4]==pack(0));return pack(0)
        if lane=='rx' and op in (0x21,0x22):
            check((0,64));return pack(-544)
        if lane=='rx' and op==1:
            check((128,64),self.phase[role]=='new' and raw[:68]==pack(0,0,8020,*([0]*14)))
            self.phase[role]='created';return pack(handle)
        if lane=='rx' and op in (2,3):
            check((64,64),raw[:8]==pack(handle,-1) and self.phase[role] in (('created',) if op==2 else ('created','open')))
            self.phase[role]='open' if op==2 else 'closed'
            if op==3:self.queue[role].clear()
            return pack(0)
        if lane=='rx' and op==0x33:
            check((64,64),self.phase[role]=='closed' and raw[:4]==pack(0));return pack(0)
        if lane=='tx' and op==14:
            n=struct.unpack_from('<I',raw,8)[0]
            check((align(36+n),64));return self._send(role,raw)
        if lane=='rx' and op==13:
            h,flags,n,timeout=struct.unpack_from('<4I',raw)
            check((64,align(28+n)),self.phase[role]=='open' and (h,flags,timeout)==(handle,0,1000) and 1<=n<=2048)
            if self.ring_buffered is not None and self.ring_buffered(role):
                # Older packets wait in the guest ring: answer "no data" so the
                # game takes them from the ring first; packet order is kept.
                self.ring_yields[role]+=1;self.pending[role]=None
                return pack(-500,0)+address(peer)+pack(8020)
            if self.pending[role] is None:self.pending[role]=(req.seq,self.clock()+self.receive_seconds)
            seq,deadline=self.pending[role];require(seq==req.seq,'changed pending receive')
            q=self.queue[role]
            if q:
                require(len(q[0])<=n,'unqualified truncation')
                data=q.popleft();self.received[role]+=1
                result=pack(len(data),0)+address(peer)+pack(8020)+data
            elif self.clock()>=deadline:
                self.receive_timeouts[role]+=1
                result=pack(-500,0)+address(peer)+pack(8020)
            else:return None
            self.pending[role]=None;return result
        raise RuntimeError(f'unmodeled RPC {lane} {op:#x}')

    def _send(self,role,raw):
        handle=role+1;peer=1-role
        require(len(raw)>=36,'send request bytes')
        h,flags,n,timeout,port=struct.unpack_from('<5I',raw)
        require(self.phase[role]=='open' and self.tx[role] and (h,flags,timeout,port)==(handle,0,1000,8020) and 1<=n<=2047 and len(raw)==align(36+n) and raw[20:36]==address(peer),
                f'unsupported send request from PCB{role+1}')
        if self.phase[peer]!='open':self.dropped[role]+=1
        else:
            require(len(self.queue[peer])<60,'queue overflow')
            self.queue[peer].append(raw[36:36+n])
        self.sent[role]+=1;return pack(n,0)

    def ring_send(self,role,raw):
        """A send the guest fast path already answered with (n, 0)."""
        require(not self.closed and role in (0,1),'retired service or lane')
        self._send(role,raw)

    def ring_receive(self,role):
        """Next queued packet as the complete receive reply, or None."""
        require(not self.closed and role in (0,1),'retired service or lane')
        if self.phase[role]!='open' or not self.queue[role]:return None
        data=self.queue[role].popleft();self.received[role]+=1
        return (pack(len(data),0)+address(1-role)+pack(8020)+data).ljust(align(28+len(data)),b'\0')


class Dispatcher:
    """Synthetic buffer contract. Adapter must enforce an owned session lease.

    The guest retains ownership after publication until ack or whole-session
    destruction, even after a fault. A partial write is never retried.
    """
    def __init__(self,service,clock=time.monotonic):
        self.service=service;self.clock=clock;self.pending={};self.last={};self.completed={};self.retired=False
        self.first_seen={};self.completed_timing={}

    def retire(self):
        self.retired=True;self.pending.clear();self.first_seen.clear();self.service.retire()

    def tick(self,role,lane,port):
        require(not self.retired,'dispatcher retired')
        key=(role,lane)
        tick_started=self.clock()
        try:
            poll=getattr(port,'poll_guard',None)
            if poll is None:port.guard()
            else:poll()  # only read-only observations until the full guard below
            row=port.record();require(not row.fault,'guest fault')
            last=self.last.get(key,0)
            if row.seq==row.ack:
                require(row.seq==last and key not in self.pending,'unknown idle sequence')
                return False
            row.validate();require(row.ack==last,'sequence gap')
            if poll is not None and key not in self.pending:port.guard()
            raw=port.read(row.send)
            require(port.record()==row and len(raw)==row.send,'unstable request')
            if key not in self.pending:
                self.pending[key]=(row,raw,self.clock()+10)
                self.first_seen[key]=tick_started
            saved,data,deadline=self.pending[key]
            require((saved,data)==(row,raw) and self.clock()<deadline,'changed or expired request')
            reply=self.service.response(role,lane,row,raw)
            if reply is None:return False
            reply_ready=self.clock()
            require(len(reply)<=row.reply,'oversized reply')
            reply=reply.ljust(row.reply,b'\0')
            port.guard();require(port.record()==row,'request changed before reply')
            port.write(reply)
            require(port.read(row.reply)==reply and port.record()==row,'reply readback or ownership failure')
            port.guard();require(port.record()==row,'request changed before completion')
            port.complete(row.seq) # completion must be last, no retry if uncertain
            finished=self.clock()
            self.completed_timing[key]=(reply_ready-self.first_seen.pop(key),finished-reply_ready)
            self.last[key]=row.seq;self.completed[key]=row;del self.pending[key]
            return True
        except BaseException:
            self.retire();raise
