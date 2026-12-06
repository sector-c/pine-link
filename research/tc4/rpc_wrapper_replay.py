"""Offline TC4 LIBNET wrapper replay with explicit RPC request/reply envelopes.

Uses only locally supplied hash-checked TC4LOAD and synthetic RAM. No PINE
connection, live guest code injection, or emulator modification. The address
encoding and interface IDs below are opaque fixtures, not confirmed IOP ABI.
"""
from dataclasses import dataclass
from collections import Counter
import argparse
import json
import struct
from .native_boundary import word, signed16, inspect_elf, chain, TX_FREE, RX_FREE
from .socket_caller_replay import CPU, NativeModel, MASK, require, signed32, SP_IFACE, FLAGS, SOCKET, RX_BUSY, ERR, PING, settle
from engines.system2x6_tc4 import decode_data
from .socket_provider import IPS, PORT, SIZE, SocketProvider

# Include the real marshalling helpers and 64-byte alignment wrapper, but
# stop at the underlying multi-RPC service (not a modeled SIF DMA engine).
WINDOWS = {0x2d9d50:0x2d9dc8, 0x2d9368:0x2d9410, 0x2d8c20:0x2d8cb8,
           0x2d8b60:0x2d8c1c, 0x2d8d80:0x2d8df0, 0x2d8df0:0x2d8e38,
           0x2d8e38:0x2d8e80, 0x2d9108:0x2d91ec, 0x2d8f48:0x2d9058,
           0x2d8890:0x2d8944, 0x2d8948:0x2d899c, 0x2d89a0:0x2d89f4,
           0x2d89f8:0x2d8a84, 0x2d8a88:0x2d8ab4}
TOP = frozenset(list(WINDOWS)[:9])
EVENT_TARGETS = {0x362c08:None, 0x363278:"event1", 0x363338:"event3"}
CONTEXTS = {'interface':(0xc218c0,0xc21900), 'tx':(0xc21080,0xc210c0), 'rx':(0xc22100,0xc22140)}
OPS = {0x23:('interface',0,12),9:('interface',28,28),7:('interface',20,84),
       6:('tx',None,20),1:('tx',68,4),2:('tx',8,4),3:('tx',8,4),
       14:('tx',36+SIZE,8),13:('rx',16,28+SIZE)}
# Explicit modeled tokens. Four-word layout is proven; semantics are not.
ADDR = (bytes.fromhex('01000000010203040000000000000000'),
        bytes.fromhex('01000000050607080000000000000000'))
IFACE_ID = 1


def align64(n):return (n+63)&~63

def pack(*words):return struct.pack('<'+'I'*len(words),*(x&MASK for x in words))

@dataclass(frozen=True)
class Rpc:
    op:int
    lane:str
    request:bytes
    send_size:int
    receive_size:int


