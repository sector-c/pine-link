"""Offline tests for the native RRV i.LINK shim (ilsock_shim.S) and its host side.

The shim runs in Unicorn (MIPS64 little-endian) with a model of the BIOS calls
it makes (CreateSema 0x40, SetAlarm 0x18, WaitSema 0x44, iSetAlarm -0x1e,
iSignalSema -0x43). Staging tests use the original STARTs when RRV_STARTS
points at a folder holding them (any file names); otherwise they are skipped.
"""
import hashlib
import os
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

try:
    import unicorn as uc
    from unicorn import mips_const as M
except ImportError:  # pragma: no cover
    uc = None

from research.rrv import rrv_native as r

HERE = Path(__file__).parent
MASK = 0xFFFFFFFF
RET = 0x00F00000         # return address (stop point)
BUF = 0x00418000         # request/reply buffer, as the library's static buffers
STACK = 0x00E00000
ENTRY = r.REGION + r.CODE
HANDLER = r.REGION + r.CODE + r.HANDLER_OFFSET
SID = {op: rid for rid, op in r.RPC_2000.items()}
SID[r.OK0] = 0x80000B84


class Machine:
    def __init__(self):
        self.u = uc.Uc(uc.UC_ARCH_MIPS, uc.UC_MODE_MIPS64 | uc.UC_MODE_LITTLE_ENDIAN)
        self.u.mem_map(0, 0x1000000)
        self.u.mem_write(r.REGION, r.region_image())
        self.u.mem_write(RET, bytes(16))
        self.u.hook_add(uc.UC_HOOK_INTR, self.syscall)
        self.events = []
        self.on_wait = None
        self.sema_ok = True
        self.alarm_ok = True

    def w(self, a, v): self.u.mem_write(a, struct.pack('<I', v & MASK))
    def r(self, a): return struct.unpack('<I', self.u.mem_read(a, 4))[0]
    def h(self, off): return self.r(r.REGION + off)

    def reg(self, n, v=None):
        rid = getattr(M, 'UC_MIPS_REG_%s' % n)
        if v is None:
            return self.u.reg_read(rid)
        v &= MASK  # 32-bit values live sign-extended in 64-bit registers, as after lui
        self.u.reg_write(rid, v | (0xFFFFFFFF00000000 if v & 0x80000000 else 0))

    def syscall(self, u, intno, _):
        assert intno == 17, 'unexpected exception %d' % intno
        nr = self.reg(3) & MASK
        nr = nr - (1 << 32) if nr & 0x80000000 else nr
        a0, a1, a2 = (self.reg(i) & MASK for i in (4, 5, 6))
        result = 0
        if nr == 0x40:
            count, maxc, init = struct.unpack('<3I', u.mem_read(a0, 12))
            assert (maxc, init) == (1, 0)
            result = 9 if self.sema_ok else MASK
            self.events.append('create')
        elif nr == 0x18:
            assert a0 == 8 and a1 == HANDLER
            self.events.append('alarm')
            result = 1 if self.alarm_ok else MASK
        elif nr == 0x44:
            assert a0 == 9
            self.events.append('wait')
            if self.on_wait:
                self.on_wait(self)
        elif nr == -0x1e:
            assert a0 == 8 and a1 == HANDLER
            self.events.append('ialarm')
            result = 2
        elif nr == -0x43:
            assert a0 == 9
            self.events.append('isignal')
        else:
            raise AssertionError('unexpected syscall %#x' % nr)
        self.reg(2, result)

    def call(self, sid, req=b'', rsize=0x10, mode=0, recv=BUF):
        self.u.mem_write(BUF, req.ljust(0x240, b'\0'))
        self.reg(29, STACK)
        self.reg(31, RET)
        self.reg(4, 0x00418BC0)
        self.reg(5, sid)
        self.reg(6, mode)
        self.reg(7, BUF)
        self.reg(8, len(req))
        self.reg(9, recv)
        self.reg(10, rsize)
        self.u.emu_start(ENTRY, RET, count=200000)
        assert self.reg('PC') == RET
        v = self.reg(2) & MASK
        return v - (1 << 32) if v & 0x80000000 else v

    def handler(self):
        self.reg(29, STACK)
        self.reg(31, RET)
        self.u.emu_start(HANDLER, RET, count=1000)

    def reply(self, n): return bytes(self.u.mem_read(BUF, n))

    def push(self, data, source=b'\x10\x3c\x07\x65' + bytes(range(1, 9))):
        head = self.h(r.H_RECV_HEAD)
        slot = r.REGION + r.RX + (head % r.SLOTS) * r.SLOT
        self.u.mem_write(slot, struct.pack('<II', len(data), 0) + source + bytes(12) + data)
        self.w(r.REGION + r.H_RECV_HEAD, head + 1)


