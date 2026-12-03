"""Research-only, *fileless* native-allocator GT3 cohort staging/relay.

This is an explicit multi-phase API for disposable stock Linux PCSX2 guests.
No ISO copy, boot patch file or paused emulator is used. It does not simulate
or automate controller navigation and MUST NOT be enabled from normal startup.
The host owns the exact child PIDs. On any uncertain live write, terminate
owned guests; NEVER attempt to hot-free/restore the adapter or retry writes.

Flow:
  install_unarmed_gate(...) -> ordinary first i.LINK selection ->
  upload_native_payloads(...) -> FilelessDynamicHost.attach() ->
  FilelessDynamicHost.arm() -> original next i.LINK -> host.poll().

No component can guarantee an asynchronous user's input is blocked while
staging; the runner must exclusively own input for every disposable guest.
"""
from dataclasses import dataclass
import hashlib
import socket
import struct
import time

from engines.ee_rpc_relay import RpcBus

from research.gt3.fileless_dynamic_guest import build_dynamic_guest
from research.gt3.fileless_late_gate_stack_abi import compile_gate, POINTER, READY_POINTER
from research.gt3.late_allocator_relocation import HEAP_END,HEAP_START,SIZE
from research.gt3.full_resident_host import MemoryPeer,_LateWorkerHost
from research.gt3.disposable_supervisor import DisposableGt3Supervisor
from research.gt3.hook_transaction import IDENTITY
from research.gt3.mailbox_host import MailboxLayout


class FilelessRejected(RuntimeError):
    pass


