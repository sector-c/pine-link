"""Offline original Cobra socket caller and wrapper replay, never a live adapter."""
import struct
from research.cobra_interface_replay import Replay, InterfaceFixture, MASK, SP, pack, signed
from research.cobra_native_socket_contract import OfflinePair
from tools.audit_cobra_native_socket import OriginalElf, HASHES, require

WINDOWS = {0x259d08:0x259dbc, 0x259dc0:0x259e14, 0x259e18:0x259e6c,
           0x25a1f8:0x25a268, 0x25a268:0x25a2b0, 0x25a2b0:0x25a2f8,
           0x25a3c0:0x25a4d0, 0x25a580:0x25a664, 0x25e344:0x25e3e4,
           0x25d4d4:0x25d604, 0x25dbe0:0x25dd34, 0x25ad58:0x25ad98,
           0x25ad98:0x25add8, 0x25ab08:0x25ab4c}
CREATE, SEND, RECEIVE, CLOSE = 0x25e344, 0x25a580, 0x25a3c0, 0x25a2b0
DATA = SP + 0x800
FLAGS = SP + 0x1100
ADDRESS = SP + 0x1120


class SocketFixture:
    """Synthetic paired socket lifecycle; no actual sockets or guest addresses."""
    def __init__(self, pair, role, fail=None):
        self.pair, self.role, self.fail = pair, role, fail
        self.handle = role + 1
        self.state = 'new'
        self.tx_started = False
        self.log = []
        self.address = InterfaceFixture(1-role).address

    def reply(self, op, raw, send, receive):
        self.log.append((op, send, receive))
        if op in (0x1e,0x1f):
            require((send,receive)==(0,64) and self.tx_started==(op==0x1f),'TX lifecycle')
            self.tx_started=op==0x1e;result=pack(0)
        elif op==0x33:
            require(self.state=='closed' and (send,receive)==(64,64) and raw[:4]==pack(0),'post-close request')
            result=pack(0) # synthetic; native meaning unqualified
        elif op == 1:
            require(self.state == 'new' and (send,receive)==(128,64), 'create phase')
            require(raw[:68] == pack(0,0,8020,*([0]*14)), 'create fields')
            if self.fail == op:return pack(-544).ljust(receive,b'\0')
            self.state = 'created'; result = pack(self.handle)
        elif op in (2,3):
            require((send,receive)==(64,64) and raw[:8]==pack(self.handle,-1), 'handle/timeout')
            require(self.state in (('created',) if op==2 else ('created','open')), 'socket phase')
            if self.fail == op:return pack(-544).ljust(receive,b'\0')
            self.state = 'open' if op==2 else 'closed'; result = pack(0)
        elif op==0xe:
            handle,flags,n,timeout,port=struct.unpack_from('<5I',raw)
            require(self.state=='open' and (handle,flags,timeout,port)==(self.handle,0,1000,8020), 'send arguments')
            require(raw[20:36]==self.address and 1<=n<=2047 and (send,receive)==(((36+n+63)&~63),64), 'send envelope')
            result=pack(self.pair.send(self.role,raw[36:36+n]),0)
        elif op==0xd:
            handle,flags,n,timeout=struct.unpack_from('<4I',raw)
            require(self.state=='open' and (handle,flags,timeout)==(self.handle,0,1000), 'receive arguments')
            require(1<=n<=2048 and (send,receive)==(64,(28+n+63)&~63), 'receive envelope')
            ticket=self.pair.begin(self.role,n); data=self.pair.poll(self.role,ticket)
            require(data is not None,'pending receive is not a completed RPC')
            result=pack(len(data),0)+self.address+pack(8020)+data
        else:raise ValueError('unmodeled socket operation')
        require(len(result)<=receive,'response capacity')
        return result.ljust(receive,b'\0')


