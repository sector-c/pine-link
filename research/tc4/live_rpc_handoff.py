"""Opt-in cold-boot TC4 EE RPC handoff research; local disposable Unix peers only.

This is an EE-side substitute for the missing LIBNET service, NOT a real SIF
completion, Ethernet adapter, or normal PiNE.LINK engine. No list or flag writes.
"""
import argparse
import collections
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import stat
import struct
import time

from .rpc_wrapper_replay import CONTEXTS, ADDR, IFACE_ID, pack
from .socket_provider import SocketProvider, IPS, PORT, SIZE
from .stage_rpc_handoff import ENTRY, shim_bytes
from pine_sol import Pine
from platforms import get_backend

def process_identity(pid):
    return get_backend().process_identity(pid)

MB_OFFSET = 0x7c0
# Research knob: how long an interface event poll with no event is held.
EVENT_IDLE_SECONDS = float(os.environ.get('TC4_EVENT_IDLE_SECONDS', '0.5'))
# Research knob: answer an empty receive with the native timeout (-500) after
# this many ms, as the hardware would for timeout 500 in microseconds. Unset
# keeps the qualified behaviour (hold until a datagram arrives). 0.5-2 ms
# raised the linked attract frame rate from ~20 to ~32 FPS on Linux.
RX_TIMEOUT_SECONDS = float(os.environ['TC4_RX_TIMEOUT_MS'])/1000 if os.environ.get('TC4_RX_TIMEOUT_MS') else None
MASK = 0xffffffff
OBJ, FLAGS, SOCKET, ERROR, FRAME = 0x5acf60, 0xc20fa0, 0xc20f10, 0xc20fa4, 0x5acf68
# These exact lengths were observed in the cold live trial. The service still
# models address tokens and interface metadata (not the physical IOP ABI).
SIZES = {('interface',30):(0,64), ('interface',8):(64,64),
         ('interface',32):(64,64), ('interface',35):(0,64),
         ('interface',7):(64,128), ('tx',6):(64,64),
         ('tx',1):(128,64), ('tx',2):(64,64), ('tx',3):(64,64),
         ('tx',14):(1152,64), ('rx',13):(64,1152)}


def require(ok, detail):
    if not ok:
        raise RuntimeError(detail)


class Service:
    """Local two-cabinet service. The original guest makes all game datagrams."""
    def __init__(self, clock=time.monotonic):
        self.clock=clock
        self.provider=SocketProvider(1,receive_budget=10,clock=clock)
        self.events=[collections.deque((1,3)),collections.deque((1,3))]
        self.pending=[None,None]
        self.event_time=[None,None]
        self.count=[collections.Counter(),collections.Counter()]
        self.control=[collections.Counter(),collections.Counter()]
        self.boot=[[],[]]
        self.rx_timeouts=[0,0]
        for i,cab in enumerate(self.provider.cabinets):
            for lane in CONTEXTS:self.provider.bind(cab,lane)
            self.provider.configure(cab,IPS[i],'255.255.255.0',IPS[1-i])

    def response(self,i,lane,seq,op,data,recv):
        p=self.provider;cab=p.cabinets[i]
        u=lambda n:struct.unpack_from('<I',data,n)[0]
        if lane=='interface' and op==9:
            require((len(data),recv) in ((64,64),(320,320)),'interface query envelope')
            selector,n=u(4),u(8)
            require(u(0)==IFACE_ID,'interface ID')
            if (selector,n,len(data),recv)==(9,16,64,64):
                return pack(0,9,16)+ADDR[i]
            require(selector in (2,3) and n==256 and len(data)==recv==320,'interface selector')
            return pack(0,selector,n)+b'eth0\0'.ljust(n,b'\0')
        require(SIZES.get((lane,op))==(len(data),recv),f'unqualified RPC {lane} {op:#x} {len(data)}/{recv}')
        if lane=='interface':
            if op==30:return pack(0) # event queue reset during initialization
            if op==8:
                require(u(0)==2,'interface list request');return pack(1,IFACE_ID)
            if op==32:
                # Opaque IOP buffer pointer is neither dereferenced nor echoed.
                require(data[4:16]==pack(3,256,0x30687465),'interface start request')
                return pack(0)
            if op==7:
                require(data[:20]==pack(64)+ADDR[i],'interface name request')
                return pack(0,0,0,0,0)+IPS[i].encode()+b'\0'
            if op==35:
                if self.events[i]:return pack(0,IFACE_ID,self.events[i].popleft())
                # Native event dispatch table entry zero returns to event loop.
                # This is a modeled idle notification; physical IOP timeout ABI
                # remains unqualified. Avoid an indefinitely held mailbox.
                if self.event_time[i] is None:self.event_time[i]=self.clock()
                if self.clock()-self.event_time[i]<EVENT_IDLE_SECONDS:return None
                self.event_time[i]=None;return pack(0,IFACE_ID,0)
        if lane=='tx' and op==6:
            n=u(16)
            require(data[:16]==pack(0,-1,0,0) and 1<=n<=44 and data[20+n-1]==0,'resolve request')
            name=data[20:20+n-1].decode('ascii')
            p.resolve(cab,name);return pack(0)+ADDR[1-i]
        if lane=='tx' and op==1:
            require(data[:12]==pack(0,0,PORT) and data[12:28]==ADDR[1-i] and u(28)==0,'socket create request')
            return pack(p.create(cab,0,PORT,0).result)
        if lane=='tx' and op in (2,3):
            require(u(4)==MASK,'socket timeout');handle=u(0)
            return pack((p.open(cab,handle) if op==2 else p.close(cab,handle)).result)
        if lane=='tx' and op==14:
            handle,flags,n,timeout,port=struct.unpack_from('<5I',data)
            require((flags,n,timeout,port)==(0,SIZE,500,PORT) and data[20:36]==ADDR[1-i],'send request')
            raw=data[36:36+n];res=p.send(cab,handle,IPS[1-i],port,raw)
            kind=struct.unpack_from('<I',raw,4)[0]&0xfff
            self.control[i][kind]+=1
            return pack(res.result,res.flags)
        if lane=='rx' and op==13:
            handle,flags,n,timeout=struct.unpack_from('<4I',data)
            require((flags,n,timeout)==(0,SIZE,500),'receive request')
            if self.pending[i] is None:self.pending[i]=(seq,p.begin_receive(cab,handle,n),self.clock())
            require(self.pending[i][0]==seq,'receive sequence changed')
            result=p.poll_receive(cab,self.pending[i][1])
            if result is None:
                if RX_TIMEOUT_SECONDS is not None and self.clock()-self.pending[i][2]>=RX_TIMEOUT_SECONDS and p.expire_receive(cab,self.pending[i][1]):
                    self.pending[i]=None;self.rx_timeouts[i]+=1
                    return pack(-500,0)+ADDR[1-i]+pack(PORT)
                return None
            self.pending[i]=None
            return pack(result.result,result.flags)+ADDR[1-i]+pack(PORT)+result.payload
        raise RuntimeError(f'unhandled RPC {lane} {op:#x}')


