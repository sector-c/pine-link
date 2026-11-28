"""Single-endpoint, original-game PFIM control proof host (research only).

It ONLY acknowledges two observed real GT3 USA 1.10 PFIM control shapes:
  selector 0x00000000, send 8 bytes, sync/no receive;
  selector 0x40000000, send 0 bytes, NOWAIT/no receive.
The host never changes the guest-owned slot state. It publishes a zero
result *before* the matching reply_id, and never retries an uncertain write.

This utility does NOT allocate native memory, load an adapter, install hooks,
connect two consoles, synthesize PFWE status, emulate arbitrary IOP services,
pause/resume the emulator, or authorize removing any native allocation.
Use only with an independently verified, disposable stock GT3 VM where the
relocated adapter is already owned, loaded, and explicitly connected to
audited real SIF call sites.
"""
import argparse
import json
from pathlib import Path
import time

from research.gt3.build_guest import Arena
from research.gt3.live_native_alloc import Pine

GT3=('pbpx-95503','8aa991b0','1.10')
HEAP_START=0x004B2C10
HEAP_END=0x01F00000
SHAPES={0:(8,0), 0x40000000:(0,0)}


class PfiFault(RuntimeError):
    pass


class RealPfimControlHost:
    def __init__(self, pine, arena, *, allow_disposable_writes=False,
                 generation_token=None):
        if allow_disposable_writes is not True:
            raise ValueError('explicit disposable write approval required')
        if not isinstance(arena,Arena):
            raise ValueError('expected native-owned EE Arena proposal')
        if generation_token is not None and (
                type(generation_token) is not int or
                not 0<generation_token<=0xFFFFFFFF):
            raise ValueError('invalid nonzero guest allocation generation')
        self.pine=pine
        self.arena=arena
        self.slot=arena.mailbox
        self.generation_token=generation_token
        self.faulted=False
        self.last_id=0
        self.accepted=[]

    def _identity_and_owner(self):
        if self.pine.info() != (GT3,0):
            raise PfiFault('wrong GT3 game identity or VM stopped')
        base=self.arena.base
        prev,end,marker0,marker1=self.pine.words(
            (base-16,base-12,base-8,base-4))
        if (not HEAP_START <= prev < base
                or not base+self.arena.size<=end<=HEAP_END
                or (marker0,marker1)!=(0xFFFFFFFF,0xFFFFFFFF)):
            raise PfiFault('GT3 guest native allocator ownership unverified')
        if self.generation_token is not None:
            observed=self.pine.words((self.slot+0xB18,))[0]
            if observed!=self.generation_token:
                raise PfiFault('guest allocation generation token mismatch')

    def poll_and_ack(self):
        """One nonblocking check; return request metadata or None.

        A completed NOWAIT control can legitimately remain in state=1 until
        the next guest call's automatic retirement. It must not be re-acked.
        """
        if self.faulted:
            raise PfiFault('host faulted; do not retry or resume automatically')
        try:
            self._identity_and_owner()
            header=self.pine.words(tuple(self.slot+4*i for i in range(8)))
            state,rid,selector,n,recv_n,old_result,reply_id,recv_pointer=header
            if state==0:
                return None
            if state!=1 or not 0<rid<0x80000000:
                raise PfiFault('unexpected or poisoned PFIM guest mailbox')
            if reply_id==rid:
                return None
            if reply_id!=0 or rid<=self.last_id:
                raise PfiFault('stale or mismatched PFIM reply identity')
            if selector not in SHAPES or (n,recv_n)!=SHAPES[selector]:
                raise PfiFault('unqualified real GT3 PFIM control selector or lengths')
            if recv_pointer!=0:
                raise PfiFault('unexpected PFIM receive pointer')
            payload=self.pine.words((self.slot+32,self.slot+36)) if n else ()
            if self.pine.words(tuple(self.slot+4*i for i in range(8)))!=header:
                raise PfiFault('torn PFIM request while sampling')
            # A PINE transport write can partially reach the guest. Latch
            # fault from this point onward; the host never replays a reply.
            self.last_id=rid
            self.pine.write_words(((self.slot+20,0),))
            if self.pine.words((self.slot,self.slot+4))!=(1,rid):
                raise PfiFault('PFIM slot changed before reply-id publication')
            self.pine.write_words(((self.slot+24,rid),))
            if self.pine.words((self.slot+24,))[0]!=rid:
                raise PfiFault('PFIM reply-id readback mismatched')
            reply={'request_id':rid,'selector':f'0x{selector:08x}',
                   'send_bytes':n,'receive_bytes':recv_n,
                   'send_payload':[f'0x{x:08x}' for x in payload],
                   'native_arena':hex(self.arena.base),
                   'guest_state_owned_by_host':False}
            self.accepted.append(reply)
            return reply
        except (OSError,EOFError,RuntimeError,ValueError,IndexError):
            self.faulted=True
            raise

    def run(self, *, seconds, limit=7, sleep=time.sleep, clock=time.monotonic):
        if not 0<seconds<=60 or type(limit) is not int or not 1<=limit<=64:
            raise ValueError('bounded timeout and 1..64 calls required')
        end=clock()+seconds
        while clock()<end and len(self.accepted)<limit:
            item=self.poll_and_ack()
            if item is None:
                sleep(0.02)
        # Reaching an observation count or wall-clock deadline is NOT a
        # quiescence handshake. A new real GT3 PFIM control can arrive
        # immediately after the bounded host stops; the abandoned synchronous
        # guest will time out and poison the mailbox (observed live in 28045).
        return {'observed':len(self.accepted),'requests':self.accepted,
                'completed_async_may_remain_busy':True,
                'guest_producer_quiesced':False,
                'safe_to_detach_host':False,
                'disposable_vm_must_be_terminated_if_host_stops':True,
                'native_free_allowed':False,'production_ready':False}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--socket',type=Path,required=True)
    p.add_argument('--base',type=lambda x:int(x,0),required=True)
    p.add_argument('--size',type=lambda x:int(x,0),default=0x8000)
    p.add_argument('--seconds',type=float,default=15)
    p.add_argument('--limit',type=int,default=7)
    p.add_argument('--allow-disposable-writes',action='store_true')
    a=p.parse_args(argv)
    if not a.allow_disposable_writes:
        p.error('explicit --allow-disposable-writes required')
    if not a.socket.is_socket():
        p.error('requires an existing local Unix PINE socket')
    try:
        arena=Arena(a.base,a.size)
        pine=Pine(a.socket)
        try:
            result=RealPfimControlHost(
                pine,arena,allow_disposable_writes=True).run(
                    seconds=a.seconds,limit=a.limit)
        finally:
            pine.close()
    except (OSError,EOFError,RuntimeError,ValueError) as exc:
        p.error(f'PFIM research session must be discarded after: {exc}')
    print(json.dumps(result,indent=2))
    # The CLI intentionally cannot certify a safe host detach or restore:
    # no supported native producer-quiescence handshake has been supplied.
    # Nonzero exit status prevents automation from treating a bounded
    # research sample as a cleanly ended multiplayer session.
    return 2 if not result['safe_to_detach_host'] else 0


if __name__=='__main__':
    raise SystemExit(main())