class WrapperCPU(CPU):
    """Execute bounded native wrappers with nested native helper calls."""
    def __init__(self,vm,target,regs,sp):
        require(target in TOP,'unqualified wrapper entry')
        self.vm=vm;self.mem=vm.mem;self.r=[0]*32;self.r[29]=sp
        self.r[31]=0xfeed0000
        for k,v in regs.items():self.r[k]=v&MASK
        self.name='rpc';self.pc=target;self.root=target;self.active=target
        self.stack=[];self.pending=None;self.hi_register=None

    def linear(self,pc):
        w=word(self.vm.elf,pc);op,rs,rt,rd=w>>26,(w>>21)&31,(w>>16)&31,(w>>11)&31
        f=w&63;r=self.r
        if op==55: # ld, low word only; stack high word initialized by native sd
            r[rt]=self.load((r[rs]+signed16(w&0xffff))&MASK)
        elif op==0 and f==0x23:r[rd]=(r[rs]-r[rt])&MASK
        elif op==0 and f==0x2a:r[rd]=int(signed32(r[rs])<signed32(r[rt]))
        elif op==0 and f==0x0b:
            if r[rt]:r[rd]=r[rs]
        else:return super().linear(pc)
        r[0]=0

    def run(self):
        if self.pending is not None:
            result=self.vm.rpc_finish(self.pending)
            if result is None:return None
            self.r[2]=result&MASK;self.pending=None;self.pc+=8
        for _ in range(5000):
            pc=self.pc;require(self.active<=pc<WINDOWS[self.active] and pc%4==0,'wrapper escaped')
            w=word(self.vm.elf,pc);op,rs,rt=w>>26,(w>>21)&31,(w>>16)&31
            if op==3:
                dst=((pc+4)&0xf0000000)|((w&0x3ffffff)<<2)
                self.r[31]=pc+8;self.linear(pc+4)
                if dst in WINDOWS:
                    self.stack.append((self.active,pc+8));self.active=dst;self.pc=dst;continue
                if dst==0x2d8620:
                    require(self.active==0x2d8890,'unexpected RPC origin')
                    result=self.vm.rpc_start(self.r)
                    if isinstance(result,tuple):self.pending=result;return None
                    self.r[2]=result&MASK
                elif dst==0x122b70:
                    a,b,n=self.r[4:7];require(n<=0x1000,'copy bounds');self.vm.put(a,self.vm.get(b,n));self.r[2]=a
                elif dst==0x125640:
                    self.r[2]=len(self.vm.cstr(self.r[4]).encode())
                elif dst==0x125528:
                    a,b=self.r[4:6];self.vm.put(a,self.vm.cstr(b).encode()+b'\0');self.r[2]=a
                elif dst==0x110248: # only the native oversized-buffer error branch
                    self.r[2]=0
                else:raise RuntimeError(f'unqualified wrapper external {dst:x}')
                self.pc=pc+8
            elif op==0 and w&63==8:
                dest=self.r[rs];self.linear(pc+4)
                if not self.stack:
                    require(dest==0xfeed0000,'wrapper return mismatch');return signed32(self.r[2])
                self.active,expected=self.stack.pop();require(dest==expected,'nested return mismatch');self.pc=dest
            elif op in (4,5,6,7,20,21,1):
                x,y=self.r[rs],self.r[rt]
                if op in (4,20):take=x==y
                elif op in (5,21):take=x!=y
                elif op==6:take=signed32(x)<=0
                elif op==7:take=signed32(x)>0
                else:
                    require(rt in (0,1,2,3),'unqualified branch')
                    take=signed32(x)<0 if rt in (0,2) else signed32(x)>=0
                if take or (op not in (20,21) and not(op==1 and rt in (2,3))):self.linear(pc+4)
                self.pc=pc+4+4*signed16(w&0xffff) if take else pc+8
            else:self.linear(pc);self.pc=pc+4
        raise RuntimeError('wrapper instruction budget')


class EventDispatch(CPU):
    """Execute original event poll and jump table dispatch, not its error recovery."""
    def __init__(self,vm):
        self.vm=vm;self.mem=vm.mem;self.r=[0]*32;self.r[29]=SP_IFACE
        self.name='event_poll';self.pending=None;self.pc=0x3631e8
        self.hi_register=None
        for i in range(11):self.mem[0x5abbd0+4*i]=word(vm.elf,0x5abbd0+4*i)

    def run(self):
        for _ in range(64):
            pc=self.pc
            if pc==0x36320c:return 'rpc-error'
            if pc in EVENT_TARGETS:return EVENT_TARGETS[pc]
            require(0x3631e8<=pc<=0x363270,'event dispatch escaped')
            w=word(self.vm.elf,pc);op,rs,rt=w>>26,(w>>21)&31,(w>>16)&31
            if op==3:
                dst=((pc+4)&0xf0000000)|((w&0x3ffffff)<<2)
                require(dst==0x2d9d50,'unexpected event call')
                self.r[31]=pc+8;self.linear(pc+4);self.vm.call(self,dst);self.pc=pc+8
            elif op==4:
                take=self.r[rs]==self.r[rt];self.linear(pc+4)
                self.pc=pc+4+4*signed16(w&0xffff) if take else pc+8
            elif op==0 and w&63==8:
                dest=self.r[rs];self.linear(pc+4)
                require(dest in EVENT_TARGETS,'unmodeled native event handler')
                self.pc=dest
            else:self.linear(pc);self.pc=pc+4
        raise RuntimeError('event dispatch budget')