class Peer:
    def __init__(self,client,pid,shim, *, installed_lease=None):
        self.p=client;self.pid=pid;self.shim=shim
        self.generation=process_identity(pid)
        require(self.generation is not None,'missing process generation')
        epoch,peer=client.connection_snapshot()
        require(peer==pid,'PINE socket does not belong to expected emulator')
        self.epoch=epoch
        if installed_lease is None:
            client.pin_connection(epoch)
        else:
            require(installed_lease == (epoch,self.generation) and
                    client.connection_is_pinned(epoch),'installation lease changed')
        self.seen={};self.pending_since={}
        self.link_object=None
        self.guard()

    def guard(self):
        p=self.p
        require(process_identity(self.pid)==self.generation and p.connection_is_pinned(self.epoch),'lost process or PINE lease')
        require(p.info()==(('nm00032','00000000',''),0),'wrong or stopped TC4 VM')
        require(p.block(ENTRY,len(self.shim))==self.shim,'research shim changed')
        # Also verify the stock transport service and role-selection anchors.
        require(p.words((0x365c94,0x365ca4,0x364370))==(0x0c0d90b0,0x0c0d9088,0x27bdec40),'TC4 fingerprint changed')

    def state(self, *, allow_boot=False):
        obj=self.p.read(OBJ)
        if allow_boot and obj==0 and self.link_object is None:
            return None
        require(obj%4==0 and 0x100000<=obj<=0x2000000-0x5890,'link object unavailable')
        require(self.link_object is None or obj==self.link_object, 'native link object changed')
        self.link_object=obj
        f,s,e,frame,state,role=self.p.words((FLAGS,SOCKET,ERROR,FRAME,obj+0x5864,obj+0x5888))
        return dict(flags=f,socket=s,error=e,frame=frame,link=state,role=role)

    def tick(self,i,service):
        p=self.p
        require(p.connection_is_pinned(self.epoch),'lost PINE lease')
        for lane,(ctx,buf) in CONTEXTS.items():
            mb=ctx+MB_OFFSET
            row=p.words(range(mb,mb+28,4));seq,ack,op,n,recv,result,fault=row
            require(not fault,'guest handoff expired or faulted; restart both VMs')
            if seq==ack:continue
            require(seq==ack+1 and n<=0x740 and 0<recv<=0x740 and n%64==recv%64==0,'bad mailbox')
            require(p.words((ctx+0x10,ctx+0x30))==(0x80001201,0x800),'wrong native RPC context')
            if lane!='interface' or op==35:
                state=self.state(allow_boot=True)
                if state is None:
                    # Allow the game to finish creating its link object. Do not
                    # service role-dependent RPCs before verifying the role.
                    continue
                require(state['role']==i,'native role differs from expected order')
            data=p.block(buf,n) if n else b''
            require(p.words(range(mb,mb+28,4))==row,'request changed')
            if self.seen.get(lane)!=seq:
                self.seen[lane]=seq;self.pending_since[lane]=time.monotonic()
                if op not in (13,14,35):service.boot[i].append([lane,op,n,recv])
            require(time.monotonic()-self.pending_since[lane]<12,'host request deadline')
            reply=service.response(i,lane,seq,op,data,recv)
            if reply is None:continue
            require(len(reply)<=recv,'oversized response')
            reply=reply.ljust(recv,b'\0')
            # Native caller is suspended, and its context semaphore is held.
            # PINE batches are NOT atomic; completion is published separately.
            require(p.words(range(mb,mb+28,4))==row,'request expired before payload')
            p.write_words([(buf+4*j,w) for j,(w,) in enumerate(struct.iter_unpack('<I',reply))])
            require(p.block(buf,recv)==reply,'reply readback failed')
            require(p.words(range(mb,mb+28,4))==row,'request changed before completion')
            p.write_words([(mb+20,0),(mb+4,seq)])
            service.count[i][op]+=1


