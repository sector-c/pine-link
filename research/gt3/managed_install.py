"""Managed, disposable GT3 USA 1.10 installation candidate (Linux research).

Explicit experimental managed mode. The caller owns and has paused two to
eight newly launched PCSX2 processes before any game enters i.LINK.
The allocated arenas stay resident until all processes exit. No hot restore,
free, resume, or automatic reattachment is attempted.
"""
import json
from pathlib import Path
import struct

from engines.ee_rpc_relay import NODES
from research.gt3.native_heap_general import apply_general
from research.gt3.full_resident_host import FullResidentHost
from research.gt3.disposable_supervisor import DisposableGt3Supervisor
from research.gt3.adapter_preparation import (
    InstallRejected, Prepared, build_late_guest, _paused, _original,
    _preflight, SIGNATURES, WATCHES, IDENTITY,
)


def _write_block(p,address,data):
    if address%4 or len(data)%4:
        raise InstallRejected('unaligned arena write')
    for off in range(0,len(data),512):
        _paused(p)
        part=data[off:off+512]
        p.write_words([(address+off+i,v[0]) for i,v in
                       zip(range(0,len(part),4),struct.iter_unpack('<I',part))])
        if p.block(address+off,len(part))!=part:
            raise InstallRejected('arena write failed readback')
    _paused(p)


class ManagedGt3Installation:
    """Own two to eight disposable Popen-style processes for one installation.

    The caller must establish endpoint/process ownership and continuous VM
    pause; PINE cannot prove either. On any uncertain installation or poll,
    terminate all managed processes rather than roll back live guest memory.
    """
    def __init__(self, peers, processes, *, explicitly_disposable=False,
                 builder=build_late_guest, stop_timeout=5):
        if explicitly_disposable is not True:
            raise InstallRejected('explicit disposable process ownership required')
        self.peers=tuple(peers)
        self.processes=tuple(processes)
        count = len(self.peers)
        if (not 2 <= count <= NODES or len(self.processes) != count
                or len({id(p) for p in self.peers}) != count
                or len({id(p) for p in self.processes}) != count):
            raise InstallRejected('2..8 distinct managed peer/process pairs required')
        endpoints = [p.endpoint for p in self.peers if getattr(p, 'endpoint', None) is not None]
        if len(set(endpoints)) != len(endpoints):
            raise InstallRejected('duplicate PINE endpoint')
        if any(not all(callable(getattr(p,n,None)) for n in ('poll','terminate','wait','kill'))
               for p in self.processes):
            raise InstallRejected('invalid process handles')
        if not 0<stop_timeout<=30:
            raise InstallRejected('invalid stop timeout')
        self.builder=builder
        self.timeout=stop_timeout
        self.host=None
        self.supervisor=None
        self.state='new'

    def _check_processes(self):
        if any(p.poll() is not None for p in self.processes):
            raise InstallRejected('managed emulator exited')

    def install(self):
        if self.state!='new':
            raise InstallRejected('installation is single use')
        self.state='installing'
        try:
            self._check_processes()
            stock=json.loads(Path(__file__).with_name('native-patch-plan.json').read_text())
            prepared=tuple(_preflight(p,stock,self.builder) for p in self.peers)
            # Validate every actual linked ELF and all hooks before first write.
            self.host=FullResidentHost(self.peers,tuple(x.elf for x in prepared),stock,
                        explicitly_disposable=True,worker_entry='late-pfim',
                        coalesce_observed_key=True,key_refresh_seconds=1.0)
            self.supervisor=DisposableGt3Supervisor(self.host,self.processes,
                                                    stop_timeout=self.timeout)
            for x in prepared:
                self._check_processes()
                for y in prepared:
                    _paused(y.pine)
                _original(x.pine,x.hooks)
                apply_general(x.pine,x.allocation,disposable_confirmed=True)
                base=x.allocation.base
                _write_block(x.pine,base,x.code)
                _write_block(x.pine,base+0x1000,bytes(0x7000))
                _original(x.pine,x.hooks)
                x.pine.write_words(tuple((a,new) for a,old,new in x.hooks))
                _paused(x.pine)
                addresses=tuple(a for a,_,_ in x.hooks)
                expected=tuple(new for _,_,new in x.hooks)
                if x.pine.words(addresses)!=expected or x.pine.words(addresses)!=expected:
                    raise InstallRejected('fourteen-site readback failed')
            self.host.attach_while_paused()
            self.state='resident'
            return self.host.status()
        except BaseException:
            self.state='faulted'
            self.dispose()
            raise

    def poll(self):
        if self.state!='resident':
            raise InstallRejected('not a resident installation')
        try:
            self.supervisor.check()
            return self.host.poll()
        except BaseException:
            self.state='faulted'
            self.dispose()
            raise

    def dispose(self):
        """Only process-lifetime disposal; never write to guest memory here."""
        if self.state=='closed':
            return
        if self.supervisor is None:
            # Preflight may fail before any host exists; still own all VMs.
            class NoHost:
                def close_after_all_guest_processes_exit(self,*,verified_all_exited):
                    if verified_all_exited is not True:
                        raise InstallRejected('guest disposal unverified')
            self.supervisor=DisposableGt3Supervisor(NoHost(),self.processes,
                                                    stop_timeout=self.timeout)
        try:
            result=self.supervisor.dispose()
        except BaseException:
            self.state='faulted'
            raise
        self.state='closed'
        return result
