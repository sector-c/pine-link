"""Replay fixed, hash-checked TC4 native caller windows with a host provider.

All addresses in this file belong to an offline synthetic memory image. This
is not a general emulator, a guest shim, or a live PINE writer. External RPC,
semaphore scheduling and timer reads are explicitly modeled. Native caller
branches, control packet construction, queue operations and header stamping
are executed from the locally supplied original ELF.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from .native_boundary import (inspect_elf, word, signed16, HEADS, TX_FREE, TX_FILL,
    TX_FLIGHT, TX_QUEUE, RX_FREE, RX_BUSY, RX_READY, FLAGS, SOCKET, SEMA,
    PREV, NEXT, set_list, chain, audit_pool, Replay, ELF_SHA256)
from .socket_provider import SocketProvider, IPS, PORT, SIZE
from engines.system2x6_tc4 import decode_data

MASK = 0xffffffff
GP, SP_TX, SP_RX, SP_IFACE = 0x5b4470, 0x1100000, 0x1120000, 0x1140000
TX_SEQ, RX_SEQ = 0x5acf58, 0x5acf5c
ERR, PING, HELLO_HI, HELLO_LO = 0xc20fa4, 0xc20fb4, 0xc20fc0, 0xc20fc4


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def signed32(v):
    return v if v < 0x80000000 else v - 0x100000000


class CPU:
    """Small bounded interpreter for the named native windows below only."""
    def __init__(self, vm, name, registers=None):
        self.vm = vm
        self.mem = vm.mem
        self.r = [0]*32
        self.r[28] = GP
        self.r[29] = SP_RX if name == "receive" else SP_IFACE if name.startswith("event") else SP_TX
        self.pending = None
        self.hi_register = None
        for k, v in (registers or {}).items():
            self.r[k] = v & MASK
        self.name = name
        self.lo, self.hi, self.exits = WINDOWS[name]
        self.pc = self.lo

    def store(self, addr, val):
        require(addr in self.mem and addr % 4 == 0, f'unallocated word write {addr:x}')
        self.mem[addr] = val & MASK

    def load(self, addr):
        require(addr in self.mem and addr % 4 == 0, f'unallocated word read {addr:x}')
        return self.mem[addr]

    def byte(self, addr):
        return (self.load(addr & ~3) >> ((addr & 3)*8)) & 255

    def put_byte(self, addr, val):
        a, shift = addr & ~3, (addr & 3)*8
        self.store(a, (self.load(a) & ~(255 << shift)) | ((val & 255) << shift))

    def linear(self, pc):
        w = word(self.vm.elf, pc)
        if not w:
            return
        op, rs, rt, rd = w>>26, (w>>21)&31, (w>>16)&31, (w>>11)&31
        im, f = w&0xffff, w&63
        r, a = self.r, (self.r[rs]+signed16(im)) & MASK
        if op == 15: r[rt] = im<<16
        elif op == 9: r[rt] = a
        elif op == 12: r[rt] = r[rs] & im
        elif op == 13: r[rt] = r[rs] | im
        elif op == 11: r[rt] = int(r[rs] < (signed16(im)&MASK))
        elif op == 10: r[rt] = int(signed32(r[rs]) < signed16(im))
        elif op == 14: r[rt] = r[rs] ^ im
        elif op == 35: r[rt] = self.load(a)
        elif op == 43: self.store(a,r[rt])
        elif op == 63:  # only low 32-bit modeled values, sign extend for stack sd
            self.store(a,r[rt]); self.store(a+4,MASK if r[rt]&0x80000000 else 0)
        elif op in (32,36):
            b = self.byte(a); r[rt] = (b-256 if op == 32 and b >= 128 else b)&MASK
        elif op == 40: self.put_byte(a,r[rt])
        elif op == 16 and w == 0x40064800: r[6] = self.vm.tick  # modeled COP0 Count
        elif op == 0:
            if f in (0x21,0x2d): r[rd] = (r[rs]+r[rt])&MASK
            elif f == 0x24: r[rd] = r[rs]&r[rt]
            elif f == 0x25: r[rd] = r[rs]|r[rt]
            elif f == 0x2b: r[rd] = int(r[rs] < r[rt])
            elif f == 0x1a:
                require(0 <= signed32(r[rs]) and 0 < signed32(r[rt]), "unqualified signed divide")
                self.hi_register = r[rs] % r[rt]
            elif f == 0x10:
                require(self.hi_register is not None, "missing modeled HI")
                r[rd] = self.hi_register
            elif f == 0: r[rd] = (r[rt] << ((w>>6)&31))&MASK
            else: raise RuntimeError(f'unsupported special {w:08x} at {pc:08x}')
        else: raise RuntimeError(f'unsupported instruction {w:08x} at {pc:08x}')
        r[0] = 0

    def run(self):
        if self.pending is not None:
            if not self.vm.finish_receive(self):
                return None
            self.pc += 8  # resume after the original jal and delay slot
        for _ in range(10000):
            pc = self.pc
            if pc in self.exits:
                return pc
            require(self.lo <= pc < self.hi and pc % 4 == 0, f'{self.name} escaped at {pc:x}')
            w = word(self.vm.elf,pc)
            op, rs, rt = w>>26,(w>>21)&31,(w>>16)&31
            if op == 3:
                target = ((pc+4)&0xf0000000)|((w&0x3ffffff)<<2)
                self.r[31] = pc+8
                self.linear(pc+4)
                if self.vm.call(self,target):
                    return None  # native caller remains suspended at its I/O boundary
                self.pc = pc+8
            elif op in (4,5,6,7,20,21,1):
                x,y = self.r[rs],self.r[rt]
                if op in (4,20): take = x == y
                elif op in (5,21): take = x != y
                elif op == 6: take = signed32(x) <= 0
                elif op == 7: take = signed32(x) > 0
                else:
                    require(rt in (0,1),f'unsupported regimm {w:x}')
                    take = signed32(x)<0 if rt==0 else signed32(x)>=0
                if take or op not in (20,21): self.linear(pc+4)
                self.pc = pc+4+4*signed16(w&0xffff) if take else pc+8
            elif op == 0 and w&63 == 8:
                dest = self.r[rs]
                self.linear(pc+4)
                require(self.name == 'receive' and dest in self.vm.dispatch,
                        'unapproved jump table target')
                self.pc = dest
            else:
                self.linear(pc); self.pc = pc+4
        raise RuntimeError('bounded caller instruction budget exceeded')


# The actual game is not executed outside these exact windows. Branch targets
# that leave a window must be one of its explicit exits.
WINDOWS = {
    'event1': (0x363278,0x3632e0,(0x362c08,)),
    'event3': (0x363338,0x363448,(0x362c08,)),
    'open': (0x364e70,0x3650ac,(0x3650ac,)),
    'control': (0x361d08,0x361e34,(0x361e34,)),
    'send': (0x364b68,0x364e68,(0x3643b0,0x3650ac)),
    'receive': (0x36230c,0x362bb0,(0x362178,)),
    'state': (0x36419c,0x364200,(0x364200,)),
    'watchdog': (0x3649e8,0x364b68,(0x364b68,)),
}

# Restrict native library call modeling by *caller window* as well as target.
CALLS = {
    'event1': {0x10d5a0,0x10d580},
    'event3': {0x2d9368,0x2d8c20,0x10d5a0,0x10d580,0x125528,0x122d28},
    'open': {0x10d5a0,0x10d580,0x2d8e38,0x122d28,0x2d8b60,0x2d8d80,0x2d8df0,0x361cf0,0x10d5b0},
    'control': {0x122d28},
    'send': {0x10d580,0x10d5a0,0x2d9108,0x361cf0},
    'receive': {0x10d580,0x10d5a0,0x10d5b0,0x2d8f48,0x361cf0},
    'state': {0x10d580},
    'watchdog': {0x361cf0},
}


class NativeModel:
    def __init__(self, elf, provider, role, tick):
        require(hashlib.sha256(elf).hexdigest()==ELF_SHA256,"unqualified TC4LOAD")
        self.elf, self.provider, self.role, self.tick = elf,provider,role,tick
        self.cabinet = provider.cabinets[role]
        self.mem = dict.fromkeys(range(0xc1fb40,0xc21080,4),0)
        for sp in (SP_TX,SP_RX,SP_IFACE):
            self.mem.update(dict.fromkeys(range(sp,sp+0x1400,4),0))
        self.mem.update({0x10000000: 1, TX_SEQ:0, RX_SEQ:0, SEMA:15,
                         0xc1fb54:16,0xc1fb5c:17, FLAGS:0x410,SOCKET:MASK,
                         0xc20f94:PORT})
        self.tx = tuple(0x800000+i*0x480 for i in range(60))
        self.rx = tuple(0x900000+i*0x480 for i in range(60))
        for n in self.tx+self.rx:
            self.mem.update(dict.fromkeys(range(n,n+0x448,4),0))
        set_list(self.mem,TX_FREE,self.tx);set_list(self.mem,RX_FREE,self.rx)
        self.put(0xc20f54,IPS[1-role].encode()+b'\0')
        table = 0x5abba0
        for i in range(9): self.mem[table+4*i]=word(elf,table+4*i)
        self.dispatch = tuple(self.mem[table+4*i] for i in range(9))
        self.pool_locked = False
        self.calls = []
        self.fail_open = False
        self.fail_resolve = False
        self.fail_create = False
        self.receive_override = None
        self.rx_cpu = None

    def put(self, addr, data):
        for i,b in enumerate(data):
            a,shift=(addr+i)&~3,((addr+i)&3)*8
            require(a in self.mem, 'model buffer outside allocation')
            self.mem[a]=(self.mem[a]&~(255<<shift))|(b<<shift)

    def get(self,addr,n):
        return bytes((self.mem[(addr+i)&~3]>>(((addr+i)&3)*8))&255 for i in range(n))

    def cstr(self, addr, limit=64):
        raw=self.get(addr,limit);require(b'\0' in raw,'unterminated modeled string')
        return raw.split(b'\0',1)[0].decode('ascii')

    def run(self,name,regs=None):
        return CPU(self,name,regs).run()

    def call(self,cpu,target):
        require(target in CALLS[cpu.name], f'unapproved external call {target:x} in {cpu.name}')
        r = cpu.r; a,b,c,d,e,f,g,h = r[4:12]
        ret=0
        if target in (0x10d5a0,0x10d580):
            if a == self.mem[SEMA]:
                acquiring = target == 0x10d5a0
                require(self.pool_locked != acquiring,'model pool semaphore misuse')
                self.pool_locked = acquiring
            else: require(a in (16,17),'unknown model semaphore')
        elif target == 0x10d5b0:
            require(a in (16,17),'unknown model poll semaphore')
        elif target == 0x122d28:
            require(b==0 and c in (0x10,0x40,0x400),'unqualified model memset')
            self.put(a,bytes(c))
        elif target == 0x125528:
            self.put(a,self.cstr(b).encode()+b'\0')
        elif target == 0x2d9368:
            require(cpu.name=='event3' and d==9 and f==16,'unexpected interface info request')
            # Synthetic opaque info response: not an independently established
            # native address structure, solely to exercise the caller's branch.
            self.put(e,struct.pack('<4I',1,0,0,0))
        elif target == 0x2d8c20:
            require(cpu.name=='event3' and d==64,'unexpected interface name request')
            self.put(c,b'virtual\0')
        elif target == 0x2d8b60:
            require(not self.pool_locked and self.cstr(e)==IPS[1-self.role], 'resolve arguments')
            if self.fail_resolve: ret=-0x21e
            else:
                res=self.provider.resolve(self.cabinet,self.cstr(e));ret=res.result
                # Keep the opaque native output zero; address encoding unqualified.
        elif target == 0x2d8d80:
            require(not self.pool_locked,'create inside pool lock')
            if self.fail_create: ret=-0x21e
            else: ret=self.provider.create(self.cabinet,self.mem[c],self.mem[c+4],self.mem[c+24]).result
        elif target == 0x2d8df0:
            require(not self.pool_locked and d==MASK,'open arguments')
            ret=-0x21e if self.fail_open else self.provider.open(self.cabinet,c).result
        elif target == 0x2d8e38:
            ret=self.provider.close(self.cabinet,c).result
        elif target == 0x361cf0:
            require(self.pool_locked,'native control generator outside pool lock')
            # Execute the original control generation and native list writes.
            control=CPU(self,'control',{4:a,5:b,6:c,7:d,18:b})
            control.run();ret=control.r[2]
        elif target == 0x2d9108:
            require(not self.pool_locked and c==self.mem[SOCKET] and d==self.mem[TX_FLIGHT]
                    and e==SIZE and h==PORT and g==0xc20f1c,'native send arguments')
            require(self.mem[r[29]]==500,'native send timeout argument')
            res=self.provider.send(self.cabinet,c,IPS[1-self.role],h,self.get(d,e))
            self.mem[f]=res.flags;ret=res.result
        elif target == 0x2d8f48:
            require(not self.pool_locked and c==self.mem[SOCKET] and d==self.mem[RX_BUSY]
                    and e==SIZE and g==h==0,'native receive arguments')
            require(self.mem[r[29]]==500,'native receive timeout argument')
            if self.receive_override is not None:
                ret=self.receive_override;self.mem[f]=0
            else:
                ticket=self.provider.begin_receive(self.cabinet,c,e)
                cpu.pending=(ticket,d,f)
                if not self.finish_receive(cpu):
                    return True
                return False  # completion already published by finish_receive
        else: raise RuntimeError('unimplemented model call')
        self.calls.append((cpu.name,hex(target),ret))
        r[2]=ret&MASK

    def finish_receive(self,cpu):
        ticket,dst,flag_out=cpu.pending
        require(not self.pool_locked and dst==self.mem[RX_BUSY],
                "native RX ownership changed while waiting")
        res=self.provider.poll_receive(self.cabinet,ticket)
        if res is None:return False
        require(res.result==SIZE and len(res.payload)==SIZE,"unexpected model completion")
        self.put(dst,res.payload);self.mem[flag_out]=res.flags
        cpu.r[2]=res.result;cpu.pending=None
        self.calls.append((cpu.name,hex(0x2d8f48),res.result))
        return True

    def prepare(self):
        for lane in ('interface','tx','rx'): self.provider.bind(self.cabinet,lane)
        self.provider.configure(self.cabinet,IPS[self.role],'255.255.255.0',IPS[1-self.role])
        require(self.provider.interface_ready(self.cabinet),'model interface unavailable')
        # The event delivery itself is simulated, not a real INETCTL RPC.
        self.run('event1');self.run('event3',{6:0})

    def open(self):
        self.run('open',{16:self.mem[FLAGS]})

    def send(self):
        require(not self.pool_locked and self.mem[TX_QUEUE],'no native queued transmit')
        self.pool_locked=True
        self.run('send',{17:self.mem[SOCKET]})
        self.audit()

    def receive(self):
        require(not self.pool_locked,'receive while pool locked')
        if self.rx_cpu is None:
            self.rx_cpu=CPU(self,"receive",{16:self.mem[SOCKET],17:self.mem[FLAGS]})
        done=self.rx_cpu.run() is not None
        if done:self.rx_cpu=None
        self.audit()
        return done

    def state(self):
        require(not self.pool_locked,'state while pool locked')
        self.pool_locked=True
        cpu=CPU(self,'state');cpu.run();return cpu.r[16]

    def enqueue_control(self,kind,hi=0,lo=0,clear=0):
        require(not self.pool_locked,'control while pool locked')
        self.pool_locked=True
        try:
            c=CPU(self,'control',{4:kind,5:hi,6:lo,7:clear,18:hi});c.run()
            require(c.r[2]==1,'native control allocation failed')
        finally: self.pool_locked=False
        self.audit()

    def watchdog(self):
        require(not self.pool_locked,'watchdog while pool locked')
        self.pool_locked=True
        try:self.run('watchdog')
        finally:self.pool_locked=False
        self.audit()

    def audit(self):
        require(not self.pool_locked,'model pool lock leaked')
        audit_pool(self.mem,HEADS[:4],self.tx)
        audit_pool(self.mem,HEADS[4:],self.rx)

    def enqueue_data(self,frame,payload,flags=3):
        # Synthetic game stream producer, not original stream generation.
        require(0 < len(payload) <= 0x3f0 and 0 <= frame <= MASK,
                "invalid synthetic stream chunk")
        free=chain(self.mem,TX_FREE);require(free,"synthetic TX pool exhausted");n=free[0]
        set_list(self.mem,TX_FREE,free[1:]);set_list(self.mem,TX_QUEUE,chain(self.mem,TX_QUEUE)+(n,))
        header=struct.pack('<7I',0x40+len(payload)+16,0,frame,flags,0x40,len(payload)+16,0)
        packet=(header.ljust(0x40,b'\0')+payload+hashlib.md5(payload).digest()).ljust(SIZE,b'\0')
        self.put(n,packet);self.audit()

    def consume(self):
        n=self.mem[RX_READY];require(n!=0,'no native ready packet')
        data=self.get(n,SIZE)
        Replay(self.elf,self.mem).run('rx_recycle')
        self.audit();return data


def connected_pair(elf):
    p=SocketProvider(1)
    a,b=NativeModel(elf,p,0,100),NativeModel(elf,p,1,200)
    for v in (a,b): v.prepare();v.open()
    require(all(v.mem[SOCKET]!=MASK and v.mem[FLAGS]&0x20 for v in (a,b)),'native open failed')
    # Both native open paths generated HELLO using their own timestamps.
    a.send();b.send();require(a.receive() and b.receive(),"initial hello receive pending")
    # A adopted B's larger timestamp and queued ACK; B queued HELLO again.
    a.send();require(b.receive(),"ack receive pending")
    require(a.state()==b.state()==3,'native hello/ack did not establish state 3')
    return p,a,b


def settle(a,b):
    # A simultaneous initial exchange can leave one queued HELLO after the
    # first ACK. Deliver all controls through the native sender/receiver,
    # including the equal-timestamp branch and resulting new HELLO/ACK.
    for _ in range(8):
        if b.mem[TX_QUEUE]: b.send();require(a.receive(),"queued receive did not complete")
        if a.mem[TX_QUEUE]: a.send();require(b.receive(),"queued receive did not complete")
        if not(a.mem[TX_QUEUE] or b.mem[TX_QUEUE]):break
    require(not (a.mem[TX_QUEUE] or b.mem[TX_QUEUE]),'hello queue did not converge')
    require(a.state()==b.state()==3,'hello convergence changed state')


def experiment(elf,cycles=240):
    require(type(cycles) is int and 1<=cycles<=10000, "bounded cycles required")
    p,a,b=connected_pair(elf)
    settle(a,b)
    for i in range(cycles):
        a.enqueue_data(i,struct.pack('<I',i));a.send();require(b.receive(), 'data receive pending')
        got=decode_data(b.consume());require((got.frame,got.payload)==(i,struct.pack('<I',i)),'payload mismatch')
        b.enqueue_data(i,struct.pack('<II',1,i));b.send();require(a.receive(), 'data receive pending')
        got=decode_data(a.consume());require((got.frame,got.payload)==(i,struct.pack('<II',1,i)),'payload mismatch')
    # Native ping request/reply flags are applied in the original TX path,
    # original receiver constructs the type-8 reply and resets the watchdog.
    a.mem[PING]=60;a.watchdog()
    require(a.mem[FLAGS]&0x100 and a.mem[TX_QUEUE], "native keepalive not queued")
    a.send();require(b.receive(),"ping receive pending");b.send();require(a.receive(),"ping reply pending")
    require(a.mem[PING]==0,'native ping reply failed to reset watchdog')
    require(a.state()==b.state()==3,'pair lost native connected state')
    for v in (a,b):v.audit()
    return {'scope':'offline native caller replay with modeled LIBNET calls and interface events; no live guest adapter',
        'cycles_each_direction':cycles,'socket_ids':[a.mem[SOCKET],b.mem[SOCKET]],
        'native_link_states':[a.state(),b.state()],'native_flags':[a.mem[FLAGS],b.mem[FLAGS]],
        'datagrams_sent':p.sent,'datagrams_received':p.received,'ping_watchdog_after_reply':a.mem[PING],
        'native_tx_free':[len(chain(v.mem,TX_FREE)) for v in (a,b)],
        'native_rx_accounted':[sum(len(chain(v.mem,h)) for h in HEADS[4:]) for v in (a,b)],
        'native_rx_free':[len(chain(v.mem,RX_FREE)) for v in (a,b)],
        'native_rx_busy':[len(chain(v.mem,RX_BUSY)) for v in (a,b)],
        'native_errors':[a.mem[ERR],b.mem[ERR]],'provider_failure':p.failure}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('elf');parser.add_argument('--cycles',type=int,default=240)
    args=parser.parse_args();require(1<=args.cycles<=10000,'bounded cycles required')
    print(json.dumps(experiment(inspect_elf(args.elf),args.cycles),indent=2))

if __name__=='__main__': main()
