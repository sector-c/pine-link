"""TC4 non-blocking build: the guarded hook and fast path in an emulated MIPS
CPU with a minimal model kernel, and the host rings against model memory.
Offline only; build reproducibility is checked when clang is installed."""
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

try:
    import unicorn as uc
    from unicorn import mips_const as M
except ImportError:  # optional research dependency
    uc = None

from .live_rpc_handoff import (Service, Rings, RING, RING_TX, RING_RX, RING_SLOT, RING_MAGIC,
                               MB_OFFSET, SIZES, NONBLOCKING_MARK, fast_path, pair_nonblocking)
from .rpc_wrapper_replay import CONTEXTS, ADDR, pack
from .socket_provider import SIZE, PORT, IPS
from .stage_rpc_handoff import ENTRY, END

HERE = Path(__file__).parent
CLANG = ['clang', '-target', 'mipsel-linux-gnu', '-march=mips3', '-mabi=32', '-mno-abicalls', '-fno-pic']
WAIT, SIGNAL, ALARM = 0x10d5a0, 0x10d580, 0x1192b0
RETURN, LOCK = 0x100000, 5


def shim():
    return bytes.fromhex((HERE/'rpc_handoff_nonblocking.hex').read_text())


NM = shutil.which('llvm-nm') or shutil.which('nm')


@unittest.skipUnless(shutil.which('clang') and shutil.which('llvm-objcopy') and NM, 'MIPS clang toolchain not installed')
class BuildTests(unittest.TestCase):
    def test_hex_matches_source(self):
        with tempfile.TemporaryDirectory() as td:
            o = Path(td)/'nb.o'
            subprocess.run([*CLANG, '-c', str(HERE/'rpc_handoff_nonblocking.S'), '-o', str(o)], check=True)
            subprocess.run(['llvm-objcopy', '-O', 'binary', '--only-section=.text', str(o), str(Path(td)/'nb.bin')], check=True)
            self.assertEqual((Path(td)/'nb.bin').read_bytes(), shim())
            syms = {l.split()[2]: int(l.split()[0], 16) for l in subprocess.run([NM, str(o)], capture_output=True, text=True, check=True).stdout.splitlines() if len(l.split()) == 3}
            f = Path(td)/'fp.o'
            subprocess.run([*CLANG, f'-DUNLOCK_OFF={syms["unlock"]-syms["resume"]}', '-c', str(HERE/'rpc_fast_path.S'), '-o', str(f)], check=True)
            subprocess.run(['llvm-objcopy', '-O', 'binary', '--only-section=.text', str(f), str(Path(td)/'fp.bin')], check=True)
            self.assertEqual((Path(td)/'fp.bin').read_bytes(), fast_path())

    def test_fits_and_is_marked(self):
        self.assertLessEqual(len(shim()), END-ENTRY)
        self.assertIn(NONBLOCKING_MARK, shim())


class CPU:
    def __init__(self, magic=True):
        self.u = uc.Uc(uc.UC_ARCH_MIPS, uc.UC_MODE_MIPS64 | uc.UC_MODE_LITTLE_ENDIAN)
        self.u.mem_map(0, 0x1000000)
        self.u.mem_write(ENTRY, shim())
        for addr, nr in ((WAIT, 0x44), (SIGNAL, 0x42), (ALARM, 0x7ffe)):
            self.u.mem_write(addr, struct.pack('<4I', 0x24030000 | nr, 0xc, 0x03e00008, 0))
        self.u.mem_write(RETURN, bytes(32))
        image = bytes(0x80)+fast_path()
        self.u.mem_write(RING & 0xffffff, image)
        if magic: self.w(RING+0x10, RING_MAGIC)
        for ctx, _ in CONTEXTS.values():
            self.w(ctx+0x10, 0x80001201); self.w(ctx+0x30, 0x800); self.w(ctx+0x28, LOCK)
        self.events = []
        self.u.hook_add(uc.UC_HOOK_INTR, self.syscall)

    def w(self, a, v): self.u.mem_write(a & 0xffffff, struct.pack('<I', v & 0xffffffff))
    def r(self, a): return struct.unpack('<I', self.u.mem_read(a & 0xffffff, 4))[0]
    def reg(self, n, v=None):
        rid = getattr(M, f'UC_MIPS_REG_{n}')
        if v is None: return self.u.reg_read(rid)
        self.u.reg_write(rid, v & 0xffffffffffffffff)

    def syscall(self, u, intno, _):
        nr = self.reg(3) & 0xffffffff; a0 = self.reg(4) & 0xffffffff; result = 0
        if nr == 0x44:
            self.events.append(('wait', a0))
            if a0 != LOCK:  # the completion wait: the model host acks now
                for ctx, _ in CONTEXTS.values():
                    mb = ctx+MB_OFFSET
                    if self.r(mb) != self.r(mb+4): self.w(mb+20, 0); self.w(mb+4, self.r(mb))
        elif nr == 0x42: self.events.append(('signal', a0))
        elif nr == 0x40: result = 9; self.events.append('create')
        elif nr == 0x7ffe: result = 1; self.events.append('alarm')
        else: raise AssertionError(f'syscall {nr:#x}')
        self.reg(2, result)

    def call(self, lane, op, send, recv):
        ctx, buf = CONTEXTS[lane]
        for k, v in dict(A0=ctx, A1=op, A2=0, A3=buf, T0=send, T1=buf, T2=recv, T3=0).items(): self.reg(k, v)
        self.reg(29, 0xe00000); self.reg(31, RETURN)
        self.u.emu_start(ENTRY, RETURN, count=20000)
        return self.reg(2) & 0xffffffff


