"""Owner-supervised experimental Cobra RPC trial, not normal hub admission.

Only fresh, explicitly owned emulator processes with original game assets. Cold
observations are evidence of timing, not an authenticated instruction pointer.
Owned trials require pause controls and termination. The separate opt-in
attach flow hooks an identified running VM only during its cold startup window.
"""
from dataclasses import dataclass
import hashlib
import struct
import time

from arcade_profiles import EX, JP
from pathlib import Path

from research.cobra_host_contract import Request, CAP, Dispatcher, Service, require, pack, address

A=0x80000000
ORIGINAL={EX.id:'567f670849b8ed86256312b6ba842bfa60364fc939e406592488e11310171a59',
          JP.id:'8ec15728688558fa7dda432efd71320af953d07d3025c20f101e9fa6527b7757'}
SHIM={EX.id:'575e95450e3a38dc309848883ae8cfc5ab6f982750c01eb9573c3990b372c07a',
      JP.id:'6e44fb99a400c4f9b711af2c0874d5a80dc7e04d6c241fc65b94f2b0276c76fb'}
# Images are built from the shared LIBNET shim (research/libnet, tables
# games/cobra_ex.h and cobra_jp.h); the .hex files pin them.
# Blocking build: one blocking wait per request, signalled from a
# game timer-library alarm when the host ack lands (no per-poll churn).
BLOCKING_SHIM={EX.id:'2fb424feb1feb9786d24ee29058925bd40f9208610a05e47c313e3ff7bd01b33',
               JP.id:'c860cee3d44e217307bcff763c33e6d17769fbda2557fdad8a6c01bfd3d6ae06'}
FOOTPRINT=624  # original native RPC routine bytes replaced in RAM
# Non-blocking build + fast path: sends and buffered receives complete in
# the guest without waiting for the host (see research/libnet/*.S).
NONBLOCKING_SHIM={EX.id:'4ef867e7d7c0f9af7e967c36bd2741ae3e89fefaea8c84521c806da69446dd35',JP.id:'6b7ac55209557e681c7adb0d33ef392ac2f45d04a9bc79c793554706fb9d6f91'}
FAST_PATH={EX.id:'3b20051a005d5e7ac69cc6a3f424d332b754b65c55124b5774af2e6776aa56a0',JP.id:'652a81cd055b03d6f3ca3973c15f940bb482deed51c56ee6439a778281085194'}
RING=A+0x0c0000        # guest ring region (kernel/ELF gap, proven zero at install)
RING_BYTES=0xa400
RING_MARGIN=0x1000     # zero words checked on each side of the region
RING_SLOTS=8
RING_SLOT=0x880
RING_TX=0x1000
RING_RX=0x6000
RING_CODE=0x80


@dataclass(frozen=True)
class Layout:
    """Where a handoff build keeps its code and per-lane host records."""
    name: str
    code_bytes: int   # immutable region compared by every full guard
    record: int       # TX record offset from the routine start
    stride: int       # RX record = TX record + stride
    handler: int = 0  # alarm handler offset (blocking build only)
    fast: bool = False  # guest send/receive rings (non-blocking build)

    def image(self, shim, start):
        image=bytearray(shim.ljust(self.code_bytes,b'\0')+bytes(FOOTPRINT-self.code_bytes))
        if self.handler:
            for rec in (self.record,self.record+self.stride):
                # semaphore id -1 (not created yet), guest alarm handler address
                struct.pack_into('<iI',image,rec+28,-1,(start&0x1fffffff)+self.handler)
            # shared ee_sema_t {count, max_count, init_count, wait, attr, option}
            struct.pack_into('<6I',image,600,0,1,0,0,0,0)
        return bytes(image)


POLL=Layout('poll',488,488,64)
BLOCKING=Layout('blocking',528,528,36,handler=0x1cc)
NONBLOCKING=Layout('nonblocking',528,528,36,handler=0x1d4,fast=True)


def layout_for(profile, shim):
    digest=hashlib.sha256(shim).hexdigest()
    if len(shim)==460 and digest==SHIM[profile.id]:return POLL
    if len(shim)==512 and digest==BLOCKING_SHIM[profile.id]:return BLOCKING
    if len(shim)==520 and digest==NONBLOCKING_SHIM[profile.id]:return NONBLOCKING
    raise RuntimeError('unknown candidate build')