def addr(port, eui):
    return bytes([0x10, 0x3C]) + struct.pack('<H', port) + eui + bytes(4)


@unittest.skipIf(uc is None, 'unicorn not installed')
class ShimTests(unittest.TestCase):
    def setUp(self):
        self.m = Machine()

    def open(self):
        m = self.m
        socks = []
        for _ in range(3):
            self.assertEqual(m.call(SID[r.SOCKET], struct.pack('<3I', 0x3C, 2, 0)), 0)
            socks.append(m.r(BUF))
        self.assertEqual(socks, [0, 1, 2])
        return socks

    def test_init_and_terminate_answer_locally(self):
        m = self.m
        m.w(0x003E5018, 0xDEADBEEF)
        self.assertEqual(m.call(0x80000B84, bytes(16)), 0)
        self.assertEqual(m.r(BUF), 0)
        # terminate has no reply buffer size: nothing written
        self.assertEqual(m.call(0x80000B85, b'', rsize=0, recv=0x003E5018), 0)
        self.assertEqual(m.r(0x003E5018), 0xDEADBEEF)
        self.assertEqual(m.events, [])

    def test_bind_connect_send_publish_datagram(self):
        m = self.m
        self.open()
        m.call(SID[r.BIND], struct.pack('<II', 2, 16) + addr(0x6507, bytes(8)))
        m.call(SID[r.CONNECT], struct.pack('<II', 0, 16) + addr(0x6507, r.BROADCAST))
        data = bytes(range(256)) + bytes(0x20)
        self.assertEqual(m.call(SID[r.SEND], struct.pack('<III', 0, 0, len(data)) + data, mode=1), 0)
        self.assertEqual(m.r(BUF), len(data))
        self.assertEqual(m.h(r.H_SEND_HEAD), 1)
        slot = r.REGION + r.TX
        self.assertEqual(m.r(slot), len(data))
        self.assertEqual(m.r(slot + 4), 0)
        self.assertEqual(bytes(m.u.mem_read(slot + 8, 16)), addr(0x6507, r.BROADCAST)[:12] + bytes(4))
        self.assertEqual(bytes(m.u.mem_read(slot + 0x20, len(data))), data)
        self.assertEqual(m.r(r.REGION + r.SOCKETS + 2 * 0x20 + 4), 0x6507)
        self.assertEqual(m.events, [])

    def test_sendto_uses_request_address(self):
        m = self.m
        self.open()
        dest = addr(0x6507, bytes(range(10, 18)))[:12]
        m.call(SID[r.SENDTO], struct.pack('<I', 1) + dest + struct.pack('<I', 4) + b'abcd')
        slot = r.REGION + r.TX
        self.assertEqual(bytes(m.u.mem_read(slot + 8, 12)), dest)
        self.assertEqual(bytes(m.u.mem_read(slot + 0x20, 4)), b'abcd')

    def test_full_send_ring_drops(self):
        m = self.m
        self.open()
        for i in range(r.SLOTS + 3):
            m.call(SID[r.SEND], struct.pack('<III', 0, 0, 8) + bytes(8))
        self.assertEqual(m.h(r.H_SEND_HEAD), r.SLOTS)
        self.assertEqual(m.h(r.H_DROPS), 3)
        self.assertEqual(m.r(BUF), 8)

    def test_oversized_send_faults(self):
        m = self.m
        self.open()
        self.assertEqual(m.call(SID[r.SEND], struct.pack('<III', 0, 0, r.MAXDATA + 1)), -1)
        self.assertEqual(m.h(r.H_FAULT), 4)

    def test_recv_and_recvfrom_formats(self):
        m = self.m
        self.open()
        src = b'\x10\x3c\x07\x65' + bytes(range(1, 9))
        m.push(b'hello world!', src)
        self.assertEqual(m.call(SID[r.RECV], struct.pack('<II', 2, 0x120)), 0)
        self.assertEqual(m.r(BUF), 12)
        self.assertEqual(m.reply(16)[4:], b'hello world!')
        m.push(b'0123456789abcdef', src)
        self.assertEqual(m.call(SID[r.RECVFROM], struct.pack('<II', 2, 8)), 0)
        rep = m.reply(0x20)
        self.assertEqual(struct.unpack_from('<I', rep, 0)[0], 16)
        self.assertEqual(rep[4:16], src)
        self.assertEqual(struct.unpack_from('<I', rep, 0x10)[0], 8)   # truncated
        self.assertEqual(rep[0x14:0x1C], b'01234567')
        self.assertEqual(m.h(r.H_RECV_TAIL), 2)
        self.assertEqual(m.h(r.H_RECVS), 2)
        self.assertEqual(m.events, [])

    def test_empty_receive_sleeps_until_data(self):
        m = self.m
        self.open()
        waits = []

        def on_wait(mm):
            waits.append(1)
            if len(waits) == 2:
                mm.push(b'late')
        m.on_wait = on_wait
        self.assertEqual(m.call(SID[r.RECV], struct.pack('<II', 2, 0x120)), 0)
        self.assertEqual(m.events, ['create', 'alarm', 'wait', 'alarm', 'wait'])
        self.assertEqual(m.reply(8)[4:], b'late')
        self.assertEqual(m.h(r.H_SEMA), 9)
        # the semaphore is created once
        m.events.clear(); waits.clear()
        m.on_wait = lambda mm: mm.push(b'x')
        m.call(SID[r.RECV], struct.pack('<II', 2, 0x120))
        self.assertEqual(m.events, ['alarm', 'wait'])

    def test_alarm_failure_faults(self):
        m = self.m
        m.alarm_ok = False
        self.assertEqual(m.call(SID[r.RECV], struct.pack('<II', 2, 0x120)), -1)
        self.assertEqual(m.h(r.H_FAULT), 6)

    def test_handler_rearms_or_signals(self):
        m = self.m
        m.w(r.REGION + r.H_SEMA, 9)
        m.handler()
        self.assertEqual(m.events, ['ialarm'])
        m.push(b'p')
        m.events.clear()
        m.handler()
        self.assertEqual(m.events, ['isignal'])

    def test_address_and_node(self):
        m = self.m
        self.assertEqual(m.call(SID[r.ADDR], bytes(16)), 0)
        self.assertEqual(struct.unpack('<3I', m.reply(12)), (0,) + r.DEFAULT_ADDR)
        m.w(r.REGION + r.H_NODE, 1)
        m.call(SID[r.NODE], b'', mode=1, recv=0x00419980)
        self.assertEqual(m.r(0x00419980), 1)

    def test_unknown_rpc_and_bad_socket_fault(self):
        m = self.m
        self.assertEqual(m.call(0x80000B99, bytes(16)), -1)
        self.assertEqual(m.h(r.H_FAULT), 1)
        m2 = Machine()
        self.assertEqual(m2.call(SID[r.BIND], struct.pack('<II', 9, 16)), -1)
        self.assertEqual(m2.h(r.H_FAULT), 3)

    def test_socket_table_full(self):
        m = self.m
        for i in range(r.NSOCKETS):
            m.call(SID[r.SOCKET], bytes(12))
        m.call(SID[r.SOCKET], bytes(12))
        self.assertEqual(m.r(BUF), MASK)
        m.call(SID[r.CLOSE], struct.pack('<I', 3))
        m.call(SID[r.SOCKET], bytes(12))
        self.assertEqual(m.r(BUF), 3)


