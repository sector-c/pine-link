"""Read-only validation of GT3 global allocator's address and free-list indexes.

Caller supplies read32(address). Sampling is non-atomic and is not proof of
ownership; it never performs EE memory writes.
"""
START=0x004B2C10
END=0x01F00000
OBJECT=0x004A9EC0
VPTR=0x00346098
ALLOCATED=0xFFFFFFFF

def inspect(read32, cap=20000):
    original=tuple(read32(OBJECT+4*i) for i in range(6))
    first,end,head,free_head,fit,vptr=original
    if (first,end,vptr)!=(START,END,VPTR):
        return {'initialized':False,'object':[hex(v) for v in original]}
    blocks,errors={},[]
    cursor,previous=head,0
    while START<=cursor<END and len(blocks)<cap:
        if cursor in blocks:
            errors.append('address-chain cycle');break
        block=tuple(read32(cursor+4*i) for i in range(4))
        p,nxt,pf,nf=block
        blocks[cursor]=block
        if p!=previous or nxt<=cursor or nxt>END or nxt&15:
            errors.append('address-chain invalid link');break
        cursor,previous=nxt,cursor
    if cursor!=END:errors.append('address chain did not reach arena end')
    expected_free,allocated=set(),set()
    for address,(_,_,pf,nf) in blocks.items():
        if pf==nf==ALLOCATED:
            allocated.add(address)
        elif pf!=ALLOCATED and nf!=ALLOCATED:
            expected_free.add(address)
        else:
            errors.append('mixed allocation markers')
    observed_free=set()
    cursor,previous=free_head,0
    while cursor and len(observed_free)<cap:
        if cursor in observed_free:
            errors.append('free-list cycle');break
        if cursor not in blocks:
            errors.append('free-list node absent from address chain');break
        observed_free.add(cursor)
        _,_,pf,nf=blocks[cursor]
        if pf!=previous or cursor in allocated:
            errors.append('free-list link/ownership mismatch');break
        previous,cursor=cursor,nf
    if cursor and len(observed_free)>=cap:errors.append('free-list traversal cap')
    if expected_free!=observed_free:errors.append('free-list membership mismatch')
    again=tuple(read32(OBJECT+4*i) for i in range(6))
    if original!=again:errors.append('allocator changed during polling')
    return {'initialized':True,'blocks':len(blocks),'allocated':len(allocated),
            'free':len(expected_free),'free_list_nodes':len(observed_free),
            'allocated_payload_bytes':sum(blocks[a][1]-a-16 for a in allocated),
            'errors':errors}