def fast_path(profile):
    raw=bytes.fromhex(Path(__file__).with_name(f'cobra_fast_path_{"ex" if profile is EX else "jp"}.hex').read_text(encoding='ascii'))
    require(len(raw)%4==0 and len(raw)<=RING_TX-RING_CODE and hashlib.sha256(raw).hexdigest()==FAST_PATH[profile.id],'fast path hash mismatch')
    return raw


def ring_image(profile,role):
    """Counters zero, the "no data" receive reply, then the fast-path code."""
    idle=(pack(-500,0)+address(1-role)+pack(8020)).ljust(64,b'\0')
    return bytes(0x40)+idle+fast_path(profile)


class Rings:
    """Host side of the guest send/receive rings of the non-blocking build."""
    def __init__(self,peer):
        self.peer=peer;self.p=peer.p;self.role=peer.role
        self.rx_record=peer.start+peer.layout.record+peer.layout.stride
        self.rx_head=0;self.tx_tail=0

    def buffered(self):
        return self.p.words((RING+12,))[0]!=self.rx_head

    def tick(self,service):
        tx_head,tx_tail,rx_head,rx_tail=self.p.words(tuple(RING+i for i in range(0,16,4)))
        require(tx_tail==self.tx_tail and rx_head==self.rx_head,'ring counters changed by someone else')
        require((tx_head-tx_tail)&0xffffffff<=RING_SLOTS and (rx_head-rx_tail)&0xffffffff<=RING_SLOTS,'ring counters out of range')
        moved=0
        while tx_tail!=tx_head:
            slot=RING+RING_TX+(tx_tail%RING_SLOTS)*RING_SLOT
            n=self.p.read(slot);require(64<=n<=CAP and n%64==0,'send ring slot size')
            service.ring_send(self.role,self.p.block(slot+64,n))
            tx_tail=(tx_tail+1)&0xffffffff;moved+=1
        if moved:self.p.write_words([(RING+4,tx_tail)]);self.tx_tail=tx_tail
        # Never buffer past a receive already waiting in the mailbox: the
        # dispatcher answers that one from the queue, in order.
        seq,ack=self.p.words((self.rx_record,self.rx_record+4))
        if seq!=ack:return moved
        filled=0
        while (rx_head-rx_tail)&0xffffffff<RING_SLOTS:
            reply=service.ring_receive(self.role)
            if reply is None:break
            slot=RING+RING_RX+(rx_head%RING_SLOTS)*RING_SLOT
            words=[(slot+64+4*i,w) for i,(w,) in enumerate(struct.iter_unpack('<I',reply))]+[(slot,len(reply))]
            for i in range(0,len(words),1000):self.p.write_words(words[i:i+1000])
            rx_head=(rx_head+1)&0xffffffff;filled+=1
        if filled:self.p.write_words([(RING+8,rx_head)]);self.rx_head=rx_head
        return moved+filled


@dataclass(frozen=True)
class OwnedCabinet:
    client: object
    pid: int
    profile: object
    role: int
    check_owner: object
    toggle: object
    dispose: object


class AttachFailed(RuntimeError):
    """A hard reset of that game is the fix. code: 1 missed startup,
    2 hook did not verify, 3 ring area not empty."""
    def __init__(self,code,detail):
        super().__init__(detail);self.code=code


