"""Explicit Linux-only GT3 PoC launcher for already modified local cores."""
import argparse, json, socket, struct, sys, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from research.gt3 import mailbox_host as m
from pine_sol import parse_info

GT3_IDENTITY=('pbpx-95503','8aa991b0','1.10')

def check_gt3_identity(reply):
    """Parse exactly three PINE strings plus one status word, no substring matching."""
    identity,status=parse_info(reply)
    if identity!=GT3_IDENTITY or status!=0:
        raise RuntimeError('unsupported GT3 revision or stopped VM')
    return identity

LAYOUT=m.MailboxLayout(0x4d0000)
# Use the built original-code ELF as the authority for the adapter bytes.
class Pine:
    def __init__(self,path):
        self.s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);self.s.settimeout(3)
        try:self.s.connect(path)
        except BaseException:self.s.close();raise
    def call(self,c):
        self.s.sendall(struct.pack('<I',len(c)+4)+c)
        def rx(n):
            b=b''
            while len(b)<n:
                part=self.s.recv(n-len(b))
                if not part:raise EOFError('PINE closed')
                b+=part
            return b
        n,=struct.unpack('<I',rx(4))
        if not 5<=n<=65536:raise RuntimeError('invalid PINE response size')
        r=rx(n-4)
        if r[0]:raise RuntimeError('PINE rejected')
        return r[1:]
    def read(self,a):return m.words(self.block(a,4))[0]
    def block(self,a,n):
        r=self.call(b''.join(struct.pack('<BI',2,x) for x in range(a,a+n,4)))
        if len(r)!=n:raise RuntimeError('short read')
        return r
    def write_block(self,a,b):
        if a%4 or len(b)%4 or not LAYOUT.base<=a<=a+len(b)<=LAYOUT.base+0xb00:raise ValueError('outside reserved host mailbox')
        if self.call(b''.join(struct.pack('<BII',6,a+i,v) for i,v in zip(range(0,len(b),4),m.words(b)))):raise RuntimeError('unexpected write reply')
    def verify_native(self):
        check_gt3_identity(self.call(b'\x0c\x0d\x0e\x0f'))
        if self.read(0x3531c8)!=0x4e0000:raise RuntimeError('heap not reserved')
    def close(self):self.s.close()

class NativeHost(m.MailboxHost):
    def verify(self,p,layout):
        super().verify(p,layout);p.verify_native()

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('sockets',nargs='+')
    ap.add_argument('--elf',required=True,type=Path,help='locally built native_adapter.elf')
    ap.add_argument('--seconds',type=float,default=180)
    ap.add_argument('--experimental-coalesce-keys',action='store_true')
    a=ap.parse_args()
    from platforms import get_backend
    if not get_backend().capabilities.unix_discovery:
        ap.error('native research requires the Linux Unix-socket backend')
    paths=[str(Path(x).resolve()) for x in a.sockets]
    if not 2<=len(paths)<=6 or len(paths)!=len(set(paths)):ap.error('2..6 distinct local sockets required')
    if not 0<a.seconds<=3600:ap.error('seconds must be in (0,3600]')
    elf=a.elf.read_bytes()
    if elf[:6]!=b'\x7fELF\x01\x01':raise ValueError('expected little-endian ELF32')
    off,=struct.unpack_from('<I',elf,28)
    typ,fo,va,_,size=struct.unpack_from('<5I',elf,off)
    code=elf[fo:fo+size]
    if typ!=1 or va!=0x4c0000 or not 0<size<0x10000 or size%4 or len(code)!=size:raise ValueError('unexpected native adapter ELF')
    plan=json.loads((Path(__file__).parent/'native-patch-plan.json').read_text())
    patches=[(int(x['address'],16),int(x['replacement'],16)) for x in plan['changes']]
    ps=[]
    try:
        for path in paths:
            end=time.monotonic()+60
            while time.monotonic()<end:
                p=None
                try:
                    p=Pine(path)
                    if p.read(LAYOUT.proof)==m.MAGIC:
                        p.verify_native()
                        if p.block(va,size)!=code or not all(p.read(addr)==w for addr,w in patches):raise RuntimeError('adapter or patch signature mismatch')
                        ps.append(p);break
                except (OSError,RuntimeError,EOFError):pass
                if p:p.close()
                time.sleep(.15)
            else:raise RuntimeError('native worker unavailable or signature mismatch')
        host=NativeHost(ps,coalesce_keys=a.experimental_coalesce_keys,layouts=[LAYOUT]*len(ps))
        start=time.monotonic();last=0
        print('NATIVE HOST CONNECTED',flush=True)
        while time.monotonic()-start<a.seconds:
            host.step()
            if time.monotonic()-last>=1:
                snapshot=[{'topology':m.words(p.block(0x4ab238,12)), 'heartbeat':p.read(LAYOUT.proof+8),'sequence':p.read(0x352cc0)} for p in ps]
                print(json.dumps({'requests':host.submitted,'completions':host.completed,'callbacks':host.callbacks,'coalesced_keys':host.coalesced,'callback_backlogs':[len(q) for q in host.events],'peers':snapshot}),flush=True)
                last=time.monotonic()
            time.sleep(.004)
    finally:
        for p in ps:p.close()
if __name__=='__main__':main()
