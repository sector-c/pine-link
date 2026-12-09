"""Execute the compiled candidate in a bounded synthetic CPU, never a VM."""
import os
from pathlib import Path
import hashlib
import struct
import subprocess
import tempfile
import unittest

MASK = 0xffffffff
SP = 0x1001000
PROFILES = {
    'EX': (0xc73080, 0xc73900, 0x259a98, 0x259c80, 0x1770a0, 0x177080, 0x1780d8,
           '61876aaebfd02ad8793ac9b887ee01432d91e8f47c896d5e50e8678fa8f34e89'),
    'JP': (0xc73280, 0xc73b00, 0x259c18, 0x259e00, 0x1771e0, 0x1771c0, 0x178218,
           '1ff83980f604e51e3ededc036f7006bc17c60a3a6c2da18b5cc438e75af04e39'),
}


def build(revision):
    source = Path(__file__).with_name('cobra_handoff_candidate.S')
    with tempfile.TemporaryDirectory() as tmp:
        obj, raw = Path(tmp)/'shim.o', Path(tmp)/'shim.bin'
        subprocess.run(['clang','-target','mipsel-linux-gnu','-march=mips3','-mabi=32',
                        '-mno-abicalls','-fno-pic', *(['-DCBR_JP'] if revision=='JP' else []),
                        '-c', str(source),'-o',str(obj)],check=True)
        data=obj.read_bytes()
        off=struct.unpack_from('<I',data,32)[0]
        ent,n=struct.unpack_from('<2H',data,46)
        assert ent==40
        for i in range(n):
            sec=struct.unpack_from('<10I',data,off+i*ent)
            assert sec[1] not in (4,9) or sec[5]==0, 'unresolved relocation'
        subprocess.run(['llvm-objcopy','-O','binary','--only-section=.text',str(obj),str(raw)],check=True)
        return raw.read_bytes()


