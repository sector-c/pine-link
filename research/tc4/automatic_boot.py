"""Supervised, debugger-free timing coordinator for an owned TC4 pair.

The caller must exclusively own emulator lifetimes and ordinary pause controls.
This is not proof of an arbitrary paused PC, nor normal hub admission. The
same two PINE leases span observation, installation, resume and relay.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json
import time
from . import fileless_entry as entry, paused_boot as boot


@dataclass(frozen=True)
class Cabinet:
    client: object
    pid: int
    step: object
    resume: object
    dispose: object


def run_pair(cabinets, original, shim, seconds, *, emit=print, max_steps=60,
             settle=.18, pause_timeout=2., resume_timeout=10.,
             clock=time.monotonic, linked_samples=None):
    """One-shot pair coordinator; caller supplies bounded owner-only controls.

    Dispose BOTH children on every exit, even if admission or resume fails.
    No failed operation is replayed. Never resume a partially installed pair.
    The callbacks must act on distinct, freshly launched disposable VMs.
    """
    cabinets = tuple(cabinets)
    start = clock()
    phase = 'admission'
    primary = None
    def event(name, **fields):
        emit(json.dumps(dict(event=name, elapsed=round(clock()-start, 6),
                             **fields)), flush=True)
    def both(function):
        # Drain both operations before any cleanup; no worker may outlive its VM.
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(function, i, c) for i,c in enumerate(cabinets)]
            return [future.result() for future in futures]
    try:
        entry.require(len(cabinets)==2 and len({c.pid for c in cabinets})==2 and
                      len({c.client.endpoint for c in cabinets})==2,
                      'distinct owned pair required')
        entry.require(1<=seconds<=1800 and 0<resume_timeout<=30,'invalid timing bounds')
        windows = both(lambda i,c: boot.BootWindow(c.client,c.pid,original))
        phase = 'window_search'
        event('unloaded_pair_verified')
        steps = both(lambda i,c: windows[i].advance_until_loaded(
            c.step,max_steps=max_steps,settle=settle,pause_timeout=pause_timeout,
            emit=lambda **kw:event('step',cabinet=i,**kw)))
        event('cold_pair_verified',steps=steps)
        phase = 'install'
        leases = boot.install_pair(windows,shim)
        event('ram_install_verified',bytes_per_vm=len(shim))
        phase = 'resume'
        # Recheck both installed windows immediately before issuing any resume.
        expected=shim+original[len(shim):]
        both(lambda i,c:entry.cold_check(c.client,c.pid,leases[i],expected))
        def resume(i,c):
            c.resume()
            event('resume_requested',cabinet=i)
        both(resume)
        clients=[c.client for c in cabinets];pids=[c.pid for c in cabinets]
        peers=entry.await_running(clients,pids,leases,shim,seconds=resume_timeout)
        # A shim request may already be waiting, but nothing can be completed
        # before our first provider starts. Refuse stale or adopted mailboxes.
        for peer in peers:
            for ctx,_ in entry.CONTEXTS.values():
                seq,ack=peer.p.words((ctx+entry.MB_OFFSET,ctx+entry.MB_OFFSET+4))
                entry.require(ack==0 and seq in (0,1),'not a fresh handoff')
        phase = 'relay'
        event('relay_handoff',steps=steps)
        result=entry.run(peers,seconds,emit=emit,scope='supervised automatic debugger-free cold boot; RAM-only EE LIBNET substitute',linked_samples=linked_samples)
        event('relay_complete')
        return result
    except BaseException as exc:
        primary=exc
        event('fault',phase=phase,error_type=type(exc).__name__,detail=str(exc))
        raise
    finally:
        errors=[]
        for c in cabinets:
            try:c.client.close()
            except Exception as exc:errors.append(str(exc))
        for c in cabinets:
            try:c.dispose()
            except Exception as exc:errors.append(str(exc))
        event('disposal',errors=errors)
        if errors and primary is None:raise RuntimeError('pair disposal failed: '+ '; '.join(errors))
