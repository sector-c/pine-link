"""Owner-supervised experimental Cobra RPC trial, not normal hub admission.

Only fresh, explicitly owned emulator processes with original game assets. Cold
observations are evidence of timing, not an authenticated instruction pointer.
A caller must own pause controls and termination; never adopt a running VM.
"""
from dataclasses import dataclass
import hashlib
import struct
import time

from arcade_profiles import EX, JP
from research.cobra_host_contract import Request, CAP, Dispatcher, Service, require

A=0x80000000
ORIGINAL={EX.id:'567f670849b8ed86256312b6ba842bfa60364fc939e406592488e11310171a59',
          JP.id:'8ec15728688558fa7dda432efd71320af953d07d3025c20f101e9fa6527b7757'}
SHIM={EX.id:'575e95450e3a38dc309848883ae8cfc5ab6f982750c01eb9573c3990b372c07a',
      JP.id:'6e44fb99a400c4f9b711af2c0874d5a80dc7e04d6c241fc65b94f2b0276c76fb'}


@dataclass(frozen=True)
class OwnedCabinet:
    client: object
    pid: int
    profile: object
    role: int
    check_owner: object
    toggle: object
    dispose: object


class Peer:
    def __init__(self,cabinet,shim):
        self.c=cabinet;self.p=cabinet.client;self.profile=cabinet.profile;self.role=cabinet.role
        require(self.profile is EX or self.profile is JP,'known original revision required')
        require(type(self.role) is int and self.role in (0,1),'role required')
        require(len(shim)==460 and hashlib.sha256(shim).hexdigest()==SHIM[self.profile.id],'unknown candidate build')
        self.immutable=shim.ljust(488,b'\0');self.image=self.immutable+bytes(136)
        self.start=A+(0x259a98 if self.profile is EX else 0x259c18)
        d=self.profile.data_delta
        self.contexts={k:A+a+d for k,a in [('tx',0xc73080),('rx',0xc73900)]}
        self.cold_words=tuple(A+a+d for b in (0xc50fc0,0xc73080,0xc73900) for a in range(b,b+64,4))+(A+0x4873fc+d,)
        self.anchors=tuple(A+a for a,_ in self.profile.signatures)
        self.anchor_values=tuple(w for _,w in self.profile.signatures)
        self.installed=False
        cabinet.check_owner()
        identity,status=self.p.info();require(identity[0]==self.profile.serial and status==1,'fresh initially paused Cobra required')
        snapshot=self.p.connection_snapshot()
        require(snapshot is not None and snapshot[1]==cabinet.pid,'wrong owned PINE process')
        self.epoch=snapshot[0];self.p.pin_connection(self.epoch);self.lease()
        self.initial_unloaded()

    def lease(self):
        self.c.check_owner()
        require(self.p.connection_is_pinned(self.epoch) and self.p.connection_snapshot()==(self.epoch,self.c.pid),'lost owned PINE lease')

    def status(self):
        self.lease();identity,status=self.p.info();require(identity[0]==self.profile.serial and status in (0,1),'VM identity or status changed');return status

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

    def install(self):
        self.cold_check(False)
        self.p.write_words([(self.start+4*i,w) for i,(w,) in enumerate(struct.iter_unpack('<I',self.image))])
        self.cold_check(True);self.installed=True

    def guard(self):
        require(self.installed and self.status()==0,'installed running owned guest required')
        require(self.p.words(self.anchors)==self.anchor_values and self.p.block(self.start,488)==self.immutable,'installed code or original anchors changed')

    def state(self):
        self.guard();d=self.profile.data_delta
        v=self.p.words(tuple(A+a+d for a in (0xcf4e1c,0xc74190,0xc741a4,0xc741b0,0xc741b4,0xc741b8,0xc741bc,0x75b970,0x75b974,0x75b97c)))
        return dict(role=v[0],ports=list(v[1:3]),handles=list(v[3:6]),flags=v[6],mode=v[7],state=v[8],good=v[9])


class Port:
    def __init__(self,peer,lane):
        self.peer=peer;self.p=peer.p;self.ctx=peer.contexts[lane];self.buf=self.ctx+64
        self.mb=peer.start+488+64*(lane=='rx');self.lane=lane
    def guard(self):self.peer.guard()
    def record(self):
        row=Request(*self.p.words(range(self.mb,self.mb+28,4)))
        if row.seq!=row.ack:
            require(self.p.words((self.ctx+16,self.ctx+48))==(0x80001201,CAP),'wrong active native context')
            if self.lane=='rx':
                require(self.p.read(A+self.peer.profile.selector)==self.peer.role,'unexpected native PCB role')
        return row
    def read(self,n):
        require(type(n) is int and 0<=n<=CAP and n%4==0,'payload read bounds');return self.p.block(self.buf,n) if n else b''
    def write(self,reply):
        require(0<len(reply)<=CAP and len(reply)%64==0,'payload write bounds')
        self.p.write_words([(self.buf+4*i,w) for i,(w,) in enumerate(struct.iter_unpack('<I',reply))])
    def complete(self,seq):
        self.p.write_words([(self.mb+20,0)])
        self.p.write_words([(self.mb+4,seq)])


def run(cabinets,shim,seconds,emit,*,single=False,readers=None):
    """Owned trial; None means run until stopped. Dispose every child; never retry."""
    cabs=tuple(cabinets);peers=[];dispatcher=None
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
        service=Service();dispatcher=Dispatcher(service);ports=[(p,l,Port(p,l)) for p in peers for l in ('tx','rx')]
        started=time.monotonic();last=0;counts={}
        while seconds is None or time.monotonic()-started<seconds:
            if readers is not None:readers.step()
            for p,l,port in ports:
                key=(p.role,l)
                if dispatcher.tick(p.role,l,port):
                    row=dispatcher.completed[key]
                    k=f'{p.role}:{l}:{row.op}';counts[k]=counts.get(k,0)+1
                    if row.op not in (13,14):emit({'event':'completed_rpc','role':p.role,'lane':l,'op':row.op,'send':row.send,'reply':row.reply})
            now=time.monotonic()
            if now-last>=1:
                last=now;emit(dict(event='sample',seconds=round(now-started,3),states=[p.state() for p in peers],socket_phases=service.phase.copy(),sent=service.sent.copy(),received=service.received.copy()))
            time.sleep(.001)
        result=dict(event='complete',states=[p.state() for p in peers],socket_phases=service.phase.copy(),sent=service.sent.copy(),received=service.received.copy(),dropped=service.dropped.copy(),rpc_counts=counts)
        if readers is not None:
            result['readers']=readers.summary()
            require(len(result['readers'])==len(cabs) and all(r['handshake'] for r in result['readers']),'reader handshakes incomplete at trial end')
        emit(result);return result
    finally:
        if dispatcher is not None:dispatcher.retire()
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