class Memory:
    """Model PINE client over one cabinet's guest memory."""
    def __init__(self, image):
        self.mem = bytearray(0x02000000)
        self.mem[r.REGION:r.REGION + len(image)] = image
    def _a(self, a):
        assert a & r.A
        return a & 0x1FFFFFFF
    def words(self, addrs):
        return tuple(struct.unpack_from('<I', self.mem, self._a(a))[0] for a in addrs)
    def block(self, a, n):
        a = self._a(a); return bytes(self.mem[a:a + n])
    def write_words(self, entries):
        for a, v in entries:
            struct.pack_into('<I', self.mem, self._a(a), v)
    # guest-side helpers
    def g(self, off): return struct.unpack_from('<I', self.mem, r.REGION + off)[0]
    def gs(self, off, v): struct.pack_into('<I', self.mem, r.REGION + off, v)
    def bind(self, sock, port):
        base = r.REGION + r.SOCKETS + sock * r.SOCKET_BYTES
        struct.pack_into('<II', self.mem, base, 1, port)
    def send(self, sock, dest_eui, port, data):
        head = self.g(r.H_SEND_HEAD)
        slot = r.REGION + r.TX + (head % r.SLOTS) * r.SLOT
        self.mem[slot:slot + 0x20 + len(data)] = struct.pack('<II', len(data), sock) + addr(port, dest_eui)[:12] + bytes(12) + data
        self.gs(r.H_SEND_HEAD, head + 1)
    def recv_all(self):
        out = []
        while self.g(r.H_RECV_TAIL) != self.g(r.H_RECV_HEAD):
            t = self.g(r.H_RECV_TAIL)
            slot = r.REGION + r.RX + (t % r.SLOTS) * r.SLOT
            n = struct.unpack_from('<I', self.mem, slot)[0]
            out.append((bytes(self.mem[slot + 8:slot + 20]), bytes(self.mem[slot + 0x20:slot + 0x20 + n])))
            self.gs(r.H_RECV_TAIL, t + 1)
        return out


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.image = r.region_image()
        self.mems = [Memory(self.image) for _ in range(3)]
        self.router = r.Router(r.Cabinet(m, i, self.image) for i, m in enumerate(self.mems))
        self.router.attach()

    def test_attach_sets_distinct_nodes(self):
        self.assertEqual([m.g(r.H_NODE) for m in self.mems], [0, 1, 2])

    def test_broadcast_reaches_bound_peers_with_sender_label(self):
        a, b, c = self.mems
        b.bind(2, 0x6507); c.bind(2, 0x6507); a.bind(0, 0)
        a.send(0, r.BROADCAST, 0x6507, b'hi')
        self.router.tick()
        for m in (b, c):
            got = m.recv_all()
            self.assertEqual(len(got), 1)
            self.assertEqual(got[0][1], b'hi')
            self.assertEqual(got[0][0][4:12], r.sockaddr_label(0))
            self.assertNotEqual(got[0][0][4:12], bytes.fromhex('08004607ffff0000'))
        self.assertEqual(a.recv_all(), [])
        self.assertEqual(a.g(r.H_SEND_TAIL), 1)

    def test_unicast_by_label_and_port_filter(self):
        a, b, c = self.mems
        b.bind(2, 0x6507); c.bind(2, 0x6000)
        a.send(1, r.sockaddr_label(1), 0x6507, b'to b')
        a.send(1, r.sockaddr_label(2), 0x6507, b'to c, wrong port')
        self.router.tick()
        self.assertEqual([d for _, d in b.recv_all()], [b'to b'])
        self.assertEqual(c.recv_all(), [])

    def test_full_receive_ring_keeps_backlog_in_order(self):
        a, b, _ = self.mems
        b.bind(2, 0x6507)
        for i in range(20):
            a.send(0, r.BROADCAST, 0x6507, bytes([i]))
            if a.g(r.H_SEND_HEAD) - a.g(r.H_SEND_TAIL) == r.SLOTS:
                self.router.tick()
        self.router.tick()
        first = [d[0] for _, d in b.recv_all()]
        self.router.tick()
        rest = [d[0] for _, d in b.recv_all()]
        self.assertEqual(first + rest, list(range(20)))

    def test_fault_and_foreign_writes_stop(self):
        a = self.mems[0]
        a.gs(r.H_FAULT, 5)
        with self.assertRaises(RuntimeError):
            self.router.tick()
        a.gs(r.H_FAULT, 0)
        a.gs(r.H_SEND_TAIL, 7)
        with self.assertRaises(RuntimeError):
            self.router.tick()

    def test_code_change_detected(self):
        self.mems[1].mem[r.REGION + r.CODE] ^= 1
        with self.assertRaises(RuntimeError):
            self.router.cabs[1].check_code()


