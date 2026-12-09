"""Bounded original Cobra interface-selection replay on synthetic memory only.

Configuration service completion and interface tokens are fixtures, not a live
IOP ABI. No emulator, network, guest modification or installation entry point.
"""
import struct
from tools.audit_cobra_native_socket import OriginalElf, HASHES, require

MASK = 0xffffffff
# Independently checked EX/JP routine windows; the listed library windows
# happen to be +0x180 in JP. No relocation assumption outside these windows.
WINDOWS = {0x259d08:0x259dbc, 0x259dc0:0x259e14, 0x259e18:0x259e6c,
           0x25a758:0x25a7e0, 0x25a7e0:0x25a888, 0x25aac0:0x25ab04,
           0x25add8:0x25ae1c, 0x25ae20:0x25aeb0, 0x25aeb0:0x25aecc,
           0x25aed0:0x25aeec, 0x25aef0:0x25afd0, 0x25afd0:0x25aff4,
           0x25aff8:0x25b090, 0x25b090:0x25b0fc, 0x25b100:0x25b18c,
           0x25b190:0x25b1c4, 0x25e1c4:0x25e308}
ROOT, END = 0x25e1c4, 0x25e308
SP = 0x1001000


def signed(n):
    return n - (1 << 32) if n & 0x80000000 else n


def pack(*values):
    return struct.pack('<'+'I'*len(values), *(v & MASK for v in values))


class InterfaceFixture:
    """Model only the observed caller contract; fallback is negative by design."""
    def __init__(self, role, flags=(2,), fail=None):
        require(type(role) is int and role in (0,1), 'role')
        require(len(flags)<=256 and all(type(f) is int and 0<=f<=MASK for f in flags), 'flags')
        self.flags=tuple(flags); self.role=role; self.fail=fail; self.log=[]
        self.ids=tuple(range(1, len(flags)+1))
        # Address type is a modeled word; original caller copies all 16 bytes.
        self.address=pack(1)+bytes((20+10*role,0,168,192))+bytes(8)

    def reply(self, op, raw, send, receive):
        n=len(self.log)+1
        self.log.append((op,send,receive))
        if op==0x20:
            require((send,receive)==(64,64) and raw[:4]==pack(7), 'configuration token fixture')
            result=pack(0)
        elif op==0x08:
            require((send,receive)==(64,1088) and raw[:4]==pack(256), 'enumeration envelope')
            result=pack(len(self.ids),*self.ids)
        elif op==0x09:
            ident,kind,size=struct.unpack_from('<3I',raw)
            require(ident in self.ids and (send,receive)==(64,64), 'info envelope')
            require((kind,size) in ((8,4),(9,16)), 'info selector')
            data=pack(self.flags[ident-1]) if kind==8 else self.address
            result=pack(0,kind,size)+data
        elif op==0x32:
            require((send,receive)==(64,64) and raw[:4]==pack(0), 'operation 32 envelope')
            result=pack(0)
        elif op in (0x21,0x22):
            require((send,receive)==(0,64), 'fallback envelope')
            result=pack(-544)
        else:
            raise ValueError('unmodeled RPC')
        if self.fail==n:result=pack(-544)
        require(len(result)<=receive, 'reply bounds')
        return result.ljust(receive,b'\0')