class SocketReplay(Replay):
    def __init__(self, elf, revision, fixture):
        super().__init__(elf,revision,InterfaceFixture(fixture.role))
        self.fixture=fixture
        c=self.code_delta
        self.windows={a+c:b+c for a,b in WINDOWS.items()}
        self.code={a:w for lo,hi in self.windows.items() for a,w in zip(range(lo,hi,4),elf.words(lo,(hi-lo)//4),strict=True)}
        self.regions=[(a,bytearray(0x1884) if a==self.base else b) for a,b in self.regions]
        self.tx_ctx=0xc73080+self.data_delta
        self.regions.append((self.tx_ctx,bytearray(64+0x840)))
        self.put(self.tx_ctx+0x30,pack(0x840))
        self.put(self.base+16,(8020).to_bytes(2,'little'))
        self.put(self.base+20,self.fixture.address)
        self.put(self.base+36,(8020).to_bytes(2,'little'))
        self.put(self.base+48,pack(self.fixture.handle))

    def linear(self,pc):
        w=self.code[pc];op=w>>26
        if op in (36,37,25,10):
            rs,rt=(w>>21)&31,(w>>16)&31;imm=w&65535
            si=imm if imm<32768 else imm-65536
            if op==10:self.r[rt]=int(signed(self.r[rs])<si)
            elif op==25:self.r[rt]=(self.r[rs]+si)&MASK
            else:self.r[rt]=int.from_bytes(self.get((self.r[rs]+si)&MASK,1 if op==36 else 2),'little')
        else:super().linear(pc)

    def invoke(self,root,args,timeout=1000,registers=None,stop=None):
        c=self.code_delta;r=self.r;pc=root+c;active=pc;stack=[]
        r[:]=[0]*32;r[29]=SP;r[31]=0xdead0000;r[4:4+len(args)]=args
        self.put(SP,pack(timeout));self.put(SP+4,pack(0))
        for reg,value in (registers or {}).items():r[reg]=value
        for _ in range(50000):
            if stop is not None and pc==stop+c and not stack:return signed(r[2])
            if root==CREATE and pc==0x25e3e4+c and not stack:return signed(r[2])
            require(active<=pc<self.windows[active] and pc%4==0,'instruction window escape')
            w=self.code[pc];op=w>>26;rs=(w>>21)&31;rt=(w>>16)&31
            if op==3:
                dst=((pc+4)&0xf0000000)|((w&0x3ffffff)<<2);r[31]=pc+8;self.linear(pc+4)
                if dst in self.windows:
                    stack.append((active,pc+8));active=dst;pc=dst;continue
                if dst==0x259a98+c:
                    ctx,num,mode,buf,send,reply,receive,cb=r[4:12]
                    require(ctx in (self.ctx,self.tx_ctx) and buf==reply==ctx+64 and mode==cb==0,'RPC lane')
                    require(send%64==receive%64==0 and max(send,receive)<=0x840,'RPC size')
                    self.put(buf,self.fixture.reply(num,self.get(buf,send),send,receive));r[2]=0
                elif dst==(0x1866b8 if c==0 else 0x1867f8):
                    a,b,n=r[4:7];require(n<=0x840,'copy bounds');self.put(a,self.get(b,n));r[2]=a
                elif dst==(0x186870 if c==0 else 0x1869b0):
                    a,b,n=r[4:7];require(b==0 and n==64,'memset fixture');self.put(a,bytes(n));r[2]=a
                else:raise ValueError(f'unmodeled external {dst:x}')
                pc+=8
            elif op==0 and w&63==8:
                dest=r[rs];self.linear(pc+4)
                if not stack:
                    require(dest==0xdead0000,'root return');return signed(r[2])
                active,expected=stack.pop();require(dest==expected,'return mismatch');pc=dest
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

    def create(self):return self.invoke(CREATE,[self.ctx,self.buf])
    def send(self,data):
        self.put(DATA,data);self.put(FLAGS,pack(0));self.put(ADDRESS,self.fixture.address)
        return self.invoke(SEND,[self.ctx,self.buf,self.fixture.handle,DATA,len(data),FLAGS,ADDRESS,8020])
    def receive(self,capacity=2048):
        self.put(DATA,b'\xa5'*2048)
        n=self.invoke(RECEIVE,[self.ctx,self.buf,self.fixture.handle,DATA,capacity,0,0,0])
        require(0<n<=capacity,'receive result')
        require(self.get(DATA+n,2048-n)==b'\xa5'*(2048-n),'receive copied past length')
        return self.get(DATA,n)
    def close(self):return self.invoke(CLOSE,[self.ctx,self.buf,self.fixture.handle,MASK])
    def tx_start(self):return self.invoke(0x25ad58,[self.tx_ctx,self.tx_ctx+64])
    def tx_stop(self):return self.invoke(0x25ad98,[self.tx_ctx,self.tx_ctx+64])
    def post_close(self):return self.invoke(0x25ab08,[self.ctx,self.buf,0])
    def native_send(self,payload,timeout_count=0):
        require(0<=len(payload)<=2045,'native source length')
        self.put(DATA,payload);self.put(self.base+0x1040,pack(DATA))
        self.put(self.base+0x1048,pack(len(payload)+1))
        self.put(self.base+0x1064,pack(timeout_count));self.put(self.base+60,pack(3))
        self.invoke(0x25d4d4,[],registers={17:self.tx_ctx,16:self.tx_ctx+64},stop=0x25d604)
        return struct.unpack('<I',self.get(self.base+60,4))[0]
    def native_receive(self):
        self.put(self.base+60,pack(3));self.put(self.base+0x1064,pack(7))
        self.invoke(0x25dbe0,[],registers={18:self.ctx,17:self.buf},stop=0x25dd34)
        flags=struct.unpack('<I',self.get(self.base+60,4))[0]
        length=struct.unpack('<I',self.get(self.base+0x104c,4))[0]
        count=struct.unpack('<I',self.get(self.base+0x1064,4))[0]
        return flags,self.get(self.base+0x840,length),count


def machine(path,revision,pair,role,fail=None):
    require(revision in ('EX','JP'),'revision')
    return SocketReplay(OriginalElf(path,HASHES[1 if revision=='EX' else 2]),revision,SocketFixture(pair,role,fail))