class RpcNativeModel(NativeModel):
    def __init__(self,*args):
        super().__init__(*args)
        for ctx,buf in CONTEXTS.values():
            self.mem.update(dict.fromkeys(range(ctx,buf+0x800,4),0));self.mem[ctx+0x30]=0x800
        # Wrappers allocate stack frames below their caller's SP.
        for sp in (0x1100000,0x1120000,SP_IFACE):self.mem.update(dict.fromkeys(range(sp-0x1000,sp,4),0))
        self.events=[];self.rpc_log=[];self.rpc_failure=None;self.bad_info=False
        self.event_dispatches=[]

    def rpc_start(self,r):
        ctx,op,mode,buf,send_size,reply_buf,receive_size,callback=r[4:12]
        require(op in OPS,'unknown RPC operation');lane,req,rep=OPS[op]
        require((ctx,buf)==CONTEXTS[lane] and reply_buf==buf and mode==callback==0,'RPC lane or context mismatch')
        if op==6:
            n=self.mem[buf+16];require(1<=n<=64,'resolve string size');req=20+n
        require(send_size==align64(req) and receive_size==align64(rep),'RPC envelope size mismatch')
        data=self.get(buf,req);self.rpc_log.append(Rpc(op,lane,data,send_size,receive_size))
        if self.rpc_failure==op:return -1
        if op==0x23:
            require(bool(self.events),'no modeled interface event');reply=pack(0,IFACE_ID,self.events.pop(0))
        elif op==9:
            require(data[:12]==pack(IFACE_ID,9,16),'interface info selector')
            reply=pack(-1 if self.bad_info else 0,9,16)+ADDR[self.role]
        elif op==7:
            require(data==pack(64)+ADDR[self.role],'interface name input')
            reply=pack(0,0,0,0,0)+IPS[self.role].encode()+b'\0'
        elif op==6:
            require(data[:16]==pack(0,-1,0,0) and data[20:]==IPS[1-self.role].encode()+b'\0','resolve arguments')
            if self.fail_resolve:reply=pack(-0x21e)+bytes(16)
            else:
                res=self.provider.resolve(self.cabinet,IPS[1-self.role]);reply=pack(res.result)+ADDR[1-self.role]
        elif op==1:
            require(data[4:12]==pack(0,PORT) and data[12:28]==ADDR[1-self.role] and data[28:32]==pack(0),'create arguments')
            reply=pack(-0x21e if self.fail_create else self.provider.create(self.cabinet,0,PORT,0).result)
        elif op in (2,3):
            handle,timeout=struct.unpack('<2I',data);require(timeout==MASK,'open/close timeout')
            if op==2 and self.fail_open:reply=pack(-0x21e)
            else:
                res=self.provider.open(self.cabinet,handle) if op==2 else self.provider.close(self.cabinet,handle)
                reply=pack(res.result)
        elif op==14:
            handle,flags,n,timeout,port=struct.unpack_from('<5I',data)
            require((flags,n,timeout,port)==(0,SIZE,500,PORT) and data[20:36]==ADDR[1-self.role],'send arguments')
            res=self.provider.send(self.cabinet,handle,IPS[1-self.role],PORT,data[36:]);reply=pack(res.result,res.flags)
        elif op==13:
            handle,flags,n,timeout=struct.unpack('<4I',data);require((flags,n,timeout)==(0,SIZE,500),'receive arguments')
            if self.receive_override is not None:reply=pack(self.receive_override)
            else:
                ticket=self.provider.begin_receive(self.cabinet,handle,n)
                pending=(ticket,buf,receive_size)
                result=self.rpc_finish(pending)
                return pending if result is None else result
        else:raise RuntimeError('unknown RPC operation')
        require(len(reply)<=receive_size,'response overrun');self.put(buf,reply.ljust(receive_size,b'\0'));return 0

    def rpc_finish(self,pending):
        ticket,buf,size=pending;res=self.provider.poll_receive(self.cabinet,ticket)
        if res is None:return None
        reply=pack(res.result,res.flags)+ADDR[1-self.role]+pack(PORT)+res.payload
        require(len(reply)==28+SIZE and len(reply)<=size,'receive response size')
        self.put(buf,reply.ljust(size,b'\0'));return 0

    def wrapper(self,target,regs,sp):
        c=WrapperCPU(self,target,regs,sp);return c,c.run()

    def prepare(self):
        for lane in CONTEXTS:self.provider.bind(self.cabinet,lane)
        self.provider.configure(self.cabinet,IPS[self.role],'255.255.255.0',IPS[1-self.role])
        require(self.provider.interface_ready(self.cabinet),'interface unavailable')
        self.events=[1,3]
        for expected in ('event1','event3'):
            require(self.poll_event()==expected,'event result')

    def poll_event(self):
        handler=EventDispatch(self).run()
        self.event_dispatches.append(handler)
        if handler in ('event1','event3'):self.run(handler)
        return handler

    def call(self,cpu,target):
        if target not in TOP:return super().call(cpu,target)
        require(not self.pool_locked,'RPC under pool lock')
        w,ret=self.wrapper(target,{i:cpu.r[i] for i in range(4,12)},cpu.r[29])
        if ret is None:
            require(target==0x2d8f48,'unexpected pending wrapper');cpu.pending=w;return True
        cpu.r[2]=ret&MASK;self.calls.append((cpu.name,hex(target),ret));return False

    def finish_receive(self,cpu):
        if not isinstance(cpu.pending,WrapperCPU):return super().finish_receive(cpu)
        require(not self.pool_locked,'receive resumed under pool lock')
        w=cpu.pending;ret=w.run()
        if ret is None:return False
        cpu.pending=None;cpu.r[2]=ret&MASK;self.calls.append((cpu.name,hex(0x2d8f48),ret));return True