STARTS = os.environ.get('RRV_STARTS')


class StagingTests(unittest.TestCase):
    def test_region_image(self):
        img = r.region_image()
        self.assertEqual(len(img), r.REGION_BYTES)
        self.assertEqual(struct.unpack_from('<II', img, 0), (r.MAGIC, r.VERSION))
        self.assertEqual(struct.unpack_from('<I', img, r.H_HANDLER)[0], HANDLER)
        self.assertEqual(struct.unpack_from('<i', img, r.H_SEMA)[0], -1)
        table = {struct.unpack_from('<I', img, r.TABLE + 8 * i)[0]: struct.unpack_from('<I', img, r.TABLE + 8 * i + 4)[0]
                 for i in range(15) if struct.unpack_from('<I', img, r.TABLE + 8 * i)[0]}
        self.assertEqual(table, r.RPC_2000)

    @unittest.skipUnless(shutil.which('clang') and shutil.which('llvm-objcopy') and shutil.which('llvm-nm'), 'MIPS clang toolchain not installed')
    def test_hex_matches_source(self):
        with tempfile.TemporaryDirectory() as td:
            o = Path(td) / 's.o'
            subprocess.run(['clang', '-target', 'mipsel-linux-gnu', '-march=mips3', '-mabi=32', '-mno-abicalls', '-fno-pic',
                            '-c', str(HERE / 'ilsock_shim.S'), '-o', str(o)], check=True)
            subprocess.run(['llvm-objcopy', '-O', 'binary', '--only-section=.text', str(o), str(Path(td) / 's.bin')], check=True)
            syms = {l.split()[2]: int(l.split()[0], 16) for l in subprocess.run(['llvm-nm', str(o)], capture_output=True, text=True, check=True).stdout.splitlines() if len(l.split()) == 3}
            self.assertEqual((Path(td) / 's.bin').read_bytes(), r.shim_code())
            self.assertEqual(syms['handler'], r.HANDLER_OFFSET)
            self.assertEqual(syms['ilsock_shim'], 0)

    @unittest.skipUnless(STARTS, 'set RRV_STARTS to a folder with original START files')
    def test_pinned_revisions_and_stage(self):
        seen = set()
        for f in Path(STARTS).iterdir():
            data = f.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            if digest not in r.REVISIONS:
                continue
            rev = r.REVISIONS[digest]; seen.add(rev.name)
            call, sites = r.scan(data)
            self.assertEqual((call, sites), (rev.call_rpc, rev.sites), rev.name)
            self.assertEqual(len(sites), 13)
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / 'START.native'
                info = r.stage(f, out)
                staged = out.read_bytes()
                self.assertEqual(info['sites'], 13)
                for va, _ in sites:
                    self.assertEqual(struct.unpack_from('<I', staged, va - r.ORIGINAL_ELF_DELTA)[0], r.jal(ENTRY))
                diff = [i for i in range(0, len(data), 4) if data[i:i + 4] != staged[i:i + 4]]
                expected = sorted([0x2C - 0x2C % 4] + [r.ORIGINAL_ELF_DELTA and va - r.ORIGINAL_ELF_DELTA for va, _ in sites]
                                  + list(range(0x34 + 32, 0x34 + 64, 4)))
                self.assertTrue(set(diff) <= set(expected), [hex(x) for x in diff])
                ph = struct.unpack_from('<8I', staged, 0x34 + 32)
                self.assertEqual(ph[0], 1); self.assertEqual(ph[2], r.REGION); self.assertEqual(ph[4], r.REGION_BYTES)
                self.assertEqual(staged[ph[1]:ph[1] + ph[4]], r.region_image())
        self.assertTrue(seen)


if __name__ == '__main__':
    unittest.main()
