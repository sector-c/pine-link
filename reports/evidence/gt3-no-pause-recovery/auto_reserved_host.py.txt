"""Research-only GT3 PINE mailbox host for a guest-installed 13-site adapter.

Live GT3 revision / owner checks and existing mailbox transport, without
writing original EE instructions from the host. Requires two already ARMED,
privately launched, disposable stock PCSX2 game processes. Uses the existing
DA09-compatible original PFIM/PFIS/PFWE host model; does not certify a race,
recompiler coherency for all hooks or production attach/detach safety.
"""
from dataclasses import dataclass
import hashlib
import time

from research.gt3.automatic_guest_hook_transaction import (
    ADAPTER_BASE, HEAP_BASE, EARLY_BIND, READY_ADDR, STATUS_ADDR, build)
from research.gt3.permanent_core_gate_boot import GATE, gate_words, DISPATCH, jump
from research.gt3.full_resident_host import MemoryPeer, _LateWorkerHost
from research.gt3.disposable_supervisor import DisposableGt3Supervisor
from research.gt3.hook_transaction import IDENTITY
from research.gt3.mailbox_host import MailboxLayout


class AutoHostRejected(RuntimeError):
    pass


@dataclass(frozen=True)
class Guest:
    pine: object
    io: MemoryPeer
    process: object