class Peer:
    def __init__(self,cabinet,shim,attach=False):
        self.c=cabinet;self.p=cabinet.client;self.profile=cabinet.profile;self.role=cabinet.role
        require(self.profile is EX or self.profile is JP,'known original revision required')
        require(type(self.role) is int and self.role in (0,1),'role required')
        self.layout=layout_for(self.profile,shim)
        self.start=A+(0x259a98 if self.profile is EX else 0x259c18)
        self.image=self.layout.image(shim,self.start);self.immutable=self.image[:self.layout.code_bytes]
        self.ring=ring_image(self.profile,self.role) if self.layout.fast else None
        d=self.profile.data_delta
        self.contexts={k:A+a+d for k,a in [('tx',0xc73080),('rx',0xc73900)]}
        self.cold_words=tuple(A+a+d for b in (0xc50fc0,0xc73080,0xc73900) for a in range(b,b+64,4))+(A+0x4873fc+d,)
        self.anchors=tuple(A+a for a,_ in self.profile.signatures)
        self.anchor_values=tuple(w for _,w in self.profile.signatures)
        self.installed=False
        self.last_full_guard=None
        cabinet.check_owner()
        identity,status=self.p.info();require(identity[0]==self.profile.serial and status==(0 if attach else 1),'running attach or fresh initially paused Cobra required')
        snapshot=self.p.connection_snapshot()
        require(snapshot is not None and snapshot[1]==cabinet.pid,'wrong owned PINE process')
        self.epoch=snapshot[0];self.p.pin_connection(self.epoch);self.lease()
        if not attach:self.initial_unloaded()

    def lease(self):
        self.c.check_owner()
        require(self.p.connection_is_pinned(self.epoch) and self.p.connection_snapshot()==(self.epoch,self.c.pid),'lost owned PINE lease')

    def status(self):
        self.lease();identity,status=self.p.info()
        require(identity[0]==self.profile.serial and status in (0,1),
                f'PCB{self.role+1}: VM identity/status changed (serial={identity[0]!r}, status={status})')
        return status

    def inspect(self):
        status=self.status();anchors=self.p.words(self.anchors);code=self.p.block(self.start,624);ctx=self.p.words(self.cold_words)
        require(self.status()==status and self.p.words(self.anchors)==anchors and self.p.block(self.start,624)==code and self.p.words(self.cold_words)==ctx,'unstable cold observation')
        matched=anchors==self.anchor_values;exact=hashlib.sha256(code).hexdigest()==ORIGINAL[self.profile.id]
        return status,matched,exact,not any(ctx),code

    def initial_unloaded(self):
        status,matched,exact,cold,_=self.inspect()
        require(status==1 and not matched and not exact and cold,'not fresh unloaded paused startup')

    def seek(self,clock=time.monotonic,sleep=time.sleep):
        self.c.toggle();deadline=clock()+20
        while self.status()!=0:
            require(clock()<deadline,'resume did not take effect');sleep(.02)
        while clock()<deadline:
            # Avoid double full-buffer reads during asynchronous ELF loading.
            self.lease();anchors=self.p.words(self.anchors)
            if anchors==self.anchor_values:
                code=self.p.block(self.start,624)
                if hashlib.sha256(code).hexdigest()==ORIGINAL[self.profile.id]:
                    require(not any(self.p.words(self.cold_words)),'RPC initialization already began')
                    self.c.toggle();pause_deadline=min(deadline,clock()+2)
                    while self.status()!=1:
                        require(clock()<pause_deadline,'cold pause did not take effect');sleep(.01)
                    self.cold_check(False);sleep(.1);self.cold_check(False);return
            sleep(.015)
        raise RuntimeError('cold original code window not observed')

    def cold_check(self,installed):
        status,matched,exact,cold,code=self.inspect()
        require(status==1 and matched and cold and (code==self.image if installed else exact),'cold startup gate failed')

    def ring_unused(self):
        """The margins around the ring region are still all zero."""
        for base in (RING-RING_MARGIN,RING+RING_BYTES):
            require(not any(self.p.block(base,RING_MARGIN)),f'PCB{self.role+1}: guest memory next to the ring region is in use')

    def install(self):
        self.cold_check(False)
        if self.ring is not None:
            # The kernel/ELF gap must be untouched before anything is written.
            self.ring_unused()
            for base in range(RING,RING+RING_BYTES,0x1000):
                require(not any(self.p.block(base,min(0x1000,RING+RING_BYTES-base))),f'PCB{self.role+1}: ring region is not free')
            words=[(RING+4*i,w) for i,(w,) in enumerate(struct.iter_unpack('<I',self.ring))]
            for i in range(0,len(words),1000):self.p.write_words(words[i:i+1000])
            require(self.p.block(RING,len(self.ring))==self.ring,'ring region readback')
        self.p.write_words([(self.start+4*i,w) for i,(w,) in enumerate(struct.iter_unpack('<I',self.image))])
        self.cold_check(True);self.installed=True

    def install_running(self):
        """Install into a running game that has loaded its code but not yet
        started networking (attach flow, no pause). The image goes in before
        the game's first network call; afterwards the code, anchors and the
        untouched network state are checked again."""
        def check_original():
            if self.status()!=0:raise AttachFailed(2,f'PCB{self.role+1}: game is not running')
            anchors=self.p.words(self.anchors);code=self.p.block(self.start,624);ctx=self.p.words(self.cold_words)
            if anchors!=self.anchor_values or hashlib.sha256(code).hexdigest()!=ORIGINAL[self.profile.id]:
                raise AttachFailed(2,f'PCB{self.role+1}: game code is not the expected original')
            if any(ctx):raise AttachFailed(1,f'PCB{self.role+1}: game networking already started')
        check_original()
        if self.ring is not None:
            for base in (RING-RING_MARGIN,RING+RING_BYTES):
                if any(self.p.block(base,RING_MARGIN)):raise AttachFailed(3,f'PCB{self.role+1}: memory next to the ring area is in use')
            for base in range(RING,RING+RING_BYTES,0x1000):
                if any(self.p.block(base,min(0x1000,RING+RING_BYTES-base))):raise AttachFailed(3,f'PCB{self.role+1}: ring area is not empty')
            words=[(RING+4*i,w) for i,(w,) in enumerate(struct.iter_unpack('<I',self.ring))]
            for i in range(0,len(words),1000):self.p.write_words(words[i:i+1000])
            if self.p.block(RING,len(self.ring))!=self.ring:raise AttachFailed(2,f'PCB{self.role+1}: ring area readback failed')
        # Preparing the ring takes time on a running VM. Recheck before replacing code.
        check_original()
        self.p.write_words([(self.start+4*i,w) for i,(w,) in enumerate(struct.iter_unpack('<I',self.image))])
        if (self.status()!=0 or self.p.words(self.anchors)!=self.anchor_values or self.p.block(self.start,len(self.image))!=self.image
                or any(self.p.words(self.cold_words))):
            raise AttachFailed(2,f'PCB{self.role+1}: hook did not verify after install')
        self.installed=True

    def guard(self):
        require(self.installed,f'PCB{self.role+1}: native handoff not installed')
        status=self.status()
        require(status==0,f'PCB{self.role+1}: VM not running (status={status}; 0=running, 1=paused)')
        require(self.p.words(self.anchors)==self.anchor_values and self.p.block(self.start,len(self.immutable))==self.immutable,
                f'PCB{self.role+1}: installed code or original anchors changed')
        if self.ring is not None:
            require(self.p.block(RING+RING_CODE,len(self.ring)-RING_CODE)==self.ring[RING_CODE:],f'PCB{self.role+1}: fast-path code changed')
        self.last_full_guard=time.monotonic()

    def poll_guard(self):
        """Read-only polling: check the owned process and pinned epoch each pass.

        Refresh the complete identity/code check at most 100 ms apart during
        idle/pending reads. New requests and both write boundaries still use
        the full guard. The pinned transport cannot silently reconnect.
        """
        if self.last_full_guard is None or time.monotonic()-self.last_full_guard>=.1:
            self.guard()
        else:
            self.c.check_owner()
            require(self.p.connection_is_pinned(self.epoch),'lost pinned PINE lease')

    def state(self):
        # Extend the existing once-per-second read only. The original
        # continuous relay's LiveMap documents these counter/sequence words.
        # No inference of rendered-frame rate or atomic guest snapshot.
        self.guard();d=self.profile.data_delta
        offsets=(0xcf4e1c,0xc74190,0xc741a4,0xc741b0,0xc741b4,0xc741b8,
                 0xc741bc,0x75b970,0x75b974,0x75b97c,
                 0x75b980,0x75b978,0x75b9bc)
        if self.profile is EX:
            # Same local/peer record fields already observed by the EX relay.
            offsets+=(0x75e690,0x75e698,0x75e6a0,0x75e6b8,0x75e6c0,0x75e6c8)
        v=self.p.words(tuple(A+a+d for a in offsets))
        result=dict(role=v[0],ports=list(v[1:3]),handles=list(v[3:6]),
                    flags=v[6],mode=v[7],state=v[8],good=v[9],
                    game_link_counter=v[10]&65535,game_link_command=v[11],
                    native_sequence=dict(mismatches=v[12]&255,
                                         expected=(v[12]>>8)&255,ack=(v[12]>>16)&255))
        if self.profile is EX:
            signed=lambda x: x if x<0x80000000 else x-0x100000000
            result['coop_records']={
                'local':dict(phase=signed(v[13]),selection=v[14],status=signed(v[15])),
                'peer':dict(phase=signed(v[16]),selection=v[17],status=signed(v[18]))}
        return result


