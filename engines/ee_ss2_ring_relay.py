"""Experimental SS2 USA game-layer ring relay for two local stock PCSX2 VMs.
No instruction patches, IOP replacement, EUI-64 edits, or native socket emulation.
"""
import struct
import time
from types import MappingProxyType
from pine_sol import P, W
from virtual_nodes import endpoint_key

ENGINE = 'ee-ss2-ring-relay-v1'
IDENTITY = ('slus-20243', '6689682d', '1.00')
MEMORY = {'transmit_buffer': 0x003AF770, 'receive_ring': 0x003AD8B0,
          'producer_index': 0x00246988, 'queued_count': 0x0024698C,
          'native_connected': 0x00246990}
SIGNATURES = ((0x19755C, 0x244AF770), (0x197580, 0x29020078),
              (0x1975A0, 0xAD430008), (0x197214, 0x2442D8B0),
              (0x197260, 0x2C420010), (0x19748C, 0x55040013),
              (0x191404, 0x0C065D44), (0x191408, 0x240500BA),
              (0x190FA0, 0x0C065CFC), (0x190FA4, 0x240500BA))
PACKET = {'record_bytes': 492, 'records_per_group': 2, 'ring_entries': 16,
          'payload_words': (120, 66), 'message_bytes': 744,
          'message_magic': 0x2CC, 'checksum': 'sum32-le'}


def load_profile(path, d):
    """Schema 3 is narrowly pinned to the qualified original SS2 revision.
    Other revisions need independently verified maps, not arbitrary addresses.
    """
    from protocol_registry import Protocol, keys, integer, require, address, word, number, string
    keys(d, 'schema_version id title revision engine nodes signatures memory packet node_assignment timing notes', 'protocol')
    integer(d['schema_version'], 3, 3, 'schema_version')
    require(d['id'] == 'ss2.u' and d['engine'] == ENGINE, 'unqualified SS2 profile')
    integer(d['nodes'], 2, 2, 'nodes')
    title = string(d['title'], r'[^\x00-\x1f\x7f]{1,160}', 'title')
    rev = d['revision']; keys(rev, 'serial crc version', 'revision')
    require(all(isinstance(rev[k], str) for k in ('serial','crc','version')), 'invalid revision')
    identity = tuple(rev[k].lower() for k in ('serial','crc','version'))
    require(identity == IDENTITY, 'unqualified SS2 revision')
    m = d['memory']; keys(m, ' '.join(MEMORY), 'memory')
    memory = {k: address(v, k) for k,v in m.items()}
    require(memory == MEMORY, 'unqualified SS2 memory map')
    sigs = d['signatures']
    require(isinstance(sigs,list) and len(sigs)==len(SIGNATURES), 'SS2 signatures required')
    signatures = []
    for s in sigs:
        keys(s, 'address word', 'signature')
        signatures.append((address(s['address'], 'signature address'), word(s['word'], 'signature word')))
    require(tuple(signatures)==SIGNATURES, 'unqualified SS2 signatures')
    p=d['packet']; keys(p, ' '.join(PACKET), 'packet')
    for k in ('record_bytes','records_per_group','ring_entries','message_bytes','message_magic'):
        integer(p[k], PACKET[k], PACKET[k], k)
    require(isinstance(p['payload_words'],list) and len(p['payload_words'])==2, 'SS2 payload word counts required')
    for n,expected in zip(p['payload_words'],PACKET['payload_words']): integer(n,expected,expected,'payload_words')
    require(p['checksum']==PACKET['checksum'], 'unqualified checksum')
    keys(d['node_assignment'], 'type', 'node_assignment')
    require(d['node_assignment']['type']=='native-link-id', 'SS2 uses native Link ID settings')
    t=d['timing']; keys(t,'activity_sample_seconds idle_poll_seconds signature_check_seconds drain_timeout_seconds','timing')
    timing={k:number(v,.001,2,k) for k,v in t.items()}
    notes=d['notes']; keys(notes,'scope source commands evidence limitations','notes')
    for k in ('scope','source','evidence','limitations'):
        require(isinstance(notes[k],str), f'notes.{k}: expected text')
    require(isinstance(notes['commands'],list) and all(isinstance(v,str) for v in notes['commands']), 'notes.commands: expected text list')
    return Protocol(path,d['id'],title,identity,ENGINE,2,tuple(signatures),MappingProxyType(memory),
                    MappingProxyType(dict(PACKET)),MappingProxyType(dict(d['node_assignment'])),
                    MappingProxyType(timing),MappingProxyType(dict(notes,commands=tuple(notes['commands']))))