class Replay:
    def __init__(self, elf, revision, fixture):
        require(revision in ('EX','JP'), 'revision')
        self.elf=elf; self.fixture=fixture
        self.code_delta=0 if revision=='EX' else 0x180
        self.data_delta=0 if revision=='EX' else 0x200
        d=self.data_delta; c=self.code_delta
        self.windows={a+c:b+c for a,b in WINDOWS.items()}
        self.code={a:w for lo,hi in self.windows.items() for a,w in zip(range(lo,hi,4),elf.words(lo,(hi-lo)//4),strict=True)}
        self.ctx=0xc73900+d; self.buf=self.ctx+64; self.base=0xc74180+d
        self.regions=[(SP-0x1000,bytearray(0x3000)),(self.ctx,bytearray(64+0x840)),
                      (self.base,bytearray(0x40)),(0xcf4e1c+d,bytearray(4))]
        self.r=[0]*32;self.f=[0]*32;self.r[29]=SP;self.r[17]=self.ctx;self.r[16]=self.buf
        self.put(SP+0x139c,pack(7));self.put(self.ctx+0x30,pack(0x840))
        self.put(0xcf4e1c+d,pack(fixture.role));self.put(self.base+0x3c,pack(1))
        self.calls=[]

    def region(self,a,n):
        for base,data in self.regions:
            if base<=a and a+n<=base+len(data):return data,a-base
        raise ValueError(f'synthetic memory bounds {a:x}/{n}')

    def get(self,a,n):
        data,i=self.region(a,n);return bytes(data[i:i+n])

    def put(self,a,b):
        data,i=self.region(a,len(b));data[i:i+len(b)]=b

    def linear(self,pc):
        w=self.code[pc];op=w>>26;rs=(w>>21)&31;rt=(w>>16)&31;rd=(w>>11)&31;f=w&63
        imm=w&65535;si=imm if imm<32768 else imm-65536;r=self.r
        a=(r[rs]+si)&MASK
        if w==0:pass
        elif op==9:r[rt]=a
        elif op==15:r[rt]=imm<<16
        elif op==12:r[rt]=r[rs]&imm
        elif op==13:r[rt]=r[rs]|imm
        elif op in (35,55,49):
            v=int.from_bytes(self.get(a,4),'little')
            if op==49:self.f[rt]=v
            else:r[rt]=v
        elif op in (43,63,57,40,41):
            v=self.f[rt] if op==57 else r[rt]
            n={43:4,63:8,57:4,40:1,41:2}[op];self.put(a,(v&((1<<(8*n))-1)).to_bytes(n,'little'))
        elif op==0 and f==0:r[rd]=(r[rt]<<((w>>6)&31))&MASK
        elif op==0 and f in (0x21,0x2d):r[rd]=(r[rs]+r[rt])&MASK
        elif op==0 and f==0x23:r[rd]=(r[rs]-r[rt])&MASK
        elif op==0 and f==0x24:r[rd]=r[rs]&r[rt]
        elif op==0 and f==0x2a:r[rd]=int(signed(r[rs])<signed(r[rt]))
        elif op==0 and f==0x0b:
            if r[rt]:r[rd]=r[rs]
        else:raise ValueError(f'unmodeled instruction at {pc:x}')
        r[0]=0

    def run(self):
        c=self.code_delta;r=self.r;pc=ROOT+c;active=pc;stack=[]
        for _ in range(100000):
            if pc==END+c and not stack:
                return signed(r[2])
            require(active<=pc<self.windows[active] and pc%4==0,'instruction window escape')
            w=self.code[pc];op=w>>26;rs=(w>>21)&31;rt=(w>>16)&31
            if op==3:
                dst=((pc+4)&0xf0000000)|((w&0x3ffffff)<<2);r[31]=pc+8;self.linear(pc+4)
                if dst in self.windows:
                    stack.append((active,pc+8));active=dst;pc=dst;continue
                if dst==0x259a98+c:
                    ctx,opnum,mode,buf,send,reply,receive,cb=r[4:12]
                    require(ctx==self.ctx and buf==reply==self.buf and mode==cb==0,'RPC lane')
                    require(send%64==receive%64==0 and max(send,receive)<=0x840,'RPC size')
                    self.put(buf,self.fixture.reply(opnum,self.get(buf,send),send,receive));r[2]=0
                elif dst==(0x1866b8 if c==0 else 0x1867f8):
                    a,b,n=r[4:7];require(n<=0x840,'copy bounds');self.put(a,self.get(b,n));r[2]=a
                else:raise ValueError(f'unmodeled external {dst:x}')
                self.calls.append(dst);pc+=8
            elif op==0 and w&63==8:
                dest=r[rs];self.linear(pc+4);require(bool(stack),'unexpected return');active,expected=stack.pop();require(dest==expected,'return mismatch');pc=dest
            elif op in (1,4,5,6,7,20,21,22,23):
                if op==1:
                    require(rt in (0,1,2,3),'branch selector');take=signed(r[rs])<0 if rt in (0,2) else signed(r[rs])>=0
                elif op in (6,22):take=signed(r[rs])<=0
                elif op in (7,23):take=signed(r[rs])>0
                else:take=(r[rs]==r[rt]) if op in (4,20) else (r[rs]!=r[rt])
                if take or not (op in (20,21,22,23) or (op==1 and rt in (2,3))):self.linear(pc+4)
                imm=w&65535;pc=pc+4+4*(imm if imm<32768 else imm-65536) if take else pc+8
            else:self.linear(pc);pc+=4
        raise ValueError('instruction budget')


def experiment(path,revision,role,flags=(2,),fail=None):
    require(revision in ('EX','JP'),'revision')
    elf=OriginalElf(path,HASHES[1 if revision=='EX' else 2]);fixture=InterfaceFixture(role,flags,fail)
    cpu=Replay(elf,revision,fixture);result=cpu.run();a=cpu.base
    return dict(result=result,ops=[x[0] for x in fixture.log],envelopes=fixture.log,
                local=cpu.get(a,16).hex(),peer=cpu.get(a+20,16).hex(),
                ports=[int.from_bytes(cpu.get(a+i,2),'little') for i in (16,36)],
                flags=int.from_bytes(cpu.get(a+60,4),'little'),installation_allowed=False)
