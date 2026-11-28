"""EXPERIMENTAL disposable, PAUSED GT3 1.10 host heap reservation.

Emulates a narrow structural allocator split. NOT memalign, not production.
Do not undo after ANY guest execution or resume; an old snapshot is stale.
"""
from dataclasses import dataclass
from research.gt3.native_heap_experiment import (OBJECT, MIN_HEAP, END_HEAP, VTABLE,
    FLAG, REQUEST, ALIGN, HeapRejected, _paused, _w)

@dataclass(frozen=True)
class Candidate:
    base: int
    rep: int
    header: int
    tail: int
    original: dict
    replacements: dict
    scanned: int


def prepare_general(p, max_reps=512):
    _paused(p)
    fields = tuple(p.words(tuple(OBJECT+4*i for i in range(6))))
    if len(fields)!=6 or fields[:3]!=(MIN_HEAP,END_HEAP,MIN_HEAP) or fields[4:]!=(0,VTABLE):
        raise HeapRejected('unexpected original GT3 allocator object')
    ptr=fields[3]
    seen=set()
    previous_free=0
    for step in range(max_reps):
        if ptr==0:
            raise HeapRejected('no suitably aligned free native block found')
        if not MIN_HEAP<=ptr<END_HEAP or ptr%16 or ptr in seen:
            raise HeapRejected('corrupt or cyclic free list')
        seen.add(ptr)
        prev,next_,pf,nf = p.words((ptr,ptr+4,ptr+8,ptr+12))
        if pf!=previous_free or pf==FLAG or nf==FLAG or not ptr+16<next_<=END_HEAP or next_%16:
            raise HeapRejected('invalid free-list or address-chain links')
        if prev and (not MIN_HEAP<=prev<ptr or _w(p,prev+4)!=ptr):
            raise HeapRejected('previous address Rep not reciprocal')
        if next_!=END_HEAP and _w(p,next_)!=ptr:
            raise HeapRejected('next address Rep not reciprocal')
        if nf and (not MIN_HEAP<=nf<END_HEAP or nf%16 or _w(p,nf+8)!=ptr):
            raise HeapRejected('next free Rep not reciprocal')
        gap=((ptr+16+63)&~63)-(ptr+16)
        header=ptr+gap
        base=header+16
        tail=base+REQUEST
        if (gap in (0,16,32,48) and base%ALIGN==0 and tail+32<=next_ and
                tail%16==0 and tail+16<=END_HEAP):
            predecessor_link=OBJECT+12 if previous_free==0 else previous_free+12
            if _w(p,predecessor_link)!=ptr:
                raise HeapRejected('free-list predecessor not reciprocal')
            edits={predecessor_link:tail,
                   tail:header, tail+4:next_, tail+8:previous_free}
            if gap>=32:
                # GT3 alignRepStart splits an alignment gap into its own free
                # Rep. Free-list order: prev_free -> tail -> gap_rep -> nf.
                edits.update({ptr+4:header,ptr+8:tail,
                              header:ptr,header+4:tail,header+8:FLAG,
                              header+12:FLAG,tail+12:ptr})
            else:
                # Already aligned (gap=0): original Rep becomes allocated.
                # Small gap (16): GT3 slides the header up, absorbing slack
                # into the preceding block and relinking its successor.
                edits.update({header:prev,header+4:tail,
                              header+8:FLAG,header+12:FLAG,
                              tail+12:nf})
                if gap==16:
                    address_previous_link=prev+4 if prev else OBJECT+8
                    if _w(p,address_previous_link)!=ptr:
                        raise HeapRejected('small-gap predecessor not reciprocal')
                    edits[address_previous_link]=header
                if nf:
                    edits[nf+8]=tail
            if next_!=END_HEAP:
                edits[next_]=tail
            originals={a:_w(p,a) for a in edits}
            # Observe the exact same memory twice; no write while unpaused.
            if (tuple(p.words(tuple(edits)))!=tuple(originals.values()) or
                    tuple(p.words(tuple(OBJECT+4*i for i in range(6))))!=fields or
                    p.info()!=(('pbpx-95503','8aa991b0','1.10'),1)):
                raise HeapRejected('native heap snapshot not stable')
            return Candidate(base,ptr,header,tail,originals,edits,step+1)
        previous_free=ptr
        ptr=nf
    raise HeapRejected('free-list bound exceeded; no native allocation attempted')


def apply_general(p, candidate, *, disposable_confirmed=False):
    if disposable_confirmed is not True:
        raise HeapRejected('disposable guest authorization required')
    _paused(p)
    if tuple(p.words(tuple(candidate.original)))!=tuple(candidate.original.values()):
        raise HeapRejected('native metadata changed during preflight')
    try:
        p.write_words(list(candidate.replacements.items()))
    except BaseException as e:
        raise HeapRejected('partially written allocator; terminate disposable VM') from e
    if tuple(p.words(tuple(candidate.replacements)))!=tuple(candidate.replacements.values()):
        raise HeapRejected('native allocator writes not verified')
    _paused(p)


def restore_never_resumed(p, candidate):
    """Only safe if entire guest has NEVER run since apply_general."""
    _paused(p)
    if tuple(p.words(tuple(candidate.replacements)))!=tuple(candidate.replacements.values()):
        raise HeapRejected('allocator metadata changed; old snapshot unsafe')
    try:
        p.write_words(list(reversed(tuple(candidate.original.items()))))
    except BaseException as e:
        raise HeapRejected('allocator restore uncertain; terminate guest') from e
    if tuple(p.words(tuple(candidate.original)))!=tuple(candidate.original.values()):
        raise HeapRejected('allocator restore not verified; terminate guest')
    _paused(p)