def receive_timeout_seconds(environ=None):
    """Native receive timeout the host applies when no datagram is queued.

    Cobra passes timeout 1000 and TC4 500; the unit was never established and
    the host used 1 s. On TC4, answering an empty receive with the native
    timeout after 0.5-2 ms (as a microsecond unit would) raised the linked
    frame rate from ~20 to ~32 FPS. PINE_COBRA_RX_TIMEOUT_MS overrides the
    1 s default for A/B tests, e.g. 1."""
    import os
    raw=(os.environ if environ is None else environ).get('PINE_COBRA_RX_TIMEOUT_MS')
    if raw is None:return 1.0
    ms=float(raw);require(0<ms<=5000,'PINE_COBRA_RX_TIMEOUT_MS must be 0 < ms <= 5000')
    return ms/1000


class Port:
    def __init__(self,peer,lane):
        self.peer=peer;self.p=peer.p;self.ctx=peer.contexts[lane];self.buf=self.ctx+64
        self.mb=peer.start+peer.layout.record+peer.layout.stride*(lane=='rx');self.lane=lane
    def guard(self):self.peer.guard()
    def poll_guard(self):self.peer.poll_guard()
    def record(self):
        addresses=(*range(self.mb,self.mb+28,4),self.ctx+16,self.ctx+48)
        if self.lane=='rx':addresses+=(A+self.peer.profile.selector,)
        values=self.p.words(addresses)
        row=Request(*values[:7])
        if row.seq!=row.ack:
            require(values[7:9]==(0x80001201,CAP),'wrong active native context')
            if self.lane=='rx':
                require(values[9]==self.peer.role,'unexpected native PCB role')
        return row
    def read(self,n):
        require(type(n) is int and 0<=n<=CAP and n%4==0,'payload read bounds');return self.p.block(self.buf,n) if n else b''
    def write(self,reply):
        require(0<len(reply)<=CAP and len(reply)%64==0,'payload write bounds')
        self.p.write_words([(self.buf+4*i,w) for i,(w,) in enumerate(struct.iter_unpack('<I',reply))])
    def complete(self,seq):
        self.p.write_words([(self.mb+20,0)])
        self.p.write_words([(self.mb+4,seq)])


