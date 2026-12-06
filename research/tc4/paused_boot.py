"""Debugger-free, supervised Start Paused cold-boot research.

Only for fresh, caller-owned disposable VMs, started paused, with exclusive
control of frame-advance/resume. Stock PINE cannot certify the EE PC, an atomic
execution barrier or a reset epoch. Not normal hub admission, hot attach, or
an unattended installer. On any failure destroy both VMs; never retry writes.
"""
from dataclasses import dataclass
import time
from . import fileless_entry as entry


@dataclass(frozen=True)
class Sample:
    loaded: bool
    partial: bool
    cold: bool


class BootWindow:
    def __init__(self, client, pid, original):
        entry.require(len(original)==entry.END-entry.ENTRY,'original window length')
        self.client, self.pid, self.original = client, pid, original
        entry.require(client.info()==(entry.IDENTITY,1),'initial VM not paused')
        snapshot=client.connection_snapshot()
        generation=entry.process_identity(pid)
        entry.require(snapshot is not None and snapshot[1]==pid and generation is not None,
                      'wrong process owner')
        self.lease=(snapshot[0],generation)
        client.pin_connection(snapshot[0])
        self.at_window=False
        self.steps=0
        initial=self.sample()
        entry.require(initial.cold and not initial.loaded and not initial.partial,
                      'must observe unloaded cold boot, not an already loaded VM')

    def sample(self):
        c=self.client
        entry.check_lease(c,self.pid,self.lease)
        entry.require(c.info()==(entry.IDENTITY,1),'frame boundary not paused')
        anchors=c.words(entry.ANCHORS)==entry.ANCHOR_WORDS
        code=c.block(entry.ENTRY,len(self.original))==self.original
        cold=not any(c.words(entry.COLD_WORDS))
        entry.check_lease(c,self.pid,self.lease)
        entry.require(c.info()==(entry.IDENTITY,1),'VM resumed during observation')
        return Sample(anchors and code,anchors!=code,cold)

    def advance_until_loaded(self, step, *, max_steps=60, settle=.18, pause_timeout=2.,
                             sleep=time.sleep, clock=time.monotonic, emit=lambda **kw:None):
        """step must issue exactly one ordinary frame-advance request, not resume.

        An observed pause is not proof a step occurred; the bound is requests,
        not executed frames. A stable matching loaded sample ends advancement.
        """
        entry.require(not self.at_window and self.steps==0,'window search already used')
        entry.require(1<=max_steps<=120 and settle>0 and pause_timeout>0,'invalid bounds')
        for _ in range(max_steps):
            before=self.sample()
            entry.require(before.cold and not before.loaded and not before.partial,
                          'unexpected state before frame advance')
            step();self.steps+=1;sleep(settle)
            deadline=clock()+pause_timeout
            while True:
                entry.check_lease(self.client,self.pid,self.lease)
                identity,status=self.client.info()
                entry.require(identity==entry.IDENTITY and status in (0,1),'game or VM changed')
                if status==1:break
                entry.require(clock()<deadline,'frame advance did not pause')
                sleep(.01)
            sample=self.sample()
            emit(step=self.steps,loaded=sample.loaded,partial=sample.partial,cold=sample.cold)
            entry.require(sample.cold and not sample.partial,'missed cold installation window')
            if sample.loaded:
                sleep(settle)
                entry.require(self.sample()==sample,'cold window changed')
                self.at_window=True
                return self.steps
        raise RuntimeError('no cold installation window within step bound')


def install_pair(windows,shim):
    """Both caller-owned frame-step searches must succeed before any write."""
    entry.require(len(windows)==2 and all(w.at_window for w in windows),
                  'both cold windows required')
    a,b=windows
    entry.require(a.original==b.original,'different original code')
    for w in windows:
        entry.require(w.sample()==Sample(True,False,True),'cold window changed')
    return entry.install_with_leases([w.client for w in windows],[w.pid for w in windows],
                                     [w.lease for w in windows],a.original,shim)
