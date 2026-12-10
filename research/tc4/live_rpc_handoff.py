"""Opt-in cold-boot TC4 EE RPC handoff research; local disposable Unix peers only.

This is an EE-side substitute for the missing LIBNET service, NOT a real SIF
completion, Ethernet adapter, or normal PiNE.LINK engine. No list or flag writes.
"""
import argparse
import collections
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import RLock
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
# Non-blocking build (rpc_handoff_nonblocking.S + rpc_fast_path.S): guest
# send/receive rings at 0xC0000, inside the 0x95964-0xFFFFF gap TC4 leaves
# unused. Layout as research/cobra_fast_path.S; magic word written last.
RING, RING_BYTES, RING_MARGIN, RING_SLOTS, RING_SLOT = 0x0c0000, 0xa400, 0x1000, 8, 0x880
RING_TX, RING_RX, RING_CODE, RING_MAGIC = 0x1000, 0x6000, 0x80, 0x424e4c50
NONBLOCKING_MARK = struct.pack('<I', 0x3c0a424e)  # lui $10,0x424e: the guarded hook
FAST_PATH_SHA256 = '4db94d6cb964c23f479728ed6d215a0239ae4e80a0c38647085138ec8885dc6f'


def fast_path():
    import hashlib
    raw = bytes.fromhex(Path(__file__).with_name('rpc_fast_path.hex').read_text(encoding='ascii'))
    require(len(raw) % 4 == 0 and len(raw) <= RING_TX-RING_CODE and
            hashlib.sha256(raw).hexdigest() == FAST_PATH_SHA256, 'fast path hash mismatch')
    return raw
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
    def __init__(self, clock=time.monotonic, idle_receive_seconds=None):
        self.clock=clock
        # Attach sessions can run with only one cabinet for an extended time.
        self.idle_receive_seconds=idle_receive_seconds
        self.provider=SocketProvider(1,receive_budget=10,clock=clock)
        self.events=[collections.deque((1,3)),collections.deque((1,3))]
        self.pending=[None,None]
        self.event_time=[None,None]
        self.count=[collections.Counter(),collections.Counter()]
        self.control=[collections.Counter(),collections.Counter()]
        self.boot=[[],[]]
        self.rx_timeouts=[0,0]
        self.ring_buffered=None  # callable(i): guest receive ring holds packets
        self.ring_yields=[0,0]
        self.stale_ring_sends=[0,0]
        self.rings=None
        self.ring_epoch=0
        self.ring_lock=RLock()
        self.cancelled=[None,None]
        for i,cab in enumerate(self.provider.cabinets):
            for lane in CONTEXTS:self.provider.bind(cab,lane)
            self.provider.configure(cab,IPS[i],'255.255.255.0',IPS[1-i])

    def attach_rings(self,rings):
        require(len(rings)==2 and all(r is None or r.i==i for i,r in enumerate(rings)), 'invalid ring pair')
        # Join happens between service passes. A late ring starts at epoch zero;
        # bring it to the current epoch before accepting its buffered sends.
        with self.ring_lock:
            for ring in rings:
                if ring is not None and ring.epoch!=self.ring_epoch:
                    ring.set_epoch(self.ring_epoch)
            self.rings=rings
            self.ring_buffered=lambda i:rings[i] is not None and rings[i].buffered()

    def response(self,i,lane,seq,op,data,recv):
        # Serialize socket retirement with the short host-side receive dequeue.
        # Ring slot payload writes do not hold this lock: old slots carry the
        # epoch captured at dequeue and will be discarded by the guest.
        with self.ring_lock:
            return self._response(i,lane,seq,op,data,recv)

    def _response(self,i,lane,seq,op,data,recv):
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
            if op==2:return pack(p.open(cab,handle).result)
            if self.rings and self.rings[i] is not None:self.rings[i].drain(self)
            result=p.close(cab,handle)
            if self.rings:
                # Both provider queues are retired by close. Invalidate both
                # receive rings before acknowledging, without writing the
                # guest-owned tail or reusing an unconsumed slot.
                require(self.ring_epoch<MASK,'receive ring epoch exhausted')
                self.ring_epoch+=1
                for ring in self.rings:
                    if ring is not None:ring.set_epoch(self.ring_epoch)
                for j in range(2):
                    if self.pending[j] is not None:
                        self.cancelled[j]=self.pending[j][0]
                        self.pending[j]=None
            return pack(result.result)
        if lane=='tx' and op==14:
            # A full-ring send falls back to the mailbox. A fresh drain here
            # sees every older publish under the same guest TX context lock.
            if self.rings and self.rings[i] is not None:self.rings[i].drain(self)
            return self.ring_send(i,data)
        if lane=='rx' and op==13:
            handle,flags,n,timeout=struct.unpack_from('<4I',data)
            require((flags,n,timeout)==(0,SIZE,500),'receive request')
            if self.cancelled[i]==seq:
                self.cancelled[i]=None
                return pack(-500,0)+ADDR[1-i]+pack(PORT)
            if self.pending[i] is None and self.ring_buffered is not None and self.ring_buffered(i):
                # Older datagrams wait in the guest ring: answer the native
                # timeout so the game takes those first; order is kept.
                self.ring_yields[i]+=1
                return pack(-500,0)+ADDR[1-i]+pack(PORT)
            if self.pending[i] is None:self.pending[i]=(seq,p.begin_receive(cab,handle,n),self.clock())
            require(self.pending[i][0]==seq,'receive sequence changed')
            result=p.poll_receive(cab,self.pending[i][1])
            if result is None:
                hold=RX_TIMEOUT_SECONDS if RX_TIMEOUT_SECONDS is not None else self.idle_receive_seconds
                if hold is not None and self.clock()-self.pending[i][2]>=hold and p.expire_receive(cab,self.pending[i][1]):
                    self.pending[i]=None;self.rx_timeouts[i]+=1
                    return pack(-500,0)+ADDR[1-i]+pack(PORT)
                return None
            self.pending[i]=None
            return pack(result.result,result.flags)+ADDR[1-i]+pack(PORT)+result.payload
        raise RuntimeError(f'unhandled RPC {lane} {op:#x}')

    def ring_send(self,i,data,epoch=None):
        """A send request (mailbox or guest send ring); returns its reply."""
        with self.ring_lock:
            if epoch is not None:
                require(epoch<=self.ring_epoch,'future send ring epoch')
                if epoch!=self.ring_epoch:
                    self.stale_ring_sends[i]+=1
                    return None  # already accepted by the guest, retired by close
            return self._ring_send(i,data)

    def _ring_send(self,i,data):
        p=self.provider;cab=p.cabinets[i]
        require(len(data)==SIZES[('tx',14)][0],'send request size')
        handle,flags,n,timeout,port=struct.unpack_from('<5I',data)
        require((flags,n,timeout,port)==(0,SIZE,500,PORT) and data[20:36]==ADDR[1-i],'send request')
        raw=data[36:36+n];res=p.send(cab,handle,IPS[1-i],port,raw)
        kind=struct.unpack_from('<I',raw,4)[0]&0xfff
        self.control[i][kind]+=1
        return pack(res.result,res.flags)

    def ring_receive(self,i):
        """Next datagram as the complete receive reply for the guest ring, or None."""
        with self.ring_lock:
            item=self.provider.take(self.provider.cabinets[i])
            if item is None:return None
            handle,data=item
            return self.ring_epoch,handle,(pack(SIZE,0)+ADDR[1-i]+pack(PORT)+data).ljust(SIZES[('rx',13)][1],b'\0')


