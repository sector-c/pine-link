"""Research-only revision map and batched source observation for Cobra.
No buffer ownership guarantee or automatic writable registration.
"""
import hashlib
import struct
from functools import lru_cache
from arcade_profiles import EX, JP, ee_address as A
from pine_sol import P, W

SCHEDULERS = {EX.id:(0x25d870,'6f5161d8fceb524fe4efaa1df3256bc728982d0724d24233a16146321615d09a'),
              JP.id:(0x25d9f0,'6196b6c754a79536ea3cd0aa5f6d08e74f0d35784f8ee2233720e96ff5d679e2')}
FIELDS = ('counter','mode','state','command','good','rx_cursor','tx_cursor','seqword','flags','length','rx_header','tx_header','end_counter')

class LiveMap:
    def __init__(self, profile):
        if profile is not EX and profile is not JP: raise ValueError('built-in revision required')
        self.profile=profile; d=profile.data_delta
        self.tx,self.rx,self.ctx,self.flags,self.length,self.mirror=(x+d for x in (0x75b170,0x75a970,0x75b970,0xc741bc,0xc751c8,0x59adcc))
        c=self.ctx
        self.state_cmd=b''.join(P(A(x)) for x in (c+16,c,c+4,c+8,c+12,c+28,c+32,c+0x4c,self.flags,self.length,self.rx,self.tx,c+16))
        self.header=int.from_bytes(profile.packet_header,'little')
        self.ownership_cmd=b''.join(P(A(x)) for x in (profile.selector,*(x+d for x in (0xc74190,0xc741a4,0xc741b0,0xc741b4,0xc741b8,0xc751c0,0xc751c4,0xc751cc,0xc75a00))))
        self.anchor_cmd=b''.join(P(A(a)) for a,_ in profile.signatures)
    def parse(self,raw):
        v=struct.unpack('<13I',raw); r=dict(zip(FIELDS,v));r['counter']&=65535;r['end_counter']&=65535;r['expected']=(v[7]>>8)&255;r['ack']=(v[7]>>16)&255;r['tx_wirecounter']=int.from_bytes(v[11].to_bytes(4,'little')[2:4],'big');return r
    def state(self,p):return self.parse(p.call(self.state_cmd))
    def stable(self,r,i,*,initialized=True):
        flags=(0x61 if i==0 else 0x69) if initialized else 1
        return (r['counter']==r['end_counter'] and r['mode'] in (2,3) and r['flags']==flags and r['command']==0 and 8<=r['length']<=2046 and r['tx_cursor']==self.tx+r['length'] and r['tx_header']&65535==self.header and r['tx_wirecounter']==((r['counter']+1)&65535))
    @lru_cache(maxsize=512)
    def source_cmd(self,n):
        if not 8<=n<=2046: raise ValueError('source length')
        size=(n+2)&~3
        body=b''.join(P(A(x)) for x in range(self.tx,self.tx+size,4))
        return self.state_cmd+body+self.state_cmd+body+self.state_cmd
    def inspect(self,p,i,*,initial=None,initialized=True):
        s=self.state(p) if initial is None else initial
        if not self.stable(s,i,initialized=initialized):return None
        n=(s['length']+2)&~3
        raw=p.call(self.source_cmd(s['length']))
        if len(raw)!=156+2*n:raise RuntimeError('short source snapshot')
        a=self.parse(raw[:52]);body=raw[52:52+n][:s['length']-1]
        b=self.parse(raw[52+n:104+n]);body2=raw[104+n:104+2*n][:s['length']-1];c=self.parse(raw[104+2*n:])
        if s!=a or a!=b or b!=c or body!=body2 or body[:2]!=self.profile.packet_header or body[4]!=s['mode'] or int.from_bytes(body[2:4],'big')!=s['tx_wirecounter'] or body[-3:]!=bytes(3):return None
        return s,body
    def guard(self,p,i,*,status=0):
        identity,observed=p.info()
        if observed!=status or identity[0]!=self.profile.serial or struct.unpack('<8I',p.call(self.anchor_cmd))!=tuple(w for _,w in self.profile.signatures):raise RuntimeError('revision/status mismatch')
        a,h=SCHEDULERS[self.profile.id]
        if hashlib.sha256(p.block(A(a,288),288)).hexdigest()!=h:raise RuntimeError('scheduler mismatch')
        v=struct.unpack('<10I',p.call(self.ownership_cmd))
        if v[0]!=i or v[1]&65535 or v[2]&65535 or v[3:6]!=(0xffffffff,)*3 or v[6:]!=(self.tx,self.rx,0,0):raise RuntimeError('native ownership mismatch')
        if p.info()!=(identity,status):raise RuntimeError('metadata/status changed')
        return identity
    def cold_plan(self,s,i,mirror):
        # Only pristine stock failed-hardware startup observations; never force
        # gameplay state, packet clocks or active transport. Caller must ensure
        # exclusive ownership; this plan is not a PINE atomic compare/write.
        if i not in (0,1) or mirror!=0 or not self.stable(s,i,initialized=False) or s['mode']!=2 or s['state']!=0x201 or s['good']!=0 or s['rx_header']&65535 or s['rx_cursor']!=self.rx:raise RuntimeError('not pristine inactive cold startup')
        return W(A(self.mirror),i)+W(A(self.flags),0x61 if i==0 else 0x69)