def connected(elf):
    provider=SocketProvider(1)
    a,b=(RpcNativeModel(elf,provider,i,100+100*i) for i in range(2))
    for v in (a,b):v.prepare();v.open()
    require(all(v.mem[SOCKET]!=MASK and v.mem[FLAGS]&0x20 for v in (a,b)),'native open failed')
    a.send();b.send();require(a.receive() and b.receive(),'hello pending')
    a.send();require(b.receive(),'ack pending');settle(a,b)
    return provider,a,b


def experiment(elf,cycles=240):
    require(type(cycles) is int and 1<=cycles<=10000,'bounded cycle count')
    p,a,b=connected(elf)
    for i in range(cycles):
        for src,dst in ((a,b),(b,a)):
            # Check a suspended native RecvFrom while the independent TX proceeds.
            require(not dst.receive(),'unexpected pending receive completion')
            payload=pack(src.role,i);src.enqueue_data(i,payload);src.send()
            require(dst.receive(),'receive not completed')
            block=decode_data(dst.consume());require((block.frame,block.payload)==(i,payload),'payload mismatch')
    a.mem[PING]=60;a.watchdog();a.send();require(b.receive(),'ping pending')
    b.send();require(a.receive(),'ping reply pending');require(a.mem[PING]==0,'ping failed')
    for v in (a,b):v.audit()
    return {'scope':'offline original EE wrappers and caller replay; modeled IOP RPC service',
            'cycles_each_direction':cycles,'native_link_states':[v.state() for v in (a,b)],
            'datagrams_sent':p.sent,'datagrams_received':p.received,'native_errors':[v.mem[ERR] for v in (a,b)],
            'native_tx_free':[len(chain(v.mem,TX_FREE)) for v in (a,b)],
            'native_rx_free':[len(chain(v.mem,RX_FREE)) for v in (a,b)],
            'native_rx_busy':[len(chain(v.mem,RX_BUSY)) for v in (a,b)],
            'rpc_counts':[dict(Counter(hex(r.op) for r in v.rpc_log)) for v in (a,b)],
            'rpc_envelopes':sorted(set((hex(r.op),r.lane,r.send_size,r.receive_size) for v in (a,b) for r in v.rpc_log)),
            'event_dispatches':[v.event_dispatches for v in (a,b)],'provider_failure':p.failure}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('elf');parser.add_argument('--cycles',type=int,default=240)
    args=parser.parse_args();print(json.dumps(experiment(inspect_elf(args.elf),args.cycles),indent=2))