class Rings:
    """Host side of the guest send/receive rings (non-blocking build)."""
    def __init__(self,peer,i):
        self.peer=peer;self.p=peer.p;self.i=i;self.tx_tail=0;self.rx_head=0;self.epoch=0
        self.image=bytes(0x80)+fast_path()

    def install(self):
        p=self.p
        for base in range(RING-RING_MARGIN,RING+RING_BYTES+RING_MARGIN,0x1000):
            require(not any(p.block(base,0x1000)),'TC4 ring region is in use')
        p.write_words([(RING+4*j,w) for j,(w,) in enumerate(struct.iter_unpack('<I',self.image))])
        require(p.block(RING,len(self.image))==self.image,'ring readback')
        p.write_words([(RING+0x10,RING_MAGIC)])  # enables the guest fast path

    def check(self):
        p=self.p
        require(p.read(RING+0x10)==RING_MAGIC and p.block(RING+RING_CODE,len(self.image)-RING_CODE)==self.image[RING_CODE:],'fast-path code changed')
        require(p.read(RING+0x14)==self.epoch,'ring epoch changed by someone else')
        for base in (RING-RING_MARGIN,RING+RING_BYTES):
            require(not any(p.block(base,RING_MARGIN)),'guest memory next to the ring region is in use')

    def buffered(self):
        return self.p.read(RING+12)!=self.rx_head

    def set_epoch(self,epoch):
        self.p.write_words([(RING+0x14,epoch)])
        self.epoch=epoch

    def drain(self,service):
        p=self.p;i=self.i
        tx_head,tx_tail=p.words((RING,RING+4))
        require(tx_tail==self.tx_tail,'send ring tail changed by someone else')
        require((tx_head-tx_tail)&MASK<=RING_SLOTS,'send ring counters out of range')
        moved=False
        while tx_tail!=tx_head:
            slot=RING+RING_TX+(tx_tail%RING_SLOTS)*RING_SLOT
            n,epoch=p.words((slot,slot+4));require(n==SIZES[('tx',14)][0],'send ring slot size')
            service.ring_send(i,p.block(slot+64,n),epoch);service.count[i][14]+=1
            tx_tail=(tx_tail+1)&MASK;moved=True
        if moved:p.write_words([(RING+4,tx_tail)]);self.tx_tail=tx_tail

    def tick(self,service):
        self.drain(service)
        p=self.p;i=self.i
        rx_head,rx_tail=p.words((RING+8,RING+12))
        require(rx_head==self.rx_head,'receive ring head changed by someone else')
        require((rx_head-rx_tail)&MASK<=RING_SLOTS,'receive ring counters out of range')
        ctx=CONTEXTS['rx'][0]+MB_OFFSET;seq,ack=p.words((ctx,ctx+4))
        if seq!=ack:return  # a mailbox receive is waiting: it is answered first
        filled=False
        while (rx_head-rx_tail)&MASK<RING_SLOTS:
            item=service.ring_receive(i)
            if item is None:break
            epoch,handle,reply=item
            slot=RING+RING_RX+(rx_head%RING_SLOTS)*RING_SLOT
            words=[(slot+64+4*j,w) for j,(w,) in enumerate(struct.iter_unpack('<I',reply))]+[(slot+4,epoch),(slot+8,handle),(slot,len(reply))]
            p.write_words(words);service.count[i][13]+=1
            rx_head=(rx_head+1)&MASK;filled=True
        if filled:p.write_words([(RING+8,rx_head)]);self.rx_head=rx_head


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