def valid_group(data):
    if len(data)!=984: return False
    a,i,s=struct.unpack_from('<III',data)
    b,j,t=struct.unpack_from('<III',data,492)
    return (a==b and i==0 and j==1 and struct.unpack_from('<H',data,12)[0]==0x2CC
            and s==(sum(struct.unpack_from('<120I',data,12)) & 0xFFFFFFFF)
            and t==(sum(struct.unpack_from('<66I',data,504)) & 0xFFFFFFFF))


def message_key(data):
    """Identity of a validated group, excluding unused final-fragment padding."""
    return data[:768]


class SS2SessionUncertain(RuntimeError):
    """Do not reattach automatically after an attempted publication fails."""


class SS2RingRelay:
    def __init__(self, protocol):
        self.protocol=protocol; self.m=protocol.memory; self.t=protocol.timing
        self.attempted=False

    def guard(self,p,signatures=True):
        if p.info()!=(self.protocol.identity,0): raise RuntimeError('SS2 identity/status changed')
        if signatures:
            sig=self.protocol.signatures
            if p.call(b''.join(P(a) for a,_ in sig))!=struct.pack('<%dI'%len(sig),*(w for _,w in sig)):
                raise RuntimeError('SS2 instruction signature mismatch')

    def state(self,p):
        idx,count,connected=struct.unpack('<III',p.block(self.m['producer_index'],12))
        if idx>=16 or count>16 or connected!=0:
            raise RuntimeError(f'SS2 unsafe/native socket state: {idx}, {count}, {connected}')
        return idx,count,connected

    def distinct(self,a,b):
        if endpoint_key(a.endpoint)==endpoint_key(b.endpoint): raise RuntimeError('Duplicate SS2 endpoints')

    def ready(self,a,b):
        self.distinct(a,b)
        for p in (a,b):
            self.guard(p)
            if self.state(p)[1]: return False
        tx=self.m['transmit_buffer']
        def stable(p):
            data=p.block(tx,984)
            return data if valid_group(data) and data==p.block(tx,984) else None
        first=[stable(p) for p in (a,b)]
        time.sleep(self.t['activity_sample_seconds'])
        second=[stable(p) for p in (a,b)]
        for p in (a,b):
            self.guard(p)
            if self.state(p)[1]: return False
        return all(x is not None and y is not None and message_key(x)!=message_key(y)
                   for x,y in zip(first,second))

    def publish(self,src,dst,last,stop,deadline):
        tx=self.m['transmit_buffer']; data=src.block(tx,984)
        if not valid_group(data): return 'invalid',last
        if last is not None and message_key(data)==message_key(last): return 'duplicate',last
        if data!=src.block(tx,984): return 'invalid',last
        state=self.state(dst); idx,count,_=state
        if count: return 'busy',last
        self.guard(src,False); self.guard(dst,False); self.state(src)
        if self.state(dst)!=state or stop.is_set() or time.monotonic()>=deadline: return 'busy',last
        cmds=[]
        for j in (0,1):
            addr=self.m['receive_ring']+((idx+j)%16)*492
            cmds.extend(W(addr+4*k,v) for k,v in enumerate(struct.unpack_from('<123I',data,j*492)))
        self.attempted=True
        dst.call(b''.join(cmds)+W(self.m['producer_index'],(idx+2)%16)+W(self.m['queued_count'],2))
        return 'groups',data

    def run(self,a,b,shutdown,deadline):
        self.distinct(a,b)
        last=[None,None]; stats=[dict(groups=0,invalid=0,busy=0,duplicate=0) for _ in range(2)]
        self.attempted=False; next_check=0
        try:
            for p in (a,b): self.guard(p); self.state(p)
            print('ACTIVE: SS2 experimental game-layer relay; set native Link IDs to Player1 and Player2',flush=True)
            while not shutdown.is_set() and time.monotonic()<deadline:
                if time.monotonic()>=next_check:
                    for p in (a,b): self.guard(p); self.state(p)
                    next_check=time.monotonic()+self.t['signature_check_seconds']
                for i,(src,dst) in enumerate(((a,b),(b,a))):
                    if shutdown.is_set() or time.monotonic()>=deadline: break
                    result,last[i]=self.publish(src,dst,last[i],shutdown,deadline)
                    stats[i][result]+=1
                shutdown.wait(self.t['idle_poll_seconds'])
            if self.attempted:
                # Do not clear the native ring: let the original consumer drain.
                end=time.monotonic()+self.t['drain_timeout_seconds']
                while True:
                    for p in (a,b): self.guard(p)
                    if all(self.state(p)[1]==0 for p in (a,b)): break
                    if time.monotonic()>=end: raise RuntimeError('SS2 receive queue did not drain')
                    time.sleep(.02)
        except BaseException as exc:
            if self.attempted:
                raise SS2SessionUncertain(f'{exc}; restart both VMs before reattaching') from exc
            raise
        finally:
            print('SS2 SESSION',dict(zip(('A->B','B->A'),stats)),flush=True)