class CPU:
    def __init__(self, rev, code, lane=0, send=2112, reply=2112):
        tx,rx,start,mb,wait,signal,sleep,_=PROFILES[rev]
        self.calls={wait:'wait',signal:'signal',sleep:'sleep'}
        self.start=start; self.code=struct.unpack('<'+'I'*(len(code)//4),code)
        self.ctx=(tx,rx)[lane]; self.mb=mb+64*lane; self.other=mb+64*(1-lane)
        self.r=[0]*32; self.r[4:12]=[self.ctx,14,0,self.ctx+64,send,self.ctx+64,reply,0]
        self.r[29]=SP; self.r[31]=0xdead0000
        self.saved={i:0xabcdef0000000000+i for i in range(16,21)}
        for i,v in self.saved.items():self.r[i]=v
        self.mem={SP:0,self.ctx+16:0x80001201,self.ctx+48:2112,self.ctx+40:15}
        self.writes=[]; self.events=[]; self.sleeps=0;self.ack_at=1
        self.wait_error=False;self.sleep_error=False;self.signal_error=False
        self.result=0

    def word(self,a):
        if a in self.mem:return self.mem[a]
        if self.mb<=a<self.mb+64 or self.other<=a<self.other+64:return 0
        raise AssertionError(f'unmodeled read {a:x}')

    def store(self,a,v):
        assert SP-96<=a<SP or self.mb<=a<self.mb+28, f'unmodeled write {a:x}'
        self.mem[a]=v;self.writes.append(a)

    def ins(self,pc):
        assert self.start<=pc<self.start+len(self.code)*4 and pc%4==0
        return self.code[(pc-self.start)//4]

    def linear(self,w):
        r=self.r; op=w>>26;rs=(w>>21)&31;rt=(w>>16)&31;rd=(w>>11)&31;f=w&63
        imm=w&65535;si=imm if imm<32768 else imm-65536
        a=(r[rs]+si)&MASK
        if w in (0,15):pass # nop or sync
        elif op==9:r[rt]=a
        elif op==15:r[rt]=imm<<16
        elif op==13:r[rt]=r[rs]|imm
        elif op==12:r[rt]=r[rs]&imm
        elif op==11:r[rt]=int((r[rs]&MASK)<(si&MASK))
        elif op in (35,55):r[rt]=self.word(a)
        elif op in (43,63):self.store(a,r[rt] if op==63 else r[rt]&MASK)
        elif op==0 and f==0x25:r[rd]=r[rs]|r[rt]
        elif op==0 and f==0x21:r[rd]=(r[rs]+r[rt])&MASK
        else:raise AssertionError(f'unmodeled opcode {w:08x}')
        r[0]=0

    def call(self,addr):
        name=self.calls[addr];self.events.append(name)
        if name=='wait':
            assert self.r[4]==15; self.r[2]=MASK if self.wait_error else 0
        elif name=='signal':
            assert self.r[4]==15; self.r[2]=MASK if self.signal_error else 0
        else:
            assert self.r[4]==1000;self.sleeps+=1
            seq=self.word(self.mb)
            assert seq and self.word(self.mb+4)!=seq
            if self.sleeps==self.ack_at:
                self.mem[self.mb+20]=self.result&MASK;self.mem[self.mb+4]=seq
            self.r[2]=MASK if self.sleep_error else 0

    def run(self):
        pc=self.start;r=self.r
        for _ in range(400000):
            w=self.ins(pc);op=w>>26;rs=(w>>21)&31;rt=(w>>16)&31
            if op in (1,4,5):
                if op==1:
                    assert rt==0;take=bool(r[rs]&0x80000000)
                else:take=(r[rs]==r[rt]) if op==4 else (r[rs]!=r[rt])
                self.linear(self.ins(pc+4));imm=w&65535;si=imm if imm<32768 else imm-65536
                pc=pc+4+4*si if take else pc+8
            elif op==3:
                r[31]=pc+8;self.linear(self.ins(pc+4));self.call((w&0x3ffffff)<<2);pc+=8
            elif op==0 and w&63==8:
                dest=r[rs];self.linear(self.ins(pc+4));assert dest==0xdead0000
                assert r[29]==SP and all(r[i]==v for i,v in self.saved.items())
                return r[2]&MASK
            else:self.linear(w);pc+=4
        raise AssertionError('execution budget')


class CandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.code={rev:build(rev) for rev in PROFILES}

    def test_geometry(self):
        for rev,code in self.code.items():
            _,_,start,mb,*_=PROFILES[rev]
            self.assertEqual(len(code),448);self.assertEqual(mb-start,488)
            self.assertEqual(mb%64,0);self.assertEqual(start+624-mb-128,8)

    def test_full_envelope_both_lanes(self):
        for rev,code in self.code.items():
            for lane in (0,1):
                c=CPU(rev,code,lane);c.result=-544;c.ack_at=3
                self.assertEqual(c.run(),(-544)&MASK)
                self.assertEqual(c.events,['wait','sleep','sleep','sleep','signal'])
                self.assertEqual([c.word(c.mb+i) for i in (0,4,8,12,16,24)],[1,1,14,2112,2112,0])
                self.assertEqual([x for x in c.writes if c.mb<=x<c.mb+64],[c.mb+i for i in (8,12,16,20,0)])
                self.assertEqual(c.word(c.other),0)

    def test_invalid_inputs(self):
        for rev,code in self.code.items():
            for reg,value in ((6,1),(11,1),(7,1),(9,1),(8,65),(8,2176),(10,0),(10,2176),(4,0)):
                c=CPU(rev,code);c.r[reg]=value;self.assertEqual(c.run(),MASK);self.assertEqual(c.events,[]);self.assertEqual(c.writes,[])
            for off,value in ((16,0),(48,2048),(40,MASK)):
                c=CPU(rev,code);c.mem[c.ctx+off]=value;self.assertEqual(c.run(),MASK);self.assertEqual(c.events,[])
            c=CPU(rev,code);c.mem[SP]=1;self.assertEqual(c.run(),MASK);self.assertEqual(c.writes,[])

    def test_zero_request_and_existing_sequence(self):
        for rev,code in self.code.items():
            c=CPU(rev,code,1,0,64);c.mem[c.mb]=c.mem[c.mb+4]=17
            self.assertEqual(c.run(),0);self.assertEqual(c.word(c.mb),18)

    def test_fault_stale_and_wrap(self):
        for rev,code in self.code.items():
            for seq,ack,fault in ((3,2,0),(0,0,1),(MASK,MASK,0)):
                c=CPU(rev,code);c.mem.update({c.mb:seq,c.mb+4:ack,c.mb+24:fault})
                self.assertEqual(c.run(),MASK);self.assertEqual(c.events,['wait','signal']);self.assertEqual(c.word(c.mb),seq);self.assertEqual(c.word(c.mb+24),MASK)

    def test_failed_wait_sleep_signal(self):
        for rev,code in self.code.items():
            c=CPU(rev,code);c.wait_error=True;self.assertEqual(c.run(),MASK);self.assertEqual(c.events,['wait']);self.assertEqual(c.word(c.mb),0)
            c=CPU(rev,code);c.sleep_error=True;c.ack_at=0;self.assertEqual(c.run(),MASK);self.assertEqual(c.word(c.mb+24),MASK);self.assertEqual(c.events,['wait','sleep','signal'])
            c=CPU(rev,code);c.signal_error=True;self.assertEqual(c.run(),MASK);self.assertEqual(c.word(c.mb+24),MASK)

    def test_bounded_timeout(self):
        for rev,code in self.code.items():
            c=CPU(rev,code);c.ack_at=0;self.assertEqual(c.run(),MASK);self.assertEqual(c.sleeps,29999);self.assertEqual(c.word(c.mb+24),MASK);self.assertEqual(c.events[-1],'signal')

    def test_original_anchors(self):
        for rev,profile in PROFILES.items():
            path=os.getenv('COBRA_'+rev+'_ELF')
            if not path:self.skipTest('original files required')
            b=Path(path).read_bytes();tx,rx,start,mb,wait,signal,sleep,digest=profile
            self.assertEqual(hashlib.sha256(b).hexdigest(),digest)
            phoff=struct.unpack_from('<I',b,28)[0];ent,count=struct.unpack_from('<HH',b,42)
            segments=[struct.unpack_from('<8I',b,phoff+i*ent) for i in range(count)]
            def word(a):
                for kind,off,va,_,n,_,flags,_ in segments:
                    if kind==1 and flags&1 and va<=a and a+4<=va+n:return struct.unpack_from('<I',b,off+a-va)[0]
                raise AssertionError('outside executable segment')
            self.assertEqual(word(start),0x27bdff40)
            self.assertEqual(word(start+0x64),0x0c000000|(wait>>2))
            self.assertEqual(word(wait),0x24030044);self.assertEqual(word(signal),0x24030042)
            self.assertEqual(word(sleep),0x27bdffb0)
            self.assertEqual(word(start+624+0x90),0x0c000000|(start>>2))


if __name__=='__main__':unittest.main()