def owner_check(peer, process, *, allow_paused=False):
    """Process/socket ownership plus identity. Returns the PINE VM status.

    allow_paused accepts a user-paused VM (status 1) for the live poll loop;
    staging, upload and arm still require a running VM (status 0).
    """
    if (process.poll() is not None or not hasattr(process,'pid') or
            type(process.pid) is not int or not hasattr(socket,'SO_PEERCRED')):
        raise FilelessRejected('requires running owned Linux PCSX2 process')
    sock=peer.sock
    if sock.family!=socket.AF_UNIX:
        raise FilelessRejected('requires private owned PINE Unix socket')
    pid,uid,gid=struct.unpack('3i',sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
    if pid!=process.pid:
        raise FilelessRejected('PINE socket is not owned by launched process')
    identity, status = peer.info()
    if identity != IDENTITY or status not in ((0, 1) if allow_paused else (0,)):
        raise FilelessRejected('wrong original running GT3 USA v1.10 guest')
    return status


def words(peer, addresses):
    addresses=tuple(addresses)
    result=tuple(peer.words(addresses))
    if len(result)!=len(addresses):
        raise FilelessRejected('short PINE memory snapshot')
    return result


def assert_owners(peers, processes, owner=owner_check):
    peers,procs=tuple(peers),tuple(processes)
    if (not 2<=len(peers)<=8 or len(peers)!=len(procs) or
            len({id(p) for p in peers})!=len(peers) or
            len({id(p) for p in procs})!=len(peers)):
        raise FilelessRejected('2..8 distinct explicitly owned guest/process pairs required')
    for p,pr in zip(peers,procs):owner(p,pr)
    return peers,procs


def _gate_words(gate):
    fixed={}
    for address,code in gate['spans']:
        for off,(value,) in enumerate(struct.iter_unpack('<I',code)):
            fixed[address+4*off]=value
    return fixed


def original_driver_idle(peer):
    status=words(peer,(0x00352CB4,0x00352CB8,0x00352CC0,0x004AB238,0x004AB23C))
    if status[0]!=0 or not status[1] or any(status[i]!=0 for i in (2,3,4)):
        raise FilelessRejected('original GT3 network driver was not idle')
    return status


def install_unarmed_gate(peers, processes, *, explicitly_disposable=False,
                         owner=owner_check, sleep=time.sleep):
    """Write 3 exact CORE padding spans, then original single i.LINK JAL.

    Caller must own GUI input and dispose every guest after ANY failure.
    Cannot be used on a guest that already entered a linked session.
    """
    if explicitly_disposable is not True:
        raise FilelessRejected('explicit disposable VM authorization required')
    peers,procs=assert_owners(peers,processes,owner)
    gate=compile_gate()
    fixed={0x003531C8:HEAP_START,0x003531D0:0x004B2C0C,
           0x001152CC:gate['dispatch_original'],0x001152D0:0x0200202D,
           0x00102AC8:0x0C09B94C}
    for p in peers:
        fixed2={**fixed,**{a:0 for a in _gate_words(gate)}}
        if words(p,fixed2)!=tuple(fixed2.values()):
            raise FilelessRejected('original heap/dispatcher/CORE cave changed')
        original_driver_idle(p)
    sleep(0.2)
    for p in peers:
        if words(p,fixed)!=tuple(fixed.values()):
            raise FilelessRejected('original code changed during gate admission')
        original_driver_idle(p)
        for a,code in gate['spans']:
            if p.block(a,len(code))!=bytes(len(code)):
                raise FilelessRejected('original CORE cave occupied before any write')
    for p,pr in zip(peers,procs):
        owner(p,pr)
        for a,code in gate['spans']:
            p.write_words(tuple((a+4*i,w) for i,(w,) in enumerate(struct.iter_unpack('<I',code))))
            if p.block(a,len(code))!=code:
                raise FilelessRejected('gate upload readback failed')
    for p,pr in zip(peers,procs):
        owner(p,pr)
        if words(p,(0x001152CC,0x001152D0))!=(gate['dispatch_original'],0x0200202D):
            raise FilelessRejected('original dispatcher no longer available')
        p.write_words(((0x001152CC,gate['dispatch_jal']),))
        if words(p,(0x001152CC,0x001152D0))!=(gate['dispatch_jal'],0x0200202D):
            raise FilelessRejected('no-pnach gate redirect failed readback')
    return {'installed_on_owned_guests':len(peers), 'no_pnach':True,
            'native_allocation_complete':False,'production_ready':False}


def _verify_gate(peer,gate,pointer,ready):
    fixed=_gate_words(gate)
    fixed[POINTER]=pointer
    fixed[READY_POINTER]=ready
    fixed.update({0x001152CC:gate['dispatch_jal'],0x001152D0:0x0200202D,
                  0x003531C8:HEAP_START,0x003531D0:0x004B2C0C,
                  0x00102AC8:0x0C09B94C})
    if words(peer,fixed)!=tuple(fixed.values()):
        raise FilelessRejected('guest allocator gate, original CORE or ready state changed')


def _verify_native_pointer(peer, pointer):
    if (type(pointer) is not int or pointer%64 or
            not HEAP_START+16<=pointer or pointer+SIZE>HEAP_END):
        raise FilelessRejected('guest returned invalid native allocation address')
    prev,nxt,pf,nf=words(peer,(pointer-16,pointer-12,pointer-8,pointer-4))
    if (nxt< pointer+SIZE or nxt>HEAP_END or nxt%16 or
            pf!=0xffffffff or nf!=0xffffffff or
            not (prev==0 or HEAP_START<=prev<pointer-16)):
        raise FilelessRejected('guest 32KiB Rep not marked exclusively allocated')


def upload_native_payloads(peers,processes,*,explicitly_disposable=False,
                           owner=owner_check,sleep=time.sleep):
    """Upload BOTH dynamically relocated packages before ANY CORE gate arm.

    Only writes guest-owned allocator blocks, including per-guest READY words.
    The CORE ready pointers remain ZERO. This method returns packages for the
    exact current cohort; it does not begin an i.LINK transport session.
    """
    if explicitly_disposable is not True:
        raise FilelessRejected('explicit disposable VM authorization required')
    peers,procs=assert_owners(peers,processes,owner)
    gate=compile_gate()
    packages=[]
    signatures=[]
    for peer in peers:
        ptr=words(peer,(POINTER,))[0]
        _verify_native_pointer(peer,ptr)
        _verify_gate(peer,gate,ptr,0)
        sig=original_driver_idle(peer)
        pkg=build_dynamic_guest(ptr)
        checks=tuple(a for a,old,new in pkg['hooks'])
        if words(peer,checks)!=tuple(old for a,old,new in pkg['hooks']):
            raise FilelessRejected('original late hook sites changed before upload')
        if words(peer,(pkg['ready_address'],pkg['status_address']))!=(0,0):
            raise FilelessRejected('dynamic guest readiness/status already occupied')
        # No guarantee the global allocator returns zero-filled payload; only
        # owning a new 32KiB block authorizes overwriting that block.
        packages.append(pkg)
        signatures.append((ptr,sig))
    sleep(0.2)
    for i,(p,pr,pkg) in enumerate(zip(peers,procs,packages)):
        owner(p,pr)
        if words(p,(POINTER,))!=(signatures[i][0],):
            raise FilelessRejected('game-native allocation pointer changed before upload')
        _verify_native_pointer(p,pkg['native_pointer'])
        _verify_gate(p,gate,pkg['native_pointer'],0)
        if original_driver_idle(p)!=signatures[i][1]:
            raise FilelessRejected('original driver state changed during staging')
    for p,pr,pkg in zip(peers,procs,packages):
        owner(p,pr)
        code=pkg['code'];ptr=pkg['native_pointer']
        for off in range(0,len(code),400):
            block=code[off:off+400]
            p.write_words(tuple((ptr+off+4*i,w) for i,(w,) in enumerate(struct.iter_unpack('<I',block))))
            if p.block(ptr+off,len(block))!=block:
                raise FilelessRejected('guest-owned code upload readback failed')
        if p.block(ptr,len(code)) != code:
            raise FilelessRejected('dynamic payload changed after upload')
        if words(p,(pkg['status_address'],))!=(0,):
            raise FilelessRejected('transaction ran before arm')
        p.write_words(((pkg['ready_address'],pkg['installer']),))
        if words(p,(pkg['ready_address'],pkg['status_address']))!=(pkg['installer'],0):
            raise FilelessRejected('guest-owned READY staging failed')
        if words(p,(READY_POINTER,))!=(0,):
            raise FilelessRejected('CORE ready pointer armed prematurely')
    return tuple(packages)


class PausableClock:
    """Monotonic clock that stops while any owned guest is user-paused.

    RpcBus PFIS deadlines and the PFWE acknowledgement timer read this clock,
    so a pause no longer turns into FAILURE replies or a callback timeout.
    """
    def __init__(self, base=time.monotonic):
        self.base = base
        self.paused_at = None
        self.offset = 0.0

    def __call__(self):
        t = self.paused_at if self.paused_at is not None else self.base()
        return t - self.offset

    def set_paused(self, paused):
        if paused and self.paused_at is None:
            self.paused_at = self.base()
        elif not paused and self.paused_at is not None:
            self.offset += self.base() - self.paused_at
            self.paused_at = None


@dataclass(frozen=True)
class Guest:
    pine: object
    io: MemoryPeer
    process: object
    package: dict


class FilelessDynamicHost:
    """Owned dynamic-mailbox PFIM/PFIS/PFWE bridge, one-shot no hot-uninstall."""
    def __init__(self,peers,processes,packages,*,explicitly_disposable=False,
                 owner=owner_check,max_install_seconds=3,clock=time.monotonic,
                 full_verify_seconds=1.0):
        if explicitly_disposable is not True:
            raise FilelessRejected('explicit disposable VM authorization required')
        self.peers,self.procs=assert_owners(peers,processes,owner)
        packages=tuple(packages)
        if len(packages)!=len(self.peers) or len({p['native_pointer'] for p in packages})<1:
            raise FilelessRejected('missing per-guest native payloads')
        if not 0<max_install_seconds<=10:
            raise FilelessRejected('invalid bound on guest hook transaction')
        if type(full_verify_seconds) not in (int,float) or not 0<=full_verify_seconds<=5:
            raise FilelessRejected('invalid full verification interval')
        self.full_verify_seconds=full_verify_seconds
        self.last_full=[None]*len(self.peers)
        self.bus_clock=PausableClock(clock)
        self.paused_polls=0;self.cheap_verifies=0;self.full_verifies=0
        self.owner=owner;self.clock=clock;self.max_install_seconds=max_install_seconds
        self.gate=compile_gate()
        self.guests=tuple(Guest(p,MemoryPeer(p),pr,pkg)
                          for p,pr,pkg in zip(self.peers,self.procs,packages))
        bus=RpcBus(tuple(f'PINE{i+1:04d}'.encode() for i in range(len(self.guests))),
                   clock=self.bus_clock)
        self.mailbox=_LateWorkerHost(tuple(g.io for g in self.guests),bus=bus,
                          layouts=tuple(MailboxLayout(g.package['mailbox']) for g in self.guests))
        self.supervisor=DisposableGt3Supervisor(self,self.procs)
        self.stage='new';self.installed_seen=[False]*len(self.guests)
        self.installing_at=[None]*len(self.guests)
        self.polls=0;self.faulted=False

    def _verify(self,index,ready,*,allow_paused=False):
        g=self.guests[index];p=g.pine;pkg=g.package
        self._vm_status=(self.owner(p,g.process,allow_paused=True) if allow_paused
                         else self.owner(p,g.process))
        _verify_gate(p,self.gate,pkg['native_pointer'],ready)
        _verify_native_pointer(p,pkg['native_pointer'])
        if words(p,(pkg['ready_address'],))!=(pkg['installer'],):
            raise FilelessRejected('relocated guest entry was not staged')
        code=pkg['code']
        observed_code=p.block(pkg['native_pointer'],len(code))
        if observed_code!=code:
            first_diff=next((i for i,(a,b) in enumerate(zip(observed_code,code)) if a!=b),
                            min(len(observed_code),len(code)))
            raise FilelessRejected(
                f'relocated native MIPS payload differs at peer={index} offset={first_diff:#x}; '
                f'expected_len={len(code)} observed_len={len(observed_code)}')
        status=words(p,(pkg['status_address'],))[0]
        if status not in (0,1,2):
            raise FilelessRejected('unknown guest installation status')
        if self.installed_seen[index] and status!=2:
            raise FilelessRejected('native guest installation epoch regressed')
        if status==1:
            if self.installing_at[index] is None:self.installing_at[index]=self.clock()
            if self.clock()-self.installing_at[index]>self.max_install_seconds:
                raise FilelessRejected('guest installation stuck in partial write')
            return 1
        self.installing_at[index]=None
        hooks=pkg['hooks'];addresses=[h[0] for h in hooks]
        observed=words(p,addresses)
        expected=tuple(h[2] if status==2 else h[1] for h in hooks)
        if observed!=expected:
            after=words(p,(pkg['status_address'],))[0]
            if status==0 and after in (1,2):
                if after==1:
                    self.installing_at[index]=self.clock()
                    return 1
                status=after;observed=words(p,addresses)
                expected=tuple(h[2] for h in hooks)
            if observed!=expected:
                raise FilelessRejected(f'guest {index} installed hook inventory differs')
        after=words(p,(pkg['status_address'],))[0]
        if after!=status:
            if status==0 and after in (1,2):return 1
            raise FilelessRejected('guest hook status changed during inventory snapshot')
        if status==2:self.installed_seen[index]=True
        return status

    def attach(self):
        if self.stage!='new':raise FilelessRejected('host attaches only once')
        try:
            self.supervisor.check()
            states=tuple(self._verify(i,0) for i in range(len(self.guests)))
            if any(state!=0 for state in states):
                raise FilelessRejected('host must attach before native guest installation')
            for g in self.guests:
                original_driver_idle(g.pine)
                mb=g.package['mailbox']
                if words(g.pine,(mb,mb+0x500,mb+0xa00,mb+0xb00))!=(0,0,0,0):
                    raise FilelessRejected('dynamic mailbox not blank on host attach')
            self.stage='attached'
            return {'state':self.stage,'cohort_size':len(self.guests),'preinstalled_peers':0,
                    'gate_ready_before_attach':False,'production_ready':False}
        except BaseException:
            self.faulted=True;self.stage='faulted';raise

    def arm(self):
        if self.stage!='attached':raise FilelessRejected('must attach host before enabling gate')
        try:
            self.supervisor.check()
            if any(self._verify(i,0)!=0 for i in range(len(self.guests))):
                raise FilelessRejected('native guest installed before gate arm')
            # Every already-uploaded payload must be verified BEFORE arming ANY.
            for g in self.guests:
                if words(g.pine,(READY_POINTER,))!=(0,):
                    raise FilelessRejected('some guest was armed prematurely')
            for g in self.guests:
                self.owner(g.pine,g.process)
                g.pine.write_words(((READY_POINTER,g.package['installer']),))
                if words(g.pine,(READY_POINTER,))!=(g.package['installer'],):
                    raise FilelessRejected('CORE ready arm failed readback')
            self.stage='active'
            return {'state':self.stage,'armed':len(self.guests),
                    'no_pnach':True,'production_ready':False}
        except BaseException:
            self.faulted=True;self.stage='faulted';self.mailbox.retire();raise

    def _installed_words(self,index):
        g=self.guests[index];pkg=g.package
        fixed={POINTER:pkg['native_pointer'],READY_POINTER:pkg['installer'],
               0x001152CC:self.gate['dispatch_jal'],0x001152D0:0x0200202D,
               pkg['ready_address']:pkg['installer'],pkg['status_address']:2}
        fixed.update({h[0]:h[2] for h in pkg['hooks']})
        return fixed

    def _cheap_verify(self,index):
        """Between full checks: ownership, identity/VM status, and ONE batched
        read of the installed hook/gate/status words. Any mismatch falls back
        to the full _verify, which keeps every original fail-closed rule."""
        g=self.guests[index]
        status=self.owner(g.pine,g.process,allow_paused=True)
        fixed=self._installed_words(index)
        if words(g.pine,fixed)!=tuple(fixed.values()):
            return None, status
        self.cheap_verifies+=1
        return 2, status

    def poll(self):
        if self.stage!='active':raise FilelessRejected('not an armed fileless cohort')
        try:
            self.supervisor.check()
            now=self.clock();states=[];vm=[]
            for i,g in enumerate(self.guests):
                state=None
                if (self.installed_seen[i] and self.last_full[i] is not None
                        and now-self.last_full[i]<self.full_verify_seconds):
                    state,status=self._cheap_verify(i)
                if state is None:
                    state=self._verify(i,g.package['installer'],allow_paused=True)
                    status=self._vm_status
                    self.full_verifies+=1
                    if state==2:self.last_full[i]=now
                states.append(state);vm.append(status)
            states=tuple(states)
            paused=any(v==1 for v in vm)
            self.bus_clock.set_paused(paused)
            if paused:
                # A user pause is not corruption: hold all transport state,
                # publish nothing and let no host timer advance.
                self.paused_polls+=1
            elif 1 not in states:
                self.mailbox.step()
            self.polls+=1
            return {'states':states,'polls':self.polls,'rpc_requests':self.mailbox.submitted,
                    'rpc_completions':self.mailbox.completed,'callbacks':self.mailbox.callbacks,
                    'workers_ready':tuple(self.mailbox.ready.values()),
                    'paused':paused,'paused_polls':self.paused_polls,
                    'sample_retries':self.mailbox.sample_retries,
                    'traffic':self.mailbox.traffic_snapshot()}
        except BaseException:
            self.stage='faulted';self.faulted=True;self.mailbox.retire();raise

    def close_after_all_guest_processes_exit(self,*,verified_all_exited=False):
        if (verified_all_exited is not True or
                any(p.poll() is None for p in self.procs)):
            raise FilelessRejected('cannot detach from live original hooked guests')
        self.mailbox.retire();self.stage='closed'

    def dispose(self):
        return self.supervisor.dispose()