class TimingWindow:
    """Bounded per-sample host timings; no per-packet console or disk writes."""
    def __init__(self):self.rows={}
    def add(self,key,seconds):
        row=self.rows.setdefault(key,[0,0.,0.])
        row[0]+=1;row[1]+=seconds;row[2]=max(row[2],seconds)
    def take(self):
        result={k:dict(count=n,mean_ms=round(total*1000/n,3),max_ms=round(peak*1000,3))
                for k,(n,total,peak) in self.rows.items()}
        self.rows.clear()
        return result


def _serve(peers,cabs,seconds,emit,readers,held,join=None):
    """Run the installed, running cabinets; held receives the dispatcher to retire.

    join (attach flow): called each pass, returns newly hooked peers to serve
    from then on, so a cabinet that boots first is not left waiting."""
    peers=list(peers);cabs=list(cabs)
    service=Service(receive_seconds=receive_timeout_seconds())
    rings={p.role:Rings(p) for p in peers if p.layout.fast}
    service.ring_buffered=lambda role:role in rings and rings[role].buffered()
    dispatcher=Dispatcher(service);held.append(dispatcher);ports=[(p,l,Port(p,l)) for l in ('tx','rx') for p in peers]
    started=time.monotonic();last=0;counts={};timings=TimingWindow();previous_pass=None
    while seconds is None or time.monotonic()-started<seconds:
        pass_start=time.monotonic()
        for p in (join() if join is not None else ()):
            peers.append(p);cabs.append(p.c);ports+=[(p,l,Port(p,l)) for l in ('tx','rx')]
            if p.layout.fast:rings[p.role]=Rings(p)
            ports.sort(key=lambda row:(row[1]!='tx',row[0].role))
        if previous_pass is not None:timings.add('poll_gap',pass_start-previous_pass)
        previous_pass=pass_start
        # Drain both send rings, then fill the receive rings, so a packet
        # reaches the peer's ring in the same pass.
        for ring in rings.values():
            ring_start=time.monotonic();ring.peer.poll_guard();ring.tick(service)
            timings.add(f'pcb{ring.role+1}_ring_tick',time.monotonic()-ring_start)
        # Service both sends before receives so a peer's packet need not
        # wait an additional scheduling pass. One PINE owner remains.
        for p,l,port in ports:
            key=(p.role,l);tick_start=time.monotonic()
            complete=dispatcher.tick(p.role,l,port)
            tick_end=time.monotonic()
            timings.add(f'pcb{p.role+1}_{l}_tick',tick_end-tick_start)
            if complete:
                ready,publish=dispatcher.completed_timing[key]
                timings.add(f'pcb{p.role+1}_{l}_observed_to_ack',ready+publish)
                timings.add(f'pcb{p.role+1}_{l}_observed_to_reply_ready',ready)
                timings.add(f'pcb{p.role+1}_{l}_reply_publication',publish)
                row=dispatcher.completed[key]
                k=f'{p.role}:{l}:{row.op}';counts[k]=counts.get(k,0)+1
                if row.op not in (13,14):emit({'event':'completed_rpc','role':p.role,'lane':l,'op':row.op,'send':row.send,'reply':row.reply})
        if readers is not None:
            reader_start=time.monotonic();readers.step()
            timings.add('reader_step',time.monotonic()-reader_start)
        now=time.monotonic();timings.add('loop_work',now-pass_start)
        if now-last>=1:
            last=now
            state_start=time.monotonic();states=[p.state() for p in peers]
            timings.add('state_snapshot',time.monotonic()-state_start)
            for ring in rings.values():ring.peer.ring_unused()
            emit(dict(event='sample',seconds=round(now-started,3),states=states,socket_phases=service.phase.copy(),sent=service.sent.copy(),received=service.received.copy(),receive_timeouts=service.receive_timeouts.copy(),ring_yields=service.ring_yields.copy(),queue_depths=[len(q) for q in service.queue],pending_requests=len(dispatcher.pending),timing=timings.take()))
        time.sleep(.001)
    result=dict(event='complete',states=[p.state() for p in peers],socket_phases=service.phase.copy(),sent=service.sent.copy(),received=service.received.copy(),dropped=service.dropped.copy(),receive_timeouts=service.receive_timeouts.copy(),ring_yields=service.ring_yields.copy(),rpc_counts=counts)
    if readers is not None:
        result['readers']=readers.summary()
        if join is None:
            require(len(result['readers'])==len(cabs) and all(r['handshake'] for r in result['readers']),'reader handshakes incomplete at trial end')
    emit(result);return result