def send_bytes(i=0, fill=1):
    return (pack(1, 0, SIZE, 500, PORT)+ADDR[1-i]+bytes([fill])*SIZE).ljust(SIZES[('tx', 14)][0], b'\0')


@unittest.skipIf(uc is None, 'unicorn not installed')
class FastPathTests(unittest.TestCase):
    def test_send_completes_in_guest(self):
        c = CPU(); raw = send_bytes(); c.u.mem_write(CONTEXTS['tx'][1], raw)
        self.assertEqual(c.call('tx', 14, len(raw), 64), 0)
        slot = RING+RING_TX
        self.assertEqual((c.r(RING), c.r(slot)), (1, len(raw)))
        self.assertEqual(bytes(c.u.mem_read((slot+64) & 0xffffff, len(raw))), raw)
        self.assertEqual((c.r(CONTEXTS['tx'][1]), c.r(CONTEXTS['tx'][1]+4)), (SIZE, 0))
        self.assertEqual(c.r(CONTEXTS['tx'][0]+MB_OFFSET), 0)
        self.assertEqual(c.events, [('wait', LOCK), ('signal', LOCK)])

    def test_without_magic_every_call_uses_the_mailbox(self):
        c = CPU(magic=False); raw = send_bytes(); c.u.mem_write(CONTEXTS['tx'][1], raw)
        self.assertEqual(c.call('tx', 14, len(raw), 64), 0)
        self.assertEqual((c.r(RING), c.r(CONTEXTS['tx'][0]+MB_OFFSET)), (0, 1))

    def test_receive_from_ring_then_empty_uses_mailbox(self):
        c = CPU(); recv = SIZES[('rx', 13)][1]
        reply = (pack(SIZE, 0)+ADDR[1]+pack(PORT)+b'\x07'*SIZE).ljust(recv, b'\0')
        slot = RING+RING_RX
        c.w(slot, len(reply)); c.u.mem_write((slot+64) & 0xffffff, reply); c.w(RING+8, 1)
        self.assertEqual(c.call('rx', 13, 64, recv), 0)
        self.assertEqual(bytes(c.u.mem_read(CONTEXTS['rx'][1], recv)), reply)
        self.assertEqual((c.r(RING+12), c.r(CONTEXTS['rx'][0]+MB_OFFSET)), (1, 0))
        self.assertEqual(c.call('rx', 13, 64, recv), 0)
        self.assertEqual(c.r(CONTEXTS['rx'][0]+MB_OFFSET), 1)

    def test_receive_discards_retired_epoch_and_handle(self):
        c = CPU(); recv = SIZES[('rx', 13)][1]
        c.w(RING+0x14, 1)
        buf = CONTEXTS['rx'][1]
        c.u.mem_write(buf, pack(3,0,SIZE,500).ljust(64,b'\0'))
        for k, (epoch,handle) in enumerate(((0,3),(1,2),(1,3))):
            slot = RING+RING_RX+k*RING_SLOT
            reply = (pack(SIZE,0)+ADDR[1]+pack(PORT)+bytes([k+1])*SIZE).ljust(recv,b'\0')
            c.w(slot,recv); c.w(slot+4,epoch); c.w(slot+8,handle)
            c.u.mem_write(slot+64,reply)
        c.w(RING+8,3)
        self.assertEqual(c.call('rx',13,64,recv),0)
        self.assertEqual(c.r(RING+12),3)
        self.assertEqual(bytes(c.u.mem_read(buf+28,4)),b'\x03'*4)
        self.assertEqual(c.r(CONTEXTS['rx'][0]+MB_OFFSET),0)

    def test_interface_lane_and_other_ops_use_mailbox(self):
        for lane, op, n, r in (('interface', 35, 0, 64), ('tx', 6, 64, 64)):
            c = CPU(); self.assertEqual(c.call(lane, op, n, r), 0)
            self.assertEqual((c.r(CONTEXTS[lane][0]+MB_OFFSET), c.r(RING)), (1, 0))