def linked_sample(sample):
    """Positive native link evidence, not proof of cooperative gameplay."""
    states=sample['states']
    return (len(states)==2 and all(s is not None and s['link']==3 and s['error']==0
                                    and s['role']==i for i,s in enumerate(states))
            and all(n>0 for n in sample['sent']+sample['received']))


def run(peers,seconds,emit=print, *, scope="live cold-staged EE LIBNET substitute; modeled interface/addresses",
        linked_samples=None):
    require(linked_samples is None or type(linked_samples) is int and 1<=linked_samples<=300,
            'invalid linked sample target')
    service=Service();start=last=time.monotonic();samples=[]
    consecutive=0
    with ThreadPoolExecutor(2) as ex:
        while time.monotonic()-start<seconds:
            fs=[ex.submit(peer.tick,i,service) for i,peer in enumerate(peers)]
            for f in fs:f.result()
            if time.monotonic()-last>=1:
                for peer in peers:peer.guard()
                states=[peer.state(allow_boot=True) for peer in peers]
                require(all(s is not None for s in states) or time.monotonic()-start<15,'native link object initialization timed out')
                sample=dict(seconds=round(time.monotonic()-start,3),states=states,sent=service.provider.sent.copy(),received=service.provider.received.copy())
                samples.append(sample);emit(json.dumps(sample),flush=True);last=time.monotonic()
                consecutive=consecutive+1 if linked_sample(sample) else 0
                if linked_samples is not None and consecutive>=linked_samples:break
            time.sleep(.0005)
    summary=dict(scope=scope,samples=samples,
                 sent=service.provider.sent,received=service.provider.received,dropped_before_open=service.provider.dropped_before_open,
                 rpc_counts=[dict(c) for c in service.count],rx_timeouts=service.rx_timeouts,native_packet_types=[dict(c) for c in service.control],
                 bootstrap=service.boot,final=[peer.state() for peer in peers],
                 linked_sample_target=linked_samples,consecutive_linked_samples=consecutive)
    if linked_samples is not None:
        require(consecutive>=linked_samples and linked_sample(dict(states=summary['final'],
                sent=summary['sent'],received=summary['received'])),'linked sample target not reached')
    emit(json.dumps(summary),flush=True)
    return summary


def private_endpoint(path):
    p=Path(path)
    require(p.is_absolute() and not p.is_symlink() and stat.S_ISSOCK(p.lstat().st_mode),'private absolute Unix socket required')
    require(p.parent.stat().st_uid==os.getuid() and p.parent.stat().st_mode&0o077==0,'endpoint directory must be private')
    return str(p)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('endpoints',nargs=2);ap.add_argument('--pids',nargs=2,type=int,required=True)
    ap.add_argument('--seconds',type=float,default=40,help='bounded research duration (1–300 seconds)');ap.add_argument('--confirm-disposable',action='store_true')
    ap.add_argument('--clang',default='clang');args=ap.parse_args()
    require(args.confirm_disposable and 1<=args.seconds<=300 and len(set(args.pids))==2,'explicit disposable pair required')
    endpoints=[private_endpoint(x) for x in args.endpoints]
    require(len(set(endpoints))==2,'duplicate endpoint')
    shim=shim_bytes(args.clang);clients=[Pine(x) for x in endpoints]
    try:
        # Admission must occur at cold boot before requests expire. No adoption
        # of a prior provider's live mailboxes or guest reset is supported.
        deadline=time.monotonic()+15
        while True:
            try:
                ready=all(c.info()==(('nm00032','00000000',''),0) and c.block(ENTRY,len(shim))==shim for c in clients)
            except (OSError,EOFError,RuntimeError,ValueError):
                ready=False # read-only pre-admission; never retry a leased write
            if ready:break
            require(time.monotonic()<deadline,'cold staged image did not load');time.sleep(.02)
        peers=[Peer(c,pid,shim) for c,pid in zip(clients,args.pids)]
        for peer in peers:
            for ctx,_ in CONTEXTS.values():
                seq,ack=peer.p.words((ctx+MB_OFFSET,ctx+MB_OFFSET+4))
                require(ack==0 and seq in (0,1),'not a fresh handoff')
        run(peers,args.seconds)
    finally:
        for client in clients:client.close()
        print('Research provider stopped. Fully terminate both disposable VMs; do not resume/reconnect.',flush=True)

if __name__=='__main__':main()