def serve_attached(peers,seconds,emit,*,readers=None,join=None):
    """Serve cabinets hooked with install_running (no pause, no owned
    processes), adding the ones join() returns as they boot. Closes the PINE
    clients on exit, never the emulators."""
    held=[];served=list(peers)
    def grow():
        new=list(join()) if join is not None else []
        served.extend(new)
        if readers is not None and new:readers.add(new)
        return new
    try:
        if readers is not None:readers.start(served)
        return _serve(served[:],[p.c for p in served],seconds,emit,readers,held,join=grow)
    finally:
        try:
            for dispatcher in held:dispatcher.retire()
        finally:
            try:
                if readers is not None:readers.close()
            finally:
                for p in served:
                    try:p.c.client.close()
                    except Exception:pass


def run(cabinets,shim,seconds,emit,*,single=False,readers=None):
    """Owned trial; None means run until stopped. Dispose every child; never retry."""
    cabs=tuple(cabinets);peers=[];held=[]
    try:
        require(len(cabs)==(1 if single else 2) and len({c.pid for c in cabs})==len(cabs) and len({c.client.endpoint for c in cabs})==len(cabs),'fresh distinct owned cabinets required')
        require({c.role for c in cabs}==({0} if single else {0,1}) and len({c.profile.id for c in cabs})==1,'matching complementary roles required')
        require(seconds is None or 1<=seconds<=1800,'invalid trial duration')
        peers=[Peer(c,shim) for c in cabs]
        for p in peers:p.seek();emit({'event':'cold_window','role':p.role})
        for p in peers:p.cold_check(False)
        for p in peers:p.install();emit({'event':'installed','role':p.role})
        for p in peers:p.cold_check(True)
        if readers is not None:readers.start(peers)
        for p in peers:p.cold_check(True)
        for p in peers:p.c.toggle()
        deadline=time.monotonic()+5
        while not all(p.status()==0 for p in peers):
            require(time.monotonic()<deadline,'resume deadline');time.sleep(.02)
        return _serve(peers,cabs,seconds,emit,readers,held)
    finally:
        for dispatcher in held:dispatcher.retire()
        errors=[]
        if readers is not None:
            try:readers.close()
            except Exception as exc:errors.append(str(exc))
        for c in cabs:
            try:c.client.close()
            except Exception as exc:errors.append(str(exc))
        for c in cabs:
            try:c.dispose()
            except Exception as exc:errors.append(str(exc))
        emit({'event':'disposal','errors':errors})
        require(not errors,'owned cabinet disposal failed')