class Memory:
    def __init__(self): self.m = {}
    def words(self, a): return tuple(self.m.get(x, 0) for x in a)
    def read(self, a): return self.m.get(a, 0)
    def block(self, a, n): return b''.join(struct.pack('<I', self.m.get(a+i, 0)) for i in range(0, n, 4))
    def write_words(self, e):
        for a, w in e: self.m[a] = w
        self.log.append([a for a, _ in e])
    def put(self, a, raw):
        for i, (w,) in enumerate(struct.iter_unpack('<I', raw)): self.m[a+4*i] = w


class FakePeer:
    def __init__(self): self.p = Memory(); self.p.log = []


def opened():
    s = Service()
    for i, cab in enumerate(s.provider.cabinets):
        s.provider.resolve(cab, IPS[1 - i])
        h = s.provider.create(cab, 0, PORT, 0).result; s.provider.open(cab, h)
    return s


class HostRingTests(unittest.TestCase):
    def guest_send(self, peer, i, fill):
        raw = send_bytes(i, fill); raw = pack(i+1)+raw[4:]
        head = peer.p.read(RING); slot = RING+RING_TX+(head % 8)*RING_SLOT
        peer.p.put(slot+64, raw); peer.p.m[slot] = len(raw); peer.p.m[slot+4] = peer.p.read(RING+0x14); peer.p.m[RING] = head+1

    def test_install_writes_magic_last(self):
        a = FakePeer(); r = Rings(a, 0); r.install()
        self.assertEqual(a.p.log[-1], [RING+0x10]); r.check()

    def test_send_ring_reaches_peer_ring_in_order(self):
        s = opened(); a, b = FakePeer(), FakePeer(); ra, rb = Rings(a, 0), Rings(b, 1)
        for k in range(3): self.guest_send(a, 0, k)
        ra.tick(s); rb.tick(s)
        self.assertEqual((a.p.read(RING+4), b.p.read(RING+8), s.provider.sent[0], s.provider.received[1]), (3, 3, 3, 3))
        for k in range(3):
            slot = RING+RING_RX+k*RING_SLOT
            self.assertEqual(b.p.block(slot+64, 28+4)[28:], bytes([k])*4)
        self.assertTrue(rb.buffered())

    def test_no_fill_while_mailbox_receive_waits_and_mailbox_yields(self):
        s = opened(); a, b = FakePeer(), FakePeer(); ra, rb = Rings(a, 0), Rings(b, 1)
        s.ring_buffered = lambda i: (ra, rb)[i].buffered()
        mb = CONTEXTS['rx'][0]+MB_OFFSET; b.p.m[mb] = 1
        self.guest_send(a, 0, 1); ra.tick(s); rb.tick(s)
        self.assertEqual(b.p.read(RING+8), 0)  # the mailbox receive gets it
        b.p.m[mb] = 0; rb.tick(s); self.assertEqual(b.p.read(RING+8), 1)
        req = pack(2, 0, SIZE, 500).ljust(64, b'\0')
        reply = s.response(1, 'rx', 5, 13, req, SIZES[('rx', 13)][1])
        self.assertEqual(struct.unpack_from('<i', reply)[0], -500); self.assertEqual(s.ring_yields[1], 1)

    def test_close_invalidates_both_rings_without_touching_guest_tails(self):
        s = opened(); a,b = FakePeer(),FakePeer(); ra,rb = Rings(a,0),Rings(b,1)
        s.attach_rings([ra,rb])
        self.guest_send(a,0,1); self.guest_send(b,1,2)
        ra.tick(s); rb.tick(s); ra.tick(s)
        self.assertEqual((ra.rx_head,rb.rx_head),(1,1))
        self.assertEqual((a.p.read(RING+RING_RX+4),b.p.read(RING+RING_RX+4)),(0,0))
        self.assertEqual(s.response(1,'tx',1,3,pack(2,-1).ljust(64,b'\0'),64),pack(0))
        self.assertEqual((a.p.read(RING+0x14),b.p.read(RING+0x14)),(1,1))
        self.assertEqual((a.p.read(RING+12),b.p.read(RING+12)),(0,0))
        p=s.provider;cab=p.cabinets[1];p.resolve(cab,IPS[0]);h=p.create(cab,0,PORT,0).result;p.open(cab,h)
        self.guest_send(a,0,3);ra.tick(s);rb.tick(s)
        self.assertEqual(b.p.read(RING+RING_RX+RING_SLOT+4),1)
        self.assertEqual(b.p.read(RING+RING_RX+RING_SLOT+8),h)

    def test_send_buffered_before_peer_close_is_retired(self):
        s=opened();a,b=FakePeer(),FakePeer();ra,rb=Rings(a,0),Rings(b,1);s.attach_rings([ra,rb])
        self.guest_send(a,0,1)
        s.response(1,'tx',1,3,pack(2,-1).ljust(64,b'\0'),64)
        p=s.provider;cab=p.cabinets[1];p.resolve(cab,IPS[0]);h=p.create(cab,0,PORT,0).result;p.open(cab,h)
        self.guest_send(a,0,2);ra.tick(s);rb.tick(s)
        self.assertEqual(s.stale_ring_sends,[1,0]);self.assertEqual(p.sent,[1,0])
        self.assertEqual(b.p.block(RING+RING_RX+64+28,4),b'\x02'*4)

    def test_pending_receive_is_cancelled_on_close(self):
        s=opened();a,b=FakePeer(),FakePeer();s.attach_rings([Rings(a,0),Rings(b,1)])
        req=pack(1,0,SIZE,500).ljust(64,b'\0')
        self.assertIsNone(s.response(0,'rx',4,13,req,1152))
        s.response(1,'tx',1,3,pack(2,-1).ljust(64,b'\0'),64)
        self.assertEqual(struct.unpack_from('<i',s.response(0,'rx',4,13,req,1152))[0],-500)
        self.assertIsNone(s.pending[0]);self.assertIsNone(s.cancelled[0])

    def test_mailbox_send_drains_older_ring_items_first(self):
        s=opened();a,b=FakePeer(),FakePeer();ra,rb=Rings(a,0),Rings(b,1);s.attach_rings([ra,rb])
        for k in range(8):self.guest_send(a,0,k)
        s.response(0,'tx',1,14,send_bytes(0,8),64)
        rb.tick(s)
        self.assertEqual(a.p.read(RING+4),8)
        self.assertEqual([b.p.block(RING+RING_RX+k*RING_SLOT+64+28,4) for k in range(8)], [bytes([k])*4 for k in range(8)])
        b.p.m[RING+12]=8;rb.tick(s)
        self.assertEqual(b.p.block(RING+RING_RX+64+28,4),b'\x08'*4)

    def test_mixed_shims_rejected(self):
        a,b=FakePeer(),FakePeer();a.shim=shim();b.shim=b'poll'
        with self.assertRaisesRegex(RuntimeError,'same build'):pair_nonblocking([a,b])
        b.shim=a.shim;self.assertTrue(pair_nonblocking([a,b]))
        a.shim=b.shim=b'poll';self.assertFalse(pair_nonblocking([a,b]))