def pair_nonblocking(peers):
    require(len(peers)==2 and peers[0].shim==peers[1].shim,'both cabinets need the same build')
    return NONBLOCKING_MARK in peers[0].shim


def run(peers,seconds,emit=print, *, scope="live cold-staged EE LIBNET substitute; modeled interface/addresses",
        linked_samples=None, join=None, rings_installed=False):
    """Serve a cold-staged pair, or attached cabinets joining during boot."""
    require(linked_samples is None or type(linked_samples) is int and 1<=linked_samples<=300,
            'invalid linked sample target')
    peers=list(peers)
    require(len(peers)==2 and any(p is not None for p in peers),'two cabinet slots required')
    require(join is not None or all(p is not None for p in peers),'incomplete owned pair')
    require(join is None or rings_installed,'attach requires preinstalled rings')
    first=next(p for p in peers if p is not None)
    require(all(p is None or p.shim==first.shim for p in peers),'both cabinets need the same build')
    nonblocking=NONBLOCKING_MARK in first.shim
    require(join is None or nonblocking,'attach requires nonblocking completion')
    service=Service(idle_receive_seconds=1.0 if join is not None else None);start=last=time.monotonic()
    samples=collections.deque(maxlen=120) if seconds is None else []
    consecutive=0;joined={i:start for i,p in enumerate(peers) if p is not None}
    def ring_for(i,peer):
        if not nonblocking:return None
        ring=Rings(peer,i)
        if rings_installed:ring.check()
        else:ring.install()
        return ring
    rings=[None if peer is None else ring_for(i,peer) for i,peer in enumerate(peers)]
    if nonblocking:service.attach_rings(rings)
    def step(i,peer):
        if rings[i] is not None:rings[i].tick(service)
        peer.tick(i,service)
    with ThreadPoolExecutor(2) as ex:
        while seconds is None or time.monotonic()-start<seconds:
            for i,peer in (join() if join is not None else ()):
                require(i in (0,1) and peers[i] is None,'cabinet already served or invalid role')
                require(peer.shim==first.shim,'both cabinets need the same build')
                ring=ring_for(i,peer)
                peers[i]=peer;rings[i]=ring;joined[i]=time.monotonic()
                if nonblocking:service.attach_rings(rings)
            fs=[ex.submit(step,i,peer) for i,peer in enumerate(peers) if peer is not None]
            for f in fs:f.result()
            if time.monotonic()-last>=1:
                for peer in peers:
                    if peer is not None:peer.guard()
                for ring in rings:
                    if ring is not None:ring.check()
                states=[None if peer is None else peer.state(allow_boot=True) for peer in peers]
                require(all(s is not None or time.monotonic()-joined[i]<15 for i,s in enumerate(states) if peers[i] is not None),
                        'native link object initialization timed out')
                sample=dict(seconds=round(time.monotonic()-start,3),states=states,sent=service.provider.sent.copy(),received=service.provider.received.copy())
                samples.append(sample);emit(json.dumps(sample),flush=True);last=time.monotonic()
                consecutive=consecutive+1 if linked_sample(sample) else 0
                if linked_samples is not None and consecutive>=linked_samples:break
            time.sleep(.0005)
    summary=dict(scope=scope,samples=list(samples),
                 sent=service.provider.sent,received=service.provider.received,dropped_before_open=service.provider.dropped_before_open,
                 rpc_counts=[dict(c) for c in service.count],rx_timeouts=service.rx_timeouts,ring_yields=service.ring_yields,stale_ring_sends=service.stale_ring_sends,native_packet_types=[dict(c) for c in service.control],
                 bootstrap=service.boot,final=[None if peer is None else peer.state(allow_boot=True) if join is not None else peer.state() for peer in peers],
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