class AutoReservedHost:
    """One-time owned cohort; every unknown runtime state terminates all guests."""
    def __init__(self, pine_peers, processes, *, explicitly_disposable=False,
                 package=None, max_install_seconds=3, clock=time.monotonic):
        if explicitly_disposable is not True:
            raise AutoHostRejected('explicit disposable process ownership required')
        ps=tuple(pine_peers)
        procs=tuple(processes)
        if not 2<=len(ps)<=8 or len(ps)!=len(procs) or len({id(p) for p in ps})!=len(ps):
            raise AutoHostRejected('two to eight distinct peer/process pairs required')
        if not 0 < max_install_seconds <= 10:
            raise ValueError('invalid bounded guest install interval')
        self.package=package if package is not None else build()
        self.guests=tuple(Guest(p,MemoryPeer(p),proc) for p,proc in zip(ps,procs))
        self.mailbox=_LateWorkerHost(tuple(g.io for g in self.guests),
                   layouts=tuple(MailboxLayout(ADAPTER_BASE+0x1000) for _ in self.guests))
        self.supervisor=DisposableGt3Supervisor(self,procs)
        self.max_install_seconds=max_install_seconds
        self.clock=clock
        self.installed_seen=[False]*len(ps)
        self.installing_at=[None]*len(ps)
        self.stage='new'
        self.faulted=False
        self.polls=0

    @staticmethod
    def _words(p,addresses):
        r=tuple(p.words(tuple(addresses)))
        if len(r)!=len(addresses):
            raise AutoHostRejected('short EE memory snapshot')
        return r

    def _verify_peer(self,index):
        g=self.guests[index]
        if g.process.poll() is not None:
            raise AutoHostRejected('owned emulator exited')
        if g.pine.info() != (IDENTITY,0):
            raise AutoHostRejected('wrong GT3 USA v1.10 running VM identity')
        p=g.pine
        signature={0x003531D0:0x004BAC3C,0x003531C8:HEAP_BASE,
                   DISPATCH:jump(3,DISPATCH,GATE),0x001152D0:0x0200202D,
                   EARLY_BIND:0x0C09B94C,
                   **{GATE+i*4:word for i,word in enumerate(gate_words())}}
        addrs=tuple(signature)
        if self._words(p,addrs)!=tuple(signature.values()):
            raise AutoHostRejected('boot CORE gate, heap, early bind or dispatch changed')
        if self._words(p,(READY_ADDR,))!=(self.package['installer'],):
            raise AutoHostRejected('guest ready pointer not our approved linked installer')
        code=self.package['code']
        if hashlib.sha256(p.block(ADAPTER_BASE,len(code))).digest()!=hashlib.sha256(code).digest():
            raise AutoHostRejected('resident MIPS adapter image mismatch')
        state=self._words(p,(STATUS_ADDR,))[0]
        if state not in (0,1,2):
            raise AutoHostRejected('installer preflight rejected or partial code-write faulted')
        if self.installed_seen[index] and state!=2:
            raise AutoHostRejected('installed native hooks disappeared')
        if state==1:
            if self.installing_at[index] is None:
                self.installing_at[index]=self.clock()
            if self.clock()-self.installing_at[index]>self.max_install_seconds:
                raise AutoHostRejected('guest hook transaction stuck in writing')
            return state
        self.installing_at[index]=None
        hooks=self.package['hooks']
        addresses=[a for a,_,_ in hooks]
        observed=self._words(p,addresses)
        expected=tuple(row[2] if state==2 else row[1] for row in hooks)
        if observed != expected:
            # The status and 13-site inventory are separate PINE reads.
            # An actual guest transaction can change status 0 -> 1 -> 2
            # between those reads. Never accept mixed inventory as complete;
            # require a fresh status + matching complete inventory.
            after=self._words(p,(STATUS_ADDR,))[0]
            if state==0 and after in (1,2):
                if after==1:
                    self.installing_at[index]=self.clock()
                    return 1
                observed=self._words(p,addresses)
                state=after
                expected=tuple(row[2] for row in hooks)
            if observed!=expected:
                mismatches=[{'address':f'0x{a:08x}','observed':f'0x{o:08x}',
                             'expected':f'0x{e:08x}'}
                            for (a,_,_),o,e in zip(hooks,observed,expected) if o!=e]
                raise AutoHostRejected(f'original/native 13-hook inventory differs: peer={index} status_before={state} status_after={after} mismatches={mismatches}')
        # A complete inventory sampled in the writing state cannot be
        # published as ready until the guest itself declares status 2.
        final_status=self._words(p,(STATUS_ADDR,))[0]
        if final_status != state:
            if state==0 and final_status in (1,2):
                return 1  # defer to the next poll, no mailbox publish
            raise AutoHostRejected('guest hook status changed while verifying inventory')
        if state==2:
            self.installed_seen[index]=True
        return state

    def attach(self):
        if self.stage!='new':
            raise AutoHostRejected('one-shot host attached twice')
        try:
            self.supervisor.check()
            states=tuple(self._verify_peer(i) for i in range(len(self.guests)))
            if any(state!=0 for state in states):
                raise AutoHostRejected('host must attach before any game enters i.LINK')
            for g in self.guests:
                # Same unconnected original driver state required by the
                # existing managed paused installer, but observed live.
                # Does not itself prove quiescence of every EE/IOP thread.
                state,driver,seq,count,mask=self._words(g.pine,(
                    0x00352CB4,0x00352CB8,0x00352CC0,0x004AB238,0x004AB23C))
                if state!=0 or driver==0 or seq!=0 or count!=0 or mask!=0:
                    raise AutoHostRejected('native GT3 driver already in a link session')
                mb=ADAPTER_BASE+0x1000
                if self._words(g.pine,(mb,mb+0x500,mb+0xa00,mb+0xb00))!=(0,0,0,0):
                    raise AutoHostRejected('mailbox was active before host startup')
            self.stage='active'
            return {'state':'active','preinstalled_peers':0,'cohort_size':len(self.guests)}
        except BaseException:
            self.faulted=True
            self.stage='faulted'
            raise

    def poll(self):
        if self.stage!='active':
            raise AutoHostRejected('not attached')
        try:
            self.supervisor.check()
            states=tuple(self._verify_peer(i) for i in range(len(self.guests)))
            # Each uninstalled guest has all-zero mailboxes, and the existing
            # _LateWorkerHost suppresses PFWE until both native workers ready.
            # Do not step while ANY guest is in the middle of mutating its
            # original code. A long partial transaction fails closed.
            if 1 not in states:
                self.mailbox.step()
            self.polls+=1
            return {'states':states,'polls':self.polls,'rpc_requests':self.mailbox.submitted,
                    'rpc_completions':self.mailbox.completed,'callbacks':self.mailbox.callbacks,
                    'workers_ready':tuple(self.mailbox.ready.values()),
                    'traffic':self.mailbox.traffic_snapshot()}
        except BaseException:
            self.faulted=True
            self.stage='faulted'
            self.mailbox.retire()
            raise

    def close_after_all_guest_processes_exit(self,*,verified_all_exited=False):
        if verified_all_exited is not True:
            raise AutoHostRejected('do not detach from live hooked GT3 guests')
        self.mailbox.retire()
        self.stage='closed'

    def dispose(self):
        return self.supervisor.dispose()
