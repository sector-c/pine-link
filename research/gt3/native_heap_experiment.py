"""Experimental paused GT3 US 1.10 native heap metadata transaction.

NOT normal memalign/free: a host-side structural equivalent on a disposable,
PAUSED emulator. Never run in production. The simple candidate requires a
free-list HEAD block ending at heap end, an alignment gap >=32 bytes, and
correct neighboring Rep links. Refuses to write on any other heap shape.

This solves *only* an initial native-heap ownership experiment without an
unowned executable bootstrap. It does NOT prove safe guest execution,
recompiler coherence, stop/reentry, or eventual free after resumed gameplay.
"""
from dataclasses import dataclass
from research.gt3.hook_transaction import IDENTITY

OBJECT=0x004A9EC0
MIN_HEAP=0x004B2C10
END_HEAP=0x01F00000
VTABLE=0x00346098
FLAG=0xffffffff
REQUEST=0x8000
ALIGN=64

class HeapRejected(RuntimeError):pass

@dataclass(frozen=True)
class HeapPlan:
    base:int
    header:int
    tail:int
    original:dict
    replacements:dict
    def summary(self):
        return {'base':hex(self.base),'bytes':REQUEST,'header':hex(self.header),
                'tail':hex(self.tail),'writes':len(self.replacements),
                'scope':'paused structural trial, not game memalign, not production'}


def _paused(p):
    if p.info() != (IDENTITY,1):raise HeapRejected('requires paused original GT3 US 1.10')


def _w(p,a):
    if a%4 or a<0x100000 or a>=END_HEAP:raise HeapRejected('bad heap address')
    data=p.words((a,))
    if len(data)!=1:raise HeapRejected('short heap read')
    return data[0]


def prepare(p):
    _paused(p)
    fields=tuple(p.words(tuple(OBJECT+i*4 for i in range(6))))
    if fields!=(MIN_HEAP,END_HEAP,MIN_HEAP,fields[3],0,VTABLE):
        raise HeapRejected('unexpected native allocator object')
    rep=fields[3]
    if not MIN_HEAP<=rep<END_HEAP-REQUEST-96 or rep%16:
        raise HeapRejected('free list head out of range')
    prev,next_,pf,nf=p.words((rep,rep+4,rep+8,rep+12))
    if next_ != END_HEAP or pf != 0 or nf==0 or nf%16:
        raise HeapRejected('free head must be a terminal free block with a successor')
    gap=((rep+16+63)&~63)-(rep+16)
    if gap not in (32,48):
        raise HeapRejected('require safe split-before-alignment, no sliding header')
    moved=rep+gap
    payload=moved+16
    need=REQUEST+16
    tail=moved+need
    if payload%64 or tail+32>=END_HEAP or tail%16:
        raise HeapRejected('invalid native allocator split geometry')
    # Predecessor must point at original candidate; free-list successor
    # must point backwards to the candidate. Reject a torn snapshot.
    if prev and (prev>=rep or _w(p,prev+4)!=rep):
        raise HeapRejected('invalid predecessor chain')
    if not MIN_HEAP<=nf<END_HEAP or _w(p,nf+8)!=rep:
        raise HeapRejected('invalid native free list neighbor')
    edits={
       OBJECT+12:tail,
       rep+4:moved,
       rep+8:tail,
       moved:rep,
       moved+4:tail,
       moved+8:FLAG,
       moved+12:FLAG,
       tail:moved,
       tail+4:END_HEAP,
       tail+8:0,
       tail+12:rep,
    }
    original={a:_w(p,a) for a in edits}
    # Two stable samples while paused, covering original complete neighboring
    # headers and allocator object. No interpreter thread may still execute.
    if tuple(p.words(tuple(edits)))!=tuple(original.values()) or p.info()!=(IDENTITY,1):
        raise HeapRejected('unstable free list snapshot')
    return HeapPlan(payload,moved,tail,original,edits)


def apply(p,plan,*,disposable_confirmed=False):
    if disposable_confirmed is not True:raise HeapRejected('explicit disposable confirmation required')
    _paused(p)
    if tuple(p.words(tuple(plan.original)))!=tuple(plan.original.values()):
        raise HeapRejected('original heap metadata changed before commit')
    try:
        p.write_words(list(plan.replacements.items()))
    except BaseException as exc:
        raise HeapRejected('uncertain heap write: keep VM paused or terminate') from exc
    if tuple(p.words(tuple(plan.replacements)))!=tuple(plan.replacements.values()):
        raise HeapRejected('heap transaction readback mismatch, do not resume')
    _paused(p)


def restore_without_resume(p,plan):
    """ONLY when caller has NEVER resumed the VM or used the allocated block.

    A paused status snapshot does not prove continuous pause since allocation.
    Never use this to release an arena after any live call-through.
    """
    _paused(p)
    if tuple(p.words(tuple(plan.replacements)))!=tuple(plan.replacements.values()):
        raise HeapRejected('heap changed; cannot restore original snapshot')
    try:
        p.write_words(list(reversed(tuple(plan.original.items()))))
    except BaseException as exc:
        raise HeapRejected('uncertain heap restoration, terminate VM') from exc
    if tuple(p.words(tuple(plan.original)))!=tuple(plan.original.values()):
        raise HeapRejected('heap restoration unverified')
    _paused(p)