class FastPathWordModelTests(unittest.TestCase):
    """Bounded interpreter for the compiled fast-path words, not a PS2 VM.

    Model low 32-bit registers, memory and branch delay slots. The full shim
    and guest kernel still need the Unicorn tests and actual gameplay tests.
    """
    def execute(self, mem, lane, send, recv):
        mask=0xffffffff; base=RING+0x80; ret=0x100000
        code=struct.unpack('<'+'I'*(len(fast_path())//4),fast_path())
        r=[0]*32; r[16:20]=[CONTEXTS[lane][0],14 if lane=='tx' else 13,send,recv];r[31]=ret
        def signed(n):return n if n<0x8000 else n-0x10000
        def instruction(pc):
            self.assertTrue(base<=pc<base+4*len(code) and pc%4==0)
            return code[(pc-base)//4]
        def linear(w):
            op,rs,rt,rd,f=w>>26,(w>>21)&31,(w>>16)&31,(w>>11)&31,w&63
            im=w&0xffff;addr=(r[rs]+signed(im))&mask
            if w==0 or w==15:pass
            elif op==15:r[rt]=im<<16
            elif op==9:r[rt]=addr
            elif op==11:r[rt]=int(r[rs]<(signed(im)&mask))
            elif op==12:r[rt]=r[rs]&im
            elif op==13:r[rt]=r[rs]|im
            elif op==35:r[rt]=mem.read(addr)
            elif op==43:mem.m[addr]=r[rt]
            elif op==0 and f==0:r[rd]=(r[rt]<<((w>>6)&31))&mask
            elif op==0 and f==0x21:r[rd]=(r[rs]+r[rt])&mask
            elif op==0 and f==0x23:r[rd]=(r[rs]-r[rt])&mask
            elif op==0 and f==0x25:r[rd]=r[rs]|r[rt]
            elif op==0 and f==0x2b:r[rd]=int(r[rs]<r[rt])
            else:self.fail(f'unmodeled fast path word {w:08x}')
            r[0]=0
        pc=base
        for _ in range(20000):
            w=instruction(pc);op,rs,rt=w>>26,(w>>21)&31,(w>>16)&31
            if op in (4,5):
                take=(r[rs]==r[rt])==(op==4);linear(instruction(pc+4))
                pc=pc+4+4*signed(w&0xffff) if take else pc+8
            elif op==0 and w&63==8:
                dest=r[rs];linear(instruction(pc+4))
                self.assertIn(dest,(ret,ret+228));return dest!=ret
            else:linear(w);pc+=4
        self.fail('fast path instruction budget exceeded')

    def test_compiled_receive_skips_old_generation_and_wrong_handle(self):
        m=Memory();buf=CONTEXTS['rx'][1];m.put(buf,pack(3,0,SIZE,500).ljust(64,b'\0'))
        m.m[RING+0x14]=1;m.m[RING+8]=3
        for k,(epoch,handle) in enumerate(((0,3),(1,2),(1,3))):
            slot=RING+RING_RX+k*RING_SLOT
            m.m[slot]=1152;m.m[slot+4]=epoch;m.m[slot+8]=handle
            reply=(pack(SIZE,0)+ADDR[1]+pack(PORT)+bytes([k+1])*SIZE).ljust(1152,b'\0')
            m.put(slot+64,reply)
        self.assertTrue(self.execute(m,'rx',64,1152));self.assertEqual(m.read(RING+12),3)
        self.assertEqual(m.block(buf+28,4),b'\x03'*4)

    def test_compiled_stale_only_falls_back_with_request_intact(self):
        m=Memory();buf=CONTEXTS['rx'][1];req=pack(3,0,SIZE,500).ljust(64,b'\0');m.put(buf,req)
        m.m[RING+0x14]=1;m.m[RING+8]=1;slot=RING+RING_RX
        m.m[slot]=1152;m.m[slot+4]=0;m.m[slot+8]=3
        self.assertFalse(self.execute(m,'rx',64,1152));self.assertEqual(m.read(RING+12),1)
        self.assertEqual(m.block(buf,64),req)

    def test_compiled_send_tags_epoch_and_wraps_counter(self):
        m=Memory();buf=CONTEXTS['tx'][1];raw=send_bytes();m.put(buf,raw)
        m.m[RING+0x14]=7;m.m[RING]=m.m[RING+4]=0xffffffff
        self.assertTrue(self.execute(m,'tx',1152,64));self.assertEqual(m.read(RING),0)
        slot=RING+RING_TX+7*RING_SLOT
        self.assertEqual((m.read(slot),m.read(slot+4)),(1152,7))
        self.assertEqual(m.block(slot+64,1152),raw)
        self.assertEqual(m.read(buf),SIZE)

    def test_compiled_full_ring_and_unqualified_envelope_decline(self):
        m=Memory();buf=CONTEXTS['tx'][1];raw=send_bytes();m.put(buf,raw);m.m[RING]=8
        self.assertFalse(self.execute(m,'tx',1152,64));self.assertEqual(m.read(RING),8)
        m.m[RING]=0
        self.assertFalse(self.execute(m,'tx',64,64));self.assertEqual(m.read(RING),0)
        self.assertEqual(m.block(buf,1152),raw)


if __name__ == '__main__':
    unittest.main()
